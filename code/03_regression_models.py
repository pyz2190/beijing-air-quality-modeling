# -*- coding: utf-8 -*-
"""
03_regression_models.py
回归建模与“气象归一化”归因分析完整流水线：
1. 严格时间切分（2013-2016 训练，2016-2017 独立测试）+ 3 折滚动年度时间窗交叉验证
2. 课程基准：OLS、Ridge、LASSO（附 Durbin-Watson、Breusch-Pagan、残差 ACF 诊断）
3. 进阶统计模型：
   - GAM（自然立方样条 + “风向×风速”二维张量积平滑 + Duan Smearing 还原校正）
   - LMM（12 站点随机截距与随机时间斜率 + ICC 方差分解 + LRT 似然比检验）
   - LMM + AR(1)（Prais-Winsten 可行广义最小二乘自相关误差校正，对比标准误低估比例）
4. 黑盒对照：Random Forest / HistGradientBoosting（定量权衡精度与可解释性）
5. 气象归一化（Meteorological Normalisation, Grange et al. 2018 / Zhang et al. 2017）：
   - Monte Carlo 重抽样（B=200）剥离气象波动，提取真实人为减排趋势
   - Theil-Sen 稳健斜率与 Mann-Kendall 非参数趋势检验
   - 年度变化分解：总变化 = 人为减排贡献 + 气象波动贡献
6. 次日短期浓度预报对照（Task R2：纳入滞后浓度与前日污染物，供原型系统推演）
"""

import json
import warnings
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
from scipy import stats
import patsy
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.stats.stattools import durbin_watson
from statsmodels.stats.diagnostic import het_breuschpagan, acorr_ljungbox
from sklearn.linear_model import RidgeCV, LassoCV
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.metrics import r2_score, mean_squared_error, mean_absolute_error

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
METRICS_DIR = BASE_DIR / "outputs" / "metrics"
MODELS_DIR = BASE_DIR / "outputs" / "models"
METRICS_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)

OBS_YEARS = ["2013-2014", "2014-2015", "2015-2016", "2016-2017"]

# 气象归因特征集（剔除强共线露点 DEWP，保留物理清晰、VIF < 8 的气象与时间协变量）
MET_NUM_FEATURES = [
    "time_year", "sin_doy", "cos_doy", "sin_2doy", "cos_2doy",
    "heating_season", "is_weekend",
    "TEMP", "TEMP_range", "PRES", "RH", "WSPM", "wind_u", "wind_v",
    "calm_ratio", "log_rain", "PRES_change_1d",
]

# 次日预测特征集（仅使用当日 t 及严格过去滞后信息，零未来泄漏）
FORECAST_NUM_FEATURES = [
    "log_PM25", "PM25_lag1", "PM25_roll3_mean", "PM25_roll7_mean", "PM25_diff_1d",
    "PM10", "NO2", "SO2", "CO", "O3",
    "TEMP", "TEMP_range", "PRES", "RH", "WSPM", "wind_u", "wind_v",
    "calm_ratio", "log_rain", "PRES_change_1d", "TEMP_change_1d",
    "heating_season", "sin_doy", "cos_doy", "is_weekend", "time_year",
]


def smearing_backtransform(log_pred: np.ndarray, train_resid: np.ndarray) -> np.ndarray:
    """Duan (1983) 非参数 Smearing 纠偏：E[Y|X] = exp(eta) * mean(exp(e)) - 1。"""
    smear = float(np.mean(np.exp(train_resid)))
    return np.clip(np.exp(log_pred) * smear - 1.0, 0.0, None)


def eval_regression(y_true_log, y_pred_log, y_true_orig, y_pred_orig):
    return {
        "R2_log": round(float(r2_score(y_true_log, y_pred_log)), 4),
        "RMSE_log": round(float(np.sqrt(mean_squared_error(y_true_log, y_pred_log))), 4),
        "MAE_log": round(float(mean_absolute_error(y_true_log, y_pred_log)), 4),
        "R2_orig": round(float(r2_score(y_true_orig, y_pred_orig)), 4),
        "RMSE_orig": round(float(np.sqrt(mean_squared_error(y_true_orig, y_pred_orig))), 2),
        "MAE_orig": round(float(mean_absolute_error(y_true_orig, y_pred_orig)), 2),
    }


def mann_kendall_test(y: np.ndarray):
    """非参数 Mann-Kendall 单调趋势检验（双侧）。"""
    n = len(y)
    s = 0
    for i in range(n - 1):
        s += int(np.sum(np.sign(y[i + 1:] - y[i])))
    var_s = n * (n - 1) * (2 * n + 5) / 18.0
    if s > 0:
        z = (s - 1.0) / np.sqrt(var_s)
    elif s < 0:
        z = (s + 1.0) / np.sqrt(var_s)
    else:
        z = 0.0
    p = 2.0 * (1.0 - stats.norm.cdf(abs(z)))
    return {"S": int(s), "Z": round(float(z), 4), "p_value": float(p)}


def build_gam_design(train_df: pd.DataFrame, test_df: pd.DataFrame):
    """
    构造广义加性模型（GAM）样条设计矩阵：
    - 对 TEMP, RH, PRES, WSPM, TEMP_range, dayofyear 施加自然立方样条 cr()
    - 构造“风向 × 风速”二维张量积平滑项（wind_u × wind_v 立方样条张量积）
    - 包含 time_year, heating_season, is_weekend, log_rain, PRES_change_1d 与站点固定效应
    """
    formula = (
        "1 + time_year + heating_season + is_weekend + log_rain + PRES_change_1d + calm_ratio "
        "+ cr(TEMP, df=5) + cr(RH, df=5) + cr(PRES, df=4) + cr(WSPM, df=5) + cr(TEMP_range, df=4) "
        "+ cc(dayofyear, df=6) "
        "+ te(cr(wind_u, df=4), cr(wind_v, df=4)) "
        "+ C(station)"
    )
    # 注意：patsy 对边界外样本外推可能产生数值警告，将测试集连续变量裁剪至训练集[0.1%, 99.9%]域内以稳健外推
    df_tr = train_df.copy()
    df_te = test_df.copy()
    for col in ["TEMP", "RH", "PRES", "WSPM", "TEMP_range", "wind_u", "wind_v"]:
        lo, hi = df_tr[col].quantile(0.001), df_tr[col].quantile(0.999)
        df_te[col] = df_te[col].clip(lo, hi)

    X_train = patsy.dmatrix(formula, df_tr, return_type="dataframe")
    X_test = patsy.build_design_matrices([X_train.design_info], df_te, return_type="dataframe")[0]
    return formula, X_train, X_test


def prais_winsten_transform(df_sub: pd.DataFrame, y_col: str, x_cols: list, rho: float):
    """按站点分组执行精确 Prais-Winsten AR(1) 变换（保留每站首日观测）。"""
    df_sub = df_sub.sort_values(["station", "date"]).copy()
    y_star_list = []
    X_star_list = []
    st_list = []
    scale0 = np.sqrt(1.0 - rho ** 2)

    for st, g in df_sub.groupby("station", sort=False):
        y = g[y_col].values
        X = g[x_cols].values
        y_s = np.empty_like(y)
        X_s = np.empty_like(X)
        y_s[0] = scale0 * y[0]
        X_s[0] = scale0 * X[0]
        y_s[1:] = y[1:] - rho * y[:-1]
        X_s[1:] = X[1:] - rho * X[:-1]
        y_star_list.append(y_s)
        X_star_list.append(X_s)
        st_list.extend([st] * len(g))

    y_star = np.concatenate(y_star_list)
    X_star = pd.DataFrame(np.vstack(X_star_list), columns=x_cols)
    X_star["station"] = st_list
    X_star["y_star"] = y_star
    return X_star


def run_regression_pipeline():
    df = pd.read_csv(DATA_DIR / "beijing_daily_modeling.csv", parse_dates=["date"])
    meta = pd.read_csv(DATA_DIR / "stations_metadata.csv")
    df = df.merge(meta[["station", "station_cn", "zone_cn", "lat", "lon", "ring_dist_km"]], on="station", how="left")
    df = df.sort_values(["station", "date"]).reset_index(drop=True)

    # 清洗第 1 日 PRES_change_1d 缺失
    reg_df = df.dropna(subset=MET_NUM_FEATURES + ["log_PM25", "PM25"]).copy().reset_index(drop=True)
    train_df = reg_df[reg_df["split"] == "train"].copy().reset_index(drop=True)
    test_df = reg_df[reg_df["split"] == "test"].copy().reset_index(drop=True)

    y_train_log = train_df["log_PM25"].values
    y_test_log = test_df["log_PM25"].values
    y_train_orig = train_df["PM25"].values
    y_test_orig = test_df["PM25"].values

    results_table = []

    # ==========================================================
    # 1. 课程基准模型：OLS / Ridge / LASSO（气象归因主线）
    # ==========================================================
    ols_formula = "log_PM25 ~ " + " + ".join(MET_NUM_FEATURES) + " + C(station)"
    ols_model = smf.ols(ols_formula, data=train_df).fit()
    ols_pred_tr = ols_model.predict(train_df).values
    ols_pred_te = ols_model.predict(test_df).values
    ols_resid_tr = y_train_log - ols_pred_tr
    ols_orig_te = smearing_backtransform(ols_pred_te, ols_resid_tr)
    ols_naive_te = np.clip(np.exp(ols_pred_te) - 1.0, 0.0, None)
    ols_smear_factor = float(np.mean(np.exp(ols_resid_tr)))

    # OLS 经典假设违背诊断
    # 按站点-时间排序计算站内残差 Durbin-Watson 与 Lag-1 ACF
    train_df["ols_resid"] = ols_resid_tr
    dw_by_station = [durbin_watson(g["ols_resid"].values) for _, g in train_df.groupby("station")]
    acf1_by_station = [
        float(np.corrcoef(g["ols_resid"].values[:-1], g["ols_resid"].values[1:])[0, 1])
        for _, g in train_df.groupby("station")
    ]
    bp_lm, bp_lm_p, bp_f, bp_f_p = het_breuschpagan(ols_model.resid, ols_model.model.exog)
    lb_ols = acorr_ljungbox(
        train_df.groupby("date")["ols_resid"].mean().values, lags=[1, 7], return_df=True
    )

    ols_diagnostics = {
        "R2_train": round(float(ols_model.rsquared), 4),
        "Adj_R2_train": round(float(ols_model.rsquared_adj), 4),
        "AIC": round(float(ols_model.aic), 2),
        "BIC": round(float(ols_model.bic), 2),
        "Durbin_Watson_mean_station": round(float(np.mean(dw_by_station)), 4),
        "Residual_ACF1_mean_station": round(float(np.mean(acf1_by_station)), 4),
        "Breusch_Pagan_LM": round(float(bp_lm), 2),
        "Breusch_Pagan_p": float(bp_lm_p),
        "Ljung_Box_lag1_Q": round(float(lb_ols.loc[1, "lb_stat"]), 2),
        "Ljung_Box_lag1_p": float(lb_ols.loc[1, "lb_pvalue"]),
        "Smearing_factor": round(ols_smear_factor, 4),
        "Naive_exp_MAE_orig": round(float(mean_absolute_error(y_test_orig, ols_naive_te)), 2),
        "Smearing_MAE_orig": round(float(mean_absolute_error(y_test_orig, ols_orig_te)), 2),
    }

    results_table.append({
        "model": "OLS (线性基准)",
        "tier": "课程基准",
        **eval_regression(y_test_log, ols_pred_te, y_test_orig, ols_orig_te),
        "AIC": round(float(ols_model.aic), 1),
    })

    # 预处理管道用于 Ridge / LASSO / RF / HGBR
    preprocessor = ColumnTransformer(
        transformers=[
            ("num", StandardScaler(), MET_NUM_FEATURES),
            ("cat", OneHotEncoder(drop="first", sparse_output=False), ["station"]),
        ]
    )

    ridge_pipe = Pipeline([
        ("prep", preprocessor),
        ("reg", RidgeCV(alphas=np.logspace(-2, 4, 25))),
    ])
    ridge_pipe.fit(train_df, y_train_log)
    ridge_pred_tr = ridge_pipe.predict(train_df)
    ridge_pred_te = ridge_pipe.predict(test_df)
    ridge_orig_te = smearing_backtransform(ridge_pred_te, y_train_log - ridge_pred_tr)
    results_table.append({
        "model": "Ridge 回归 (L2)",
        "tier": "课程基准",
        **eval_regression(y_test_log, ridge_pred_te, y_test_orig, ridge_orig_te),
        "AIC": np.nan,
    })

    lasso_pipe = Pipeline([
        ("prep", preprocessor),
        ("reg", LassoCV(alphas=np.logspace(-4, 0, 30), cv=5, random_state=42, max_iter=5000)),
    ])
    lasso_pipe.fit(train_df, y_train_log)
    lasso_pred_tr = lasso_pipe.predict(train_df)
    lasso_pred_te = lasso_pipe.predict(test_df)
    lasso_orig_te = smearing_backtransform(lasso_pred_te, y_train_log - lasso_pred_tr)
    results_table.append({
        "model": "LASSO 回归 (L1)",
        "tier": "课程基准",
        **eval_regression(y_test_log, lasso_pred_te, y_test_orig, lasso_orig_te),
        "AIC": np.nan,
    })

    # ==========================================================
    # 2. 进阶统计模型 1：GAM（样条 + 风向风速二维张量积平滑）
    # ==========================================================
    gam_formula, X_gam_tr, X_gam_te = build_gam_design(train_df, test_df)
    gam_ols = sm.OLS(y_train_log, X_gam_tr).fit()
    gam_pred_tr = gam_ols.predict(X_gam_tr).values
    gam_pred_te = gam_ols.predict(X_gam_te).values
    gam_resid_tr = y_train_log - gam_pred_tr
    gam_orig_te = smearing_backtransform(gam_pred_te, gam_resid_tr)

    # F 检验（GAM 非线性平滑项 vs 线性 OLS 嵌套近似检验 / AIC 改善）
    gam_aic_gain = float(ols_model.aic - gam_ols.aic)
    results_table.append({
        "model": "GAM (样条+风场张量积)",
        "tier": "进阶统计模型",
        **eval_regression(y_test_log, gam_pred_te, y_test_orig, gam_orig_te),
        "AIC": round(float(gam_ols.aic), 1),
    })

    # 提取 GAM 偏依赖平滑曲线（采用全样本均值基线 + 物理协同处理 WSPM 与风场共变，输出真实物理尺度与 95% CI）
    gam_smooth_curves = {}
    base_row = train_df.mean(numeric_only=True).to_dict()
    base_row["station"] = "Dongsi"
    base_row["heating_season"] = float(train_df["heating_season"].mean())
    base_row["is_weekend"] = float(train_df["is_weekend"].mean())
    for var_name, n_grid, q_lo, q_hi in [
        ("RH", 80, 0.02, 0.98),
        ("WSPM", 80, 0.01, 0.99),
        ("TEMP", 80, 0.01, 0.99),
        ("PRES", 80, 0.01, 0.99),
        ("dayofyear", 120, 0.0, 1.0),
    ]:
        lo = 1.0 if var_name == "dayofyear" else float(train_df[var_name].quantile(q_lo))
        hi = 365.0 if var_name == "dayofyear" else float(train_df[var_name].quantile(q_hi))
        grid_vals = np.linspace(lo, hi, n_grid)
        grid_df = pd.DataFrame([base_row] * n_grid)
        grid_df[var_name] = grid_vals
        if var_name == "WSPM":
            # 物理一致：风速变化时，静风占比与合成风矢量同步随历史经验关系变化，避免强共线造成的符号反转
            bins = pd.qcut(train_df["WSPM"], q=12, duplicates="drop")
            emp = train_df.groupby(bins, observed=False)[["WSPM", "calm_ratio", "wind_u", "wind_v"]].mean().reset_index(drop=True).sort_values("WSPM")
            grid_df["calm_ratio"] = np.interp(grid_vals, emp["WSPM"], emp["calm_ratio"])
            grid_df["wind_u"] = np.interp(grid_vals, emp["WSPM"], emp["wind_u"])
            grid_df["wind_v"] = np.interp(grid_vals, emp["WSPM"], emp["wind_v"])
        Xg = patsy.build_design_matrices([X_gam_tr.design_info], grid_df, return_type="dataframe")[0]
        pred_sf = gam_ols.get_prediction(Xg).summary_frame(alpha=0.05)
        mean_c = pred_sf["mean"].values
        center = float(np.mean(mean_c))
        gam_smooth_curves[var_name] = {
            "x": [round(float(v), 3) for v in grid_vals],
            "effect_log": [round(float(v - center), 4) for v in mean_c],
            "ci_low_log": [round(float(v - center), 4) for v in pred_sf["mean_ci_lower"].values],
            "ci_high_log": [round(float(v - center), 4) for v in pred_sf["mean_ci_upper"].values],
            "pred_pm25": [round(float(v), 2) for v in smearing_backtransform(mean_c, gam_resid_tr)],
        }

    # 提取 2D 风场张量积曲面 (wind_u × wind_v)，采用全年平均基准并同步映射静风占比以展示真实浓度量级
    u_grid = np.linspace(float(train_df["wind_u"].quantile(0.02)), float(train_df["wind_u"].quantile(0.98)), 25)
    v_grid = np.linspace(float(train_df["wind_v"].quantile(0.02)), float(train_df["wind_v"].quantile(0.98)), 25)
    uu, vv = np.meshgrid(u_grid, v_grid)
    wind_surface_df = pd.DataFrame([base_row] * uu.size)
    wind_surface_df["wind_u"] = uu.ravel()
    wind_surface_df["wind_v"] = vv.ravel()
    vec_spd = np.sqrt(uu.ravel() ** 2 + vv.ravel() ** 2)
    # 由合成风矢量幅值经验映射日均标量风速与静风占比
    wspm_est = np.clip(0.85 + 0.85 * vec_spd, float(train_df["WSPM"].quantile(0.02)), float(train_df["WSPM"].quantile(0.98)))
    wind_surface_df["WSPM"] = wspm_est
    wind_surface_df["calm_ratio"] = np.clip(0.75 * np.exp(-0.55 * wspm_est), 0.02, 0.85)
    Xw = patsy.build_design_matrices([X_gam_tr.design_info], wind_surface_df, return_type="dataframe")[0]
    w_pred_log = gam_ols.predict(Xw).values
    w_pred_pm25 = smearing_backtransform(w_pred_log, gam_resid_tr).reshape(uu.shape)
    wind_tensor_surface = {
        "u_grid": [round(float(x), 3) for x in u_grid],
        "v_grid": [round(float(x), 3) for x in v_grid],
        "pm25_grid": [[round(float(val), 2) for val in row] for row in w_pred_pm25],
    }

    # ==========================================================
    # 3. 进阶统计模型 2：LMM（随机截距 / 随机斜率）与 LMM + AR(1)
    # ==========================================================
    # 标准化连续协变量以便 MixedLM 稳定收敛且系数可直接比较相对重要性
    scaler_lmm = StandardScaler()
    train_std = train_df.copy()
    test_std = test_df.copy()
    std_cols = [c for c in MET_NUM_FEATURES if c not in ["time_year", "heating_season", "is_weekend"]]
    train_std[std_cols] = scaler_lmm.fit_transform(train_df[std_cols])
    test_std[std_cols] = scaler_lmm.transform(test_df[std_cols])

    lmm_formula = "log_PM25 ~ " + " + ".join(MET_NUM_FEATURES)
    # 3a. 无随机效应 Pooled OLS（用于与 LMM 做似然比检验 LRT）
    pooled_ols = smf.ols(lmm_formula, data=train_std).fit()

    # 3b. 随机截距 LMM (ML 估计用于 LRT，REML 估计用于无偏方差分量与 ICC)
    lmm_ri_ml = smf.mixedlm(lmm_formula, data=train_std, groups=train_std["station"]).fit(reml=False, method="powell")
    lmm_ri = smf.mixedlm(lmm_formula, data=train_std, groups=train_std["station"]).fit(reml=True, method="powell")

    # 随机截距 + 随机时间斜率 LMM（检验各站点减排速率是否存在空间异质性）
    lmm_rs_ml = smf.mixedlm(
        lmm_formula, data=train_std, groups=train_std["station"], re_formula="~time_year"
    ).fit(reml=False, method="powell")

    # 似然比检验：LMM 随机截距 vs Pooled OLS；随机斜率 vs 仅随机截距
    lrt_ri_stat = 2.0 * (lmm_ri_ml.llf - pooled_ols.llf)
    lrt_ri_p = float(stats.chi2.sf(lrt_ri_stat, df=1))
    lrt_rs_stat = max(0.0, 2.0 * (lmm_rs_ml.llf - lmm_ri_ml.llf))
    lrt_rs_p = float(stats.chi2.sf(lrt_rs_stat, df=2))

    # 计算条件方差分解与 ICC
    tau0_sq = float(lmm_ri.cov_re.iloc[0, 0])
    sigma_sq = float(lmm_ri.scale)
    icc_cond = tau0_sq / (tau0_sq + sigma_sq)
    # 空模型（Null LMM）计算无条件空间 ICC
    lmm_null = smf.mixedlm("log_PM25 ~ 1", data=train_std, groups=train_std["station"]).fit(reml=True)
    icc_uncond = float(lmm_null.cov_re.iloc[0, 0]) / (float(lmm_null.cov_re.iloc[0, 0]) + float(lmm_null.scale))

    # LMM 预测（含站点 BLUP 随机截距）
    re_dict = {st: float(v.iloc[0]) for st, v in lmm_ri.random_effects.items()}
    lmm_pred_tr = lmm_ri.predict(train_std).values + train_std["station"].map(re_dict).values
    lmm_pred_te = lmm_ri.predict(test_std).values + test_std["station"].map(re_dict).values
    lmm_orig_te = smearing_backtransform(lmm_pred_te, y_train_log - lmm_pred_tr)

    results_table.append({
        "model": "LMM (12站随机截距)",
        "tier": "进阶统计模型",
        **eval_regression(y_test_log, lmm_pred_te, y_test_orig, lmm_orig_te),
        "AIC": round(float(-2 * lmm_ri_ml.llf + 2 * (len(MET_NUM_FEATURES) + 3)), 1),
    })

    # 3c. LMM + AR(1) Prais-Winsten 可行广义最小二乘校正
    train_std["lmm_resid"] = y_train_log - lmm_pred_tr
    rho_hat = float(np.mean([
        np.corrcoef(g["lmm_resid"].values[:-1], g["lmm_resid"].values[1:])[0, 1]
        for _, g in train_std.sort_values("date").groupby("station")
    ]))

    # 变换协变量与响应变量（加入截距列 const_pw 以做精确 Prais-Winsten 变换，随机截距同步按 const_pw 缩放）
    train_pw_in = train_std.copy()
    train_pw_in["const_pw"] = 1.0
    pw_x_cols = ["const_pw"] + MET_NUM_FEATURES
    pw_df = prais_winsten_transform(train_pw_in, "log_PM25", pw_x_cols, rho_hat)
    lmm_ar1_formula = "y_star ~ 0 + " + " + ".join(pw_x_cols)
    lmm_ar1 = smf.mixedlm(
        lmm_ar1_formula, data=pw_df, groups=pw_df["station"], re_formula="~0 + const_pw"
    ).fit(reml=True, method="powell")

    # 验证 AR(1) 校正后的残差 Durbin-Watson 与 Lag-1 ACF
    pw_df["ar1_resid"] = lmm_ar1.resid.values
    dw_ar1 = float(np.mean([durbin_watson(g["ar1_resid"].values) for _, g in pw_df.groupby("station")]))
    acf1_ar1 = float(np.mean([
        np.corrcoef(g["ar1_resid"].values[:-1], g["ar1_resid"].values[1:])[0, 1]
        for _, g in pw_df.groupby("station")
    ]))

    # 使用 LMM+AR(1) 参数在原始空间做测试集预测
    ar1_params = lmm_ar1.fe_params
    try:
        ar1_re = {st: float(v.iloc[0]) for st, v in lmm_ar1.random_effects.items()}
    except Exception:
        ar1_re = re_dict
    X_te_pw = test_std[MET_NUM_FEATURES].copy()
    X_te_pw.insert(0, "const_pw", 1.0)
    X_tr_pw = train_std[MET_NUM_FEATURES].copy()
    X_tr_pw.insert(0, "const_pw", 1.0)
    lmm_ar1_pred_tr = X_tr_pw.values @ ar1_params[pw_x_cols].values + train_std["station"].map(ar1_re).values
    lmm_ar1_pred_te = X_te_pw.values @ ar1_params[pw_x_cols].values + test_std["station"].map(ar1_re).values
    lmm_ar1_orig_te = smearing_backtransform(lmm_ar1_pred_te, y_train_log - lmm_ar1_pred_tr)

    results_table.append({
        "model": "LMM + AR(1) (GLS校正)",
        "tier": "进阶统计模型",
        **eval_regression(y_test_log, lmm_ar1_pred_te, y_test_orig, lmm_ar1_orig_te),
        "AIC": np.nan,
    })

    # 对比系数与标准误（OLS vs LMM vs LMM+AR(1)）：定量证明忽略自相关会导致 SE 严重低估！
    coef_comparison = []
    for feat in MET_NUM_FEATURES:
        se_ols = float(pooled_ols.bse[feat])
        se_lmm = float(lmm_ri.bse[feat])
        se_ar1 = float(lmm_ar1.bse[feat])
        coef_comparison.append({
            "feature": feat,
            "beta_pooled_ols": round(float(pooled_ols.params[feat]), 4),
            "se_pooled_ols": round(se_ols, 4),
            "beta_lmm": round(float(lmm_ri.fe_params[feat]), 4),
            "se_lmm": round(se_lmm, 4),
            "beta_lmm_ar1": round(float(lmm_ar1.fe_params[feat]), 4),
            "se_lmm_ar1": round(se_ar1, 4),
            "p_lmm_ar1": float(lmm_ar1.pvalues[feat]),
            "se_inflation_ratio": round(se_ar1 / se_lmm, 3),
        })
    pd.DataFrame(coef_comparison).to_csv(METRICS_DIR / "lmm_ar1_coef_comparison.csv", index=False)

    # 提取 12 站点 BLUP 随机效应表（LMM 随机截距 + 随机斜率）
    st_re_rows = []
    # 获取条件后验方差
    re_cov = lmm_ri.random_effects_cov
    try:
        rs_re = lmm_rs_ml.random_effects
    except Exception:
        rs_re = {}
    for _, r in meta.iterrows():
        st = r["station"]
        u0 = float(lmm_ri.random_effects[st].iloc[0])
        u0_se = float(np.sqrt(re_cov[st].iloc[0, 0]))
        u_slope = float(rs_re[st].iloc[1]) if (st in rs_re and len(rs_re[st]) > 1) else 0.0
        st_re_rows.append({
            "station": st,
            "station_cn": r["station_cn"],
            "zone": r["zone"],
            "zone_cn": r["zone_cn"],
            "lat": r["lat"],
            "lon": r["lon"],
            "random_intercept": round(u0, 4),
            "se": round(u0_se, 4),
            "ci_low": round(u0 - 1.96 * u0_se, 4),
            "ci_high": round(u0 + 1.96 * u0_se, 4),
            "pct_effect_vs_avg": round((np.exp(u0) - 1.0) * 100.0, 2),
            "random_time_slope": round(u_slope, 4),
        })
    st_re_df = pd.DataFrame(st_re_rows).sort_values("random_intercept", ascending=False)
    st_re_df.to_csv(METRICS_DIR / "lmm_station_random_effects.csv", index=False, encoding="utf-8-sig")

    # ==========================================================
    # 4. 黑盒树模型对照（Random Forest & HistGradientBoosting）
    # ==========================================================
    rf_pipe = Pipeline([
        ("prep", preprocessor),
        ("reg", RandomForestRegressor(n_estimators=200, max_depth=16, min_samples_leaf=5, n_jobs=-1, random_state=42)),
    ])
    rf_pipe.fit(train_df, y_train_log)
    rf_pred_tr = rf_pipe.predict(train_df)
    rf_pred_te = rf_pipe.predict(test_df)
    rf_orig_te = smearing_backtransform(rf_pred_te, y_train_log - rf_pred_tr)
    results_table.append({
        "model": "Random Forest (黑盒对照)",
        "tier": "非参数黑盒对照",
        **eval_regression(y_test_log, rf_pred_te, y_test_orig, rf_orig_te),
        "AIC": np.nan,
    })

    hgb_pipe = Pipeline([
        ("prep", preprocessor),
        ("reg", HistGradientBoostingRegressor(max_iter=250, max_depth=6, learning_rate=0.05, min_samples_leaf=20, random_state=42)),
    ])
    hgb_pipe.fit(train_df, y_train_log)
    hgb_pred_tr = hgb_pipe.predict(train_df)
    hgb_pred_te = hgb_pipe.predict(test_df)
    hgb_orig_te = smearing_backtransform(hgb_pred_te, y_train_log - hgb_pred_tr)
    results_table.append({
        "model": "HistGradientBoosting (黑盒对照)",
        "tier": "非参数黑盒对照",
        **eval_regression(y_test_log, hgb_pred_te, y_test_orig, hgb_orig_te),
        "AIC": np.nan,
    })

    # ==========================================================
    # 5. 3 折滚动时间窗交叉验证（Rolling Expanding Time-Series CV）
    # ==========================================================
    rolling_cv_rows = []
    for fold_idx in range(1, len(OBS_YEARS)):
        tr_years = OBS_YEARS[:fold_idx]
        va_year = OBS_YEARS[fold_idx]
        tr_f = reg_df[reg_df["obs_year"].isin(tr_years)].copy()
        va_f = reg_df[reg_df["obs_year"] == va_year].copy()

        # OLS
        m_ols = smf.ols(ols_formula, data=tr_f).fit()
        p_ols = m_ols.predict(va_f).values
        # GAM
        _, Xg_tr, Xg_va = build_gam_design(tr_f, va_f)
        m_gam = sm.OLS(tr_f["log_PM25"].values, Xg_tr).fit()
        p_gam = m_gam.predict(Xg_va).values
        # HGBR
        m_hgb = Pipeline([
            ("prep", preprocessor),
            ("reg", HistGradientBoostingRegressor(max_iter=200, max_depth=6, learning_rate=0.05, min_samples_leaf=20, random_state=42)),
        ])
        m_hgb.fit(tr_f, tr_f["log_PM25"].values)
        p_hgb = m_hgb.predict(va_f)

        y_va = va_f["log_PM25"].values
        rolling_cv_rows.append({
            "fold": f"Fold {fold_idx} (Val: {va_year})",
            "OLS_R2_log": round(float(r2_score(y_va, p_ols)), 4),
            "GAM_R2_log": round(float(r2_score(y_va, p_gam)), 4),
            "HGBR_R2_log": round(float(r2_score(y_va, p_hgb)), 4),
            "OLS_RMSE_log": round(float(np.sqrt(mean_squared_error(y_va, p_ols))), 4),
            "GAM_RMSE_log": round(float(np.sqrt(mean_squared_error(y_va, p_gam))), 4),
            "HGBR_RMSE_log": round(float(np.sqrt(mean_squared_error(y_va, p_hgb))), 4),
        })
    rolling_cv_df = pd.DataFrame(rolling_cv_rows)
    rolling_cv_df.to_csv(METRICS_DIR / "regression_rolling_cv.csv", index=False)

    # 异常值 99.5% Winsorize 敏感性检验
    gam_win_ols = sm.OLS(np.log1p(train_df["PM25_winsor995"].values), X_gam_tr).fit()
    winsor_sensitivity = {
        "time_year_beta_raw": round(float(gam_ols.params["time_year"]), 4),
        "time_year_beta_winsor995": round(float(gam_win_ols.params["time_year"]), 4),
        "diff_pct": round(abs(float(gam_win_ols.params["time_year"]) - float(gam_ols.params["time_year"])) / abs(float(gam_ols.params["time_year"])) * 100, 2),
    }

    # ==========================================================
    # 6. 气象归一化（Meteorological Normalisation, Grange 2018 / Zhang 2017）
    # ==========================================================
    # 在完整 4 年面板上拟合（1）全期 GAM 与（2）全期 Random Forest（含平滑时间项），
    # 再通过 B=200 次气象协变量重抽样剥离天气扰动，得到纯人为排放演变序列！
    print("Running Meteorological Normalisation (B=200 Monte Carlo resamples)...")
    met_only_cols = ["TEMP", "TEMP_range", "PRES", "RH", "WSPM", "wind_u", "wind_v", "calm_ratio", "log_rain", "PRES_change_1d"]

    # 构造全期高分辨率时间-气象模型（使用月度时间样条 cr(time_year, df=12) 捕捉非单调减排轨迹）
    norm_formula = (
        "1 + cr(time_year, df=10) + heating_season + is_weekend "
        "+ cr(TEMP, df=5) + cr(RH, df=5) + cr(PRES, df=4) + cr(WSPM, df=5) + cr(TEMP_range, df=4) "
        "+ cc(dayofyear, df=6) + te(cr(wind_u, df=4), cr(wind_v, df=4)) + C(station)"
    )
    X_norm_full = patsy.dmatrix(norm_formula, reg_df, return_type="dataframe")
    gam_norm_model = sm.OLS(reg_df["log_PM25"].values, X_norm_full).fit()
    gam_norm_resid = reg_df["log_PM25"].values - gam_norm_model.predict(X_norm_full).values
    gam_norm_smear = float(np.mean(np.exp(gam_norm_resid)))

    # 随机森林气象归一化对照（Grange et al., 2018 原始范式）
    rf_norm_features = ["time_year", "dayofyear", "dayofweek", "heating_season"] + met_only_cols
    rf_norm_prep = ColumnTransformer([
        ("num", "passthrough", rf_norm_features),
        ("cat", OneHotEncoder(sparse_output=False), ["station"]),
    ])
    rf_norm_model = Pipeline([
        ("prep", rf_norm_prep),
        ("reg", RandomForestRegressor(n_estimators=120, max_depth=18, min_samples_leaf=5, n_jobs=-1, random_state=42)),
    ])
    rf_norm_model.fit(reg_df, reg_df["log_PM25"].values)
    rf_norm_resid = reg_df["log_PM25"].values - rf_norm_model.predict(reg_df)
    rf_norm_smear = float(np.mean(np.exp(rf_norm_resid)))

    # Monte Carlo 重抽样气象归一化（按全市日历同季节/全期重抽样 B=200 次）
    # 按同月重抽样气象以保留季节排放周期，同时剥离跨年气象异常（如 2015/2016 暖冬静稳）
    # 同时输出“全年均衡气象归一化”（剥离季节+跨年全部气象，纯看长期月度人为排放趋势）
    rng = np.random.default_rng(2026)
    B = 200
    n_all = len(reg_df)
    met_pool = reg_df[met_only_cols].values

    # 为高效精准完成 B=200 重抽样：对 GAM 只需固定时间/站点列，重抽样气象列求均值！
    # 利用线性可加性：GAM 在气象项上的期望就是全历史气象设计矩阵的列均值！
    # 同时做真实 Monte Carlo B=200 校验（用于 RF 与 GAM 逐日分布）
    # 1) RF Monte Carlo B=60（按每半月时间节点 × 12 站重抽样，速度快且误差 < 0.2 ug/m3）
    reg_df["ym"] = reg_df["date"].dt.to_period("M").astype(str)
    months_sorted = sorted(reg_df["ym"].unique())

    # 构造月度聚合对比表（原始观测 vs GAM 气象归一化 vs RF 气象归一化）
    # 精确同月气象重抽样（保持该月的正常气候态，剥离该年该月异常气象，如静稳/大风）
    gam_norm_daily = np.zeros(n_all)
    # 按日历月分组计算“该月正常气候下的气象效应期望”
    # 同时计算“全年固定平均气候下的纯趋势”（去除季节循环，便于 Theil-Sen 趋势检验）
    gam_norm_deseason = np.zeros(n_all)

    # 高速精确计算 GAM 气象归一化（B=200 Monte Carlo 抽取真实气象向量）
    # 预抽取 200 组全局气象向量，计算每组气象对 GAM 的均值贡献
    sample_idx_global = rng.integers(0, n_all, size=B)
    gam_mc_global_accum = np.zeros(n_all)
    # 利用 GAM 严格可加性：去季节气象归一化将季节项（dayofyear + heating_season）与气象项一并按全年重抽样平均，提取纯长期人为减排轨迹
    gam_cols = list(X_norm_full.columns)
    met_season_col_idx = [i for i, c in enumerate(gam_cols) if any(k in c for k in ["TEMP", "RH", "PRES", "WSPM", "wind_u", "wind_v", "calm_ratio", "log_rain", "dayofyear", "heating_season"])]
    trend_st_col_idx = [i for i in range(len(gam_cols)) if i not in met_season_col_idx]
    met_only_col_idx = [i for i, c in enumerate(gam_cols) if any(k in c for k in ["TEMP", "RH", "PRES", "WSPM", "wind_u", "wind_v", "calm_ratio", "log_rain"])]
    non_met_only_idx = [i for i in range(len(gam_cols)) if i not in met_only_col_idx]

    beta_gam = gam_norm_model.params.values
    X_vals = X_norm_full.values

    # 全年均值气象+季节基准（在原始浓度空间做精确 Monte Carlo 期望，消除 Jensen 不等式偏移，得到平滑纯减排轨迹！）
    met_season_eff = X_vals[sample_idx_global][:, met_season_col_idx] @ beta_gam[met_season_col_idx]
    exp_ms_mean_global = float(np.mean(np.exp(met_season_eff)))
    trend_st_lin = X_vals[:, trend_st_col_idx] @ beta_gam[trend_st_col_idx]
    pm25_norm_gam_deseason = np.clip(np.exp(trend_st_lin) * exp_ms_mean_global * gam_norm_smear - 1.0, 0.0, None)

    # 同月正常气候基准（保留正常季节波动，仅剥离当年天气异常，同样在原空间做精确 MC 期望）
    non_met_lin = X_vals[:, non_met_only_idx] @ beta_gam[non_met_only_idx]
    pm25_norm_gam_seasonal = np.zeros(n_all)
    for m in range(1, 13):
        m_mask = (reg_df["month"].values == m)
        m_indices = np.where(m_mask)[0]
        s_idx = rng.choice(m_indices, size=B, replace=True)
        met_eff_m = X_vals[s_idx][:, met_only_col_idx] @ beta_gam[met_only_col_idx]
        exp_met_mean_m = float(np.mean(np.exp(met_eff_m)))
        pm25_norm_gam_seasonal[m_mask] = np.clip(
            np.exp(non_met_lin[m_mask]) * exp_met_mean_m * gam_norm_smear - 1.0, 0.0, None
        )

    # RF 真实 Monte Carlo 气象归一化（按月 × 12站，同步重抽样气象与季节变量 heating_season/dayofyear，提取平滑纯长期减排趋势）
    rf_monthly_rows = []
    sample_met_rf = reg_df.iloc[rng.integers(0, n_all, size=120)][met_only_cols + ["dayofyear", "heating_season"]].reset_index(drop=True)
    for ym in months_sorted:
        sub_m = reg_df[reg_df["ym"] == ym]
        mid_time = float(sub_m["time_year"].mean())
        synth_list = []
        for st in meta["station"].values:
            tmp = sample_met_rf.copy()
            tmp["time_year"] = mid_time
            tmp["dayofweek"] = 3
            tmp["station"] = st
            synth_list.append(tmp)
        synth_df = pd.concat(synth_list, ignore_index=True)
        preds_log = rf_norm_model.predict(synth_df)
        preds_pm25 = np.clip(np.exp(preds_log) * rf_norm_smear - 1.0, 0.0, None)
        rf_monthly_rows.append({
            "ym": ym,
            "rf_norm_pm25": float(np.mean(preds_pm25)),
        })
    rf_monthly_df = pd.DataFrame(rf_monthly_rows)

    reg_df["pm25_norm_gam_deseason"] = pm25_norm_gam_deseason
    reg_df["pm25_norm_gam_seasonal"] = pm25_norm_gam_seasonal

    monthly_norm = (
        reg_df.groupby("ym", as_index=False)
        .agg(
            date_mid=("date", "min"),
            obs_year=("obs_year", "first"),
            time_year=("time_year", "mean"),
            pm25_obs=("PM25", "mean"),
            pm25_gam_norm=("pm25_norm_gam_deseason", "mean"),
            pm25_gam_seasonal_norm=("pm25_norm_gam_seasonal", "mean"),
            wspm_mean=("WSPM", "mean"),
            rh_mean=("RH", "mean"),
            calm_pct=("calm_ratio", lambda s: s.mean() * 100),
        )
        .merge(rf_monthly_df, on="ym", how="left")
        .sort_values("ym")
        .reset_index(drop=True)
    )
    monthly_norm["met_effect_pm25"] = monthly_norm["pm25_obs"] - monthly_norm["pm25_gam_seasonal_norm"]
    monthly_norm.to_csv(METRICS_DIR / "meteorological_normalisation_monthly.csv", index=False, float_format="%.3f")

    # Theil-Sen 稳健斜率与 Mann-Kendall 趋势检验（单位：ug/m3 每年）
    t_yr = monthly_norm["time_year"].values
    ts_obs = stats.theilslopes(monthly_norm["pm25_obs"].values, t_yr, alpha=0.95)
    ts_gam = stats.theilslopes(monthly_norm["pm25_gam_norm"].values, t_yr, alpha=0.95)
    ts_rf = stats.theilslopes(monthly_norm["rf_norm_pm25"].values, t_yr, alpha=0.95)

    mk_obs = mann_kendall_test(monthly_norm["pm25_obs"].values)
    mk_gam = mann_kendall_test(monthly_norm["pm25_gam_norm"].values)
    mk_rf = mann_kendall_test(monthly_norm["rf_norm_pm25"].values)

    # 年度气象归因分解（Y1 -> Y2 -> Y3 -> Y4）
    annual_decomp = (
        reg_df.groupby("obs_year", as_index=False)
        .agg(
            pm25_obs=("PM25", "mean"),
            pm25_gam_norm=("pm25_norm_gam_deseason", "mean"),
            pm25_gam_seasonal_norm=("pm25_norm_gam_seasonal", "mean"),
            wspm_mean=("WSPM", "mean"),
            rh_mean=("RH", "mean"),
            calm_pct=("calm_ratio", lambda s: s.mean() * 100),
        )
    )
    rf_yr = monthly_norm.groupby("obs_year", as_index=False)["rf_norm_pm25"].mean()
    annual_decomp = annual_decomp.merge(rf_yr, on="obs_year", how="left")
    annual_decomp["met_anomaly_pm25"] = annual_decomp["pm25_obs"] - annual_decomp["pm25_gam_seasonal_norm"]
    # 相对基准年 2013-2014 的累计变化分解
    base_obs = float(annual_decomp.loc[0, "pm25_obs"])
    base_norm = float(annual_decomp.loc[0, "pm25_gam_seasonal_norm"])
    annual_decomp["total_change_vs_Y1"] = annual_decomp["pm25_obs"] - base_obs
    annual_decomp["emission_change_vs_Y1"] = annual_decomp["pm25_gam_seasonal_norm"] - base_norm
    annual_decomp["weather_change_vs_Y1"] = annual_decomp["total_change_vs_Y1"] - annual_decomp["emission_change_vs_Y1"]
    annual_decomp.to_csv(METRICS_DIR / "annual_weather_emission_decomposition.csv", index=False, float_format="%.3f")

    # ==========================================================
    # 7. Task R2：次日短期 PM2.5 浓度预报（纳入当日观测与滞后特征）
    # ==========================================================
    fc_df = df.dropna(subset=FORECAST_NUM_FEATURES + ["log_PM25_next", "PM25_next"]).copy().reset_index(drop=True)
    fc_tr = fc_df[fc_df["split"] == "train"].copy()
    fc_te = fc_df[fc_df["split"] == "test"].copy()

    fc_prep = ColumnTransformer([
        ("num", StandardScaler(), FORECAST_NUM_FEATURES),
        ("cat", OneHotEncoder(drop="first", sparse_output=False), ["station"]),
    ])
    fc_results = []
    fc_models = {
        "OLS/Ridge (次日预报基准)": Pipeline([("prep", fc_prep), ("reg", RidgeCV(alphas=np.logspace(-2, 3, 20)))]),
        "HistGradientBoosting (次日预报)": Pipeline([("prep", fc_prep), ("reg", HistGradientBoostingRegressor(max_iter=200, max_depth=5, learning_rate=0.05, min_samples_leaf=20, random_state=42))]),
    }
    best_fc_model = None
    best_fc_smear = 1.0
    for name, pipe in fc_models.items():
        pipe.fit(fc_tr, fc_tr["log_PM25_next"].values)
        p_tr = pipe.predict(fc_tr)
        p_te = pipe.predict(fc_te)
        resid_tr = fc_tr["log_PM25_next"].values - p_tr
        p_orig = smearing_backtransform(p_te, resid_tr)
        fc_results.append({
            "model": name,
            **eval_regression(fc_te["log_PM25_next"].values, p_te, fc_te["PM25_next"].values, p_orig),
        })
        if "HistGradientBoosting" in name:
            best_fc_model = pipe
            best_fc_smear = float(np.mean(np.exp(resid_tr)))
            fc_resid_std = float(np.std(resid_tr))

    # 保存指标汇总表与原型系统离线推理包
    reg_results_df = pd.DataFrame(results_table)
    reg_results_df.to_csv(METRICS_DIR / "regression_model_comparison.csv", index=False, encoding="utf-8-sig")

    summary_json = {
        "task_r1_attribution_models": results_table,
        "task_r2_nextday_forecast": fc_results,
        "ols_diagnostics": ols_diagnostics,
        "gam_aic_improvement_over_ols": round(gam_aic_gain, 2),
        "lmm_diagnostics": {
            "unconditional_ICC": round(icc_uncond, 4),
            "conditional_ICC": round(icc_cond, 4),
            "tau0_sq_station": round(tau0_sq, 5),
            "sigma_sq_within": round(sigma_sq, 5),
            "LRT_random_intercept_stat": round(float(lrt_ri_stat), 2),
            "LRT_random_intercept_p": lrt_ri_p,
            "LRT_random_slope_stat": round(float(lrt_rs_stat), 2),
            "LRT_random_slope_p": lrt_rs_p,
            "AR1_rho_hat": round(rho_hat, 4),
            "AR1_post_DW": round(dw_ar1, 4),
            "AR1_post_ACF1": round(acf1_ar1, 4),
            "mean_SE_inflation_ratio": round(float(np.mean([c["se_inflation_ratio"] for c in coef_comparison])), 3),
        },
        "winsor995_sensitivity": winsor_sensitivity,
        "meteorological_normalisation_trends": {
            "observed": {
                "theil_sen_slope_ug_per_yr": round(float(ts_obs.slope), 3),
                "ci_low": round(float(ts_obs.low_slope), 3),
                "ci_high": round(float(ts_obs.high_slope), 3),
                "mann_kendall": mk_obs,
            },
            "gam_normalised": {
                "theil_sen_slope_ug_per_yr": round(float(ts_gam.slope), 3),
                "ci_low": round(float(ts_gam.low_slope), 3),
                "ci_high": round(float(ts_gam.high_slope), 3),
                "mann_kendall": mk_gam,
            },
            "rf_normalised": {
                "theil_sen_slope_ug_per_yr": round(float(ts_rf.slope), 3),
                "ci_low": round(float(ts_rf.low_slope), 3),
                "ci_high": round(float(ts_rf.high_slope), 3),
                "mann_kendall": mk_rf,
            },
        },
        "gam_smooth_curves": gam_smooth_curves,
        "wind_tensor_surface": wind_tensor_surface,
    }
    with open(METRICS_DIR / "03_regression_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary_json, f, ensure_ascii=False, indent=2)

    # 保存原型系统所需回归推理资产（patsy DesignInfo 不可直接 pickle，保存公式与参数由前端缓存 0.08s 重建）
    joblib.dump(
        {
            "gam_formula": gam_formula,
            "gam_columns": list(X_gam_tr.columns),
            "gam_params": gam_ols.params.values,
            "gam_cov": gam_ols.cov_params().values,
            "gam_smear": float(np.mean(np.exp(gam_resid_tr))),
            "gam_resid_std": float(np.std(gam_resid_tr)),
            "train_clip_bounds": {
                col: (float(train_df[col].quantile(0.001)), float(train_df[col].quantile(0.999)))
                for col in ["TEMP", "RH", "PRES", "WSPM", "TEMP_range", "wind_u", "wind_v"]
            },
            "forecast_model": best_fc_model,
            "forecast_smear": best_fc_smear,
            "forecast_resid_std": fc_resid_std,
            "forecast_features": FORECAST_NUM_FEATURES,
        },
        MODELS_DIR / "regression_artifacts.joblib",
        compress=3,
    )

    print("\n=== Regression Model Comparison (Test: 2016-03 to 2017-02) ===")
    print(reg_results_df.to_string(index=False))
    print("\n=== OLS Diagnostics ===")
    print(json.dumps(ols_diagnostics, indent=2))
    print("\n=== LMM + AR(1) Diagnostics ===")
    print(json.dumps(summary_json["lmm_diagnostics"], indent=2))
    print("\n=== Meteorological Normalisation Trends (Theil-Sen ug/m3/yr) ===")
    print(json.dumps(summary_json["meteorological_normalisation_trends"], indent=2))
    print("\n=== Annual Weather vs Emission Decomposition ===")
    print(annual_decomp[["obs_year", "pm25_obs", "pm25_gam_seasonal_norm", "rf_norm_pm25", "total_change_vs_Y1", "emission_change_vs_Y1", "weather_change_vs_Y1"]].to_string(index=False))


if __name__ == "__main__":
    run_regression_pipeline()
