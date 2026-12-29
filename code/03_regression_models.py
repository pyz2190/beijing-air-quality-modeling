# -*- coding: utf-8 -*-
"""同日回归与跨年验证、回顾性气象归一化和次日浓度分布预报。"""

import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import patsy
import statsmodels.api as sm
import statsmodels.formula.api as smf
from statsmodels.stats.diagnostic import het_breuschpagan
from sklearn.linear_model import Ridge, Lasso
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.metrics import r2_score, mean_squared_error, mean_absolute_error

from protocol import MET_NUM_FEATURES, OLS_FORMULA, read_panel, valid_days, annual_folds, station_acf
from normalisation import summarise
from forecast import forecast_experiment
from sklearn.model_selection import GridSearchCV
from scipy.spatial import cKDTree

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
METRICS_DIR = BASE_DIR / "outputs" / "metrics"
MODELS_DIR = BASE_DIR / "outputs" / "models"
METRICS_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)


def panel_dw(frame, col):
    wide = frame.pivot(index="date",columns="station",values=col).asfreq("D")
    return float((wide.diff().pow(2).sum() / wide.pow(2).sum()).mean())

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


def build_gam_design(train_df: pd.DataFrame, test_df: pd.DataFrame):
    """
    构造广义加性模型（GAM）样条设计矩阵：
    - 对 TEMP、RH、PRES、WSPM 和 TEMP_range 施加自然立方样条，dayofyear 用周期样条
    - 构造“风向 × 风速”二维张量积平滑项（wind_u × wind_v 立方样条张量积）
    - 包含 time_year, heating_season, is_weekend, log_rain, PRES_change_1d 与站点固定效应
    """
    formula = (
        "1 + time_year + heating_season + is_weekend + log_rain + PRES_change_1d + calm_ratio "
        "+ cr(TEMP, df=4, constraints='center') + cr(RH, df=4, constraints='center') + cr(PRES, df=3, constraints='center') + cr(WSPM, df=4, constraints='center') + cr(TEMP_range, df=3, constraints='center') "
        "+ cc(dayofyear, df=5, constraints='center') "
        "+ te(cr(wind_u, df=4), cr(wind_v, df=4), constraints='center') "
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
        gaps = g.date.diff().dt.days.iloc[1:].to_numpy()
        corr = rho ** gaps
        scale = scale0 / np.sqrt(1 - corr**2)
        y_s[1:] = (y[1:] - corr*y[:-1])*scale
        X_s[1:] = (X[1:] - corr[:,None]*X[:-1])*scale[:,None]
        y_star_list.append(y_s)
        X_star_list.append(X_s)
        st_list.extend([st] * len(g))

    y_star = np.concatenate(y_star_list)
    X_star = pd.DataFrame(np.vstack(X_star_list), columns=x_cols)
    X_star["station"] = st_list
    X_star["date"] = df_sub.date.to_numpy()
    X_star["y_star"] = y_star
    return X_star


def run_regression_pipeline():
    df = read_panel(DATA_DIR)
    meta = pd.read_csv(DATA_DIR / "stations_metadata.csv")
    df = df.merge(meta[["station", "station_cn", "zone_cn", "lat", "lon", "ring_dist_km"]], on="station", how="left")
    df = df.sort_values(["station", "date"]).reset_index(drop=True)

    # 清洗第 1 日 PRES_change_1d 缺失
    reg_df = valid_days(df).dropna(subset=MET_NUM_FEATURES+["log_PM25","PM25"]).reset_index(drop=True)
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
    ols_formula = OLS_FORMULA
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
    ols_acf = station_acf(train_df, "ols_resid")
    bp_lm, bp_lm_p, bp_f, bp_f_p = het_breuschpagan(ols_model.resid, ols_model.model.exog)

    ols_diagnostics = {
        "R2_train": round(float(ols_model.rsquared), 4),
        "Adj_R2_train": round(float(ols_model.rsquared_adj), 4),
        "AIC": round(float(ols_model.aic), 2),
        "BIC": round(float(ols_model.bic), 2),
        "Durbin_Watson_mean_station": round(panel_dw(train_df,"ols_resid"),4),
        "Residual_ACF1_mean_station": round(ols_acf[0],4),
        "station_acf": ols_acf,
        "Breusch_Pagan_LM": round(float(bp_lm), 2),
        "Breusch_Pagan_p": float(bp_lm_p),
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

    folds = list(annual_folds(train_df))
    def tuned(model, grid):
        return GridSearchCV(Pipeline([("prep",preprocessor),("reg",model)]),
                            {"reg__alpha":grid},cv=folds,scoring="neg_mean_squared_error",error_score="raise")
    ridge_pipe = tuned(Ridge(), np.logspace(-2,4,15))
    ridge_pipe.fit(train_df, y_train_log)
    ridge_pred_tr = ridge_pipe.predict(train_df)
    ridge_pred_te = ridge_pipe.predict(test_df)
    ridge_orig_te = smearing_backtransform(ridge_pred_te, y_train_log - ridge_pred_tr)
    results_table.append({
        "model": "Ridge 回归 (L2)",
        "tier": "课程基准",
        **eval_regression(y_test_log, ridge_pred_te, y_test_orig, ridge_orig_te),
        "AIC": None,
    })

    lasso_pipe = tuned(Lasso(max_iter=5000), np.logspace(-4,0,15))
    lasso_pipe.fit(train_df, y_train_log)
    lasso_pred_tr = lasso_pipe.predict(train_df)
    lasso_pred_te = lasso_pipe.predict(test_df)
    lasso_orig_te = smearing_backtransform(lasso_pred_te, y_train_log - lasso_pred_tr)
    results_table.append({
        "model": "LASSO 回归 (L1)",
        "tier": "课程基准",
        **eval_regression(y_test_log, lasso_pred_te, y_test_orig, lasso_orig_te),
        "AIC": None,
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

    # AIC 仅比较相同训练样本上的拟合。
    gam_aic_gain = float(ols_model.aic - gam_ols.aic)
    results_table.append({
        "model": "GAM (样条+风场张量积)",
        "tier": "进阶统计模型",
        **eval_regression(y_test_log, gam_pred_te, y_test_orig, gam_orig_te),
        "AIC": round(float(gam_ols.aic), 1),
    })

    # 提取 GAM 偏依赖平滑曲线（采用训练样本均值基线 + 物理协同处理 WSPM 与风场共变，输出真实物理尺度与 95% CI）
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
        mean_c = gam_ols.predict(Xg).to_numpy()
        center = float(mean_c.mean())
        contrast = Xg.to_numpy() - Xg.to_numpy().mean(axis=0)
        half = 1.96 * np.sqrt(np.maximum(0, np.einsum("ij,jk,ik->i", contrast, gam_ols.cov_params(), contrast)))
        gam_smooth_curves[var_name] = {
            "x": [round(float(v), 3) for v in grid_vals],
            "effect_log": [round(float(v - center), 4) for v in mean_c],
            "ci_low_log": [round(float(v - center), 4) for v in mean_c - half],
            "ci_high_log": [round(float(v - center), 4) for v in mean_c + half],
            "pred_pm25": [round(float(v), 2) for v in smearing_backtransform(mean_c, gam_resid_tr)],
        }

    # 二维风场使用训练集中相近的风矢量，其他变量在真实训练记录上边际化。
    u_grid = np.linspace(float(train_df["wind_u"].quantile(0.02)), float(train_df["wind_u"].quantile(0.98)), 25)
    v_grid = np.linspace(float(train_df["wind_v"].quantile(0.02)), float(train_df["wind_v"].quantile(0.98)), 25)
    uu, vv = np.meshgrid(u_grid, v_grid)
    wind_surface_df = pd.DataFrame([base_row] * uu.size)
    wind_surface_df["wind_u"] = uu.ravel()
    wind_surface_df["wind_v"] = vv.ravel()
    vec_spd = np.sqrt(uu.ravel() ** 2 + vv.ravel() ** 2)
    _, neighbors = cKDTree(train_df[["wind_u","wind_v"]].to_numpy()).query(
        np.c_[uu.ravel(),vv.ravel()], k=80)
    speed = train_df.WSPM.to_numpy()[neighbors].mean(axis=1)
    wind_surface_df["WSPM"] = np.maximum(speed,vec_spd)
    wind_surface_df["calm_ratio"] = train_df.calm_ratio.to_numpy()[neighbors].mean(axis=1)
    Xw = patsy.build_design_matrices([X_gam_tr.design_info], wind_surface_df, return_type="dataframe")[0]
    # 加性对数模型可将风场部分与其余项相乘，避免构造 625×训练行数 的矩阵。
    is_wind = np.array([any(k in name for k in ("WSPM","wind_u","wind_v","calm_ratio"))
                        for name in X_gam_tr.columns])
    coef = gam_ols.params.to_numpy()
    nonwind = X_gam_tr.to_numpy()[:,~is_wind] @ coef[~is_wind]
    wind = Xw.to_numpy()[:,is_wind] @ coef[is_wind]
    w_pred_log = wind + np.log(np.exp(nonwind).mean())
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
    # 3a. 无随机效应 Pooled OLS，记录模型间对数似然差，不作常规卡方检验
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
    # 方差分量的原假设位于边界，仅报告描述性似然差。
    lrt_rs_stat = max(0.0, 2.0 * (lmm_rs_ml.llf - lmm_ri_ml.llf))


    # 计算条件方差分解与 ICC
    tau0_sq = float(lmm_ri.cov_re.iloc[0, 0])
    sigma_sq = float(lmm_ri.scale)
    icc_cond = tau0_sq / (tau0_sq + sigma_sq)
    # 空模型（Null LMM）计算无条件空间 ICC
    lmm_null = smf.mixedlm("log_PM25 ~ 1", data=train_std, groups=train_std["station"]).fit(reml=True, method="powell")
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
    rho_hat = station_acf(train_std,"lmm_resid",1)[0]

    # 变换协变量与响应变量（加入截距列 const_pw 以做精确 Prais-Winsten 变换，随机截距同步按 const_pw 缩放）
    train_pw_in = train_std.copy()
    train_pw_in["const_pw"] = 1.0
    pw_x_cols = ["const_pw"] + MET_NUM_FEATURES
    pw_df = prais_winsten_transform(train_pw_in, "log_PM25", pw_x_cols, rho_hat)
    lmm_ar1_formula = "y_star ~ 0 + " + " + ".join(pw_x_cols)
    lmm_ar1 = smf.mixedlm(
        lmm_ar1_formula, data=pw_df, groups=pw_df["station"], re_formula="~0 + const_pw"
    ).fit(reml=True, method="powell")

    if not all(fit.converged for fit in [lmm_ri,lmm_ri_ml,lmm_rs_ml,lmm_null,lmm_ar1]):
        raise RuntimeError("某个混合模型未收敛，请检查输出")
    # 验证 AR(1) 校正后的残差 Durbin-Watson 与 Lag-1 ACF
    pw_df["ar1_resid"] = lmm_ar1.resid.values
    dw_ar1 = panel_dw(pw_df,"ar1_resid")
    ar_acf = station_acf(pw_df,"ar1_resid")
    acf1_ar1 = ar_acf[0]

    # 使用 LMM+AR(1) 参数在原始空间做测试集预测
    ar1_params = lmm_ar1.fe_params
    ar1_re = {st: float(v.iloc[0]) for st, v in lmm_ar1.random_effects.items()}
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
        "AIC": None,
    })

    # 对比系数与标准误（OLS vs LMM vs LMM+AR(1)）：比较不同协变量的模型标准误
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
    rs_re = lmm_rs_ml.random_effects
    for _, r in meta.iterrows():
        st = r["station"]
        u0 = float(lmm_ri.random_effects[st].iloc[0])
        u0_se = float(np.sqrt(re_cov[st].iloc[0, 0]))
        u_slope = float(rs_re[st].iloc[1])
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
        "AIC": None,
    })

    hgb_pipe = Pipeline([
        ("prep", preprocessor),
        ("reg", HistGradientBoostingRegressor(early_stopping=False, max_iter=250, max_depth=6, learning_rate=0.05, min_samples_leaf=20, random_state=42)),
    ])
    hgb_pipe.fit(train_df, y_train_log)
    hgb_pred_tr = hgb_pipe.predict(train_df)
    hgb_pred_te = hgb_pipe.predict(test_df)
    hgb_orig_te = smearing_backtransform(hgb_pred_te, y_train_log - hgb_pred_tr)
    results_table.append({
        "model": "HistGradientBoosting (黑盒对照)",
        "tier": "非参数黑盒对照",
        **eval_regression(y_test_log, hgb_pred_te, y_test_orig, hgb_orig_te),
        "AIC": None,
    })

    # ==========================================================
    # 5. 2 折滚动时间窗交叉验证（Rolling Expanding Time-Series CV）
    # ==========================================================
    rolling_cv_rows = []
    for fold_idx, (left,right) in enumerate(folds, 1):
        tr_f, va_f = train_df.iloc[left], train_df.iloc[right]
        va_year = va_f.obs_year.iloc[0]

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
            ("reg", HistGradientBoostingRegressor(early_stopping=False, max_iter=250, max_depth=6, learning_rate=0.05, min_samples_leaf=20, random_state=42)),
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
    cutoff = float(train_df.PM25.quantile(.995))
    gam_win_ols = sm.OLS(np.log1p(train_df.PM25.clip(upper=cutoff).to_numpy()), X_gam_tr).fit()
    winsor_sensitivity = {
        "training_cutoff": cutoff,
        "time_year_beta_raw": round(float(gam_ols.params["time_year"]), 4),
        "time_year_beta_winsor995": round(float(gam_win_ols.params["time_year"]), 4),
        "diff_pct": round(abs(float(gam_win_ols.params["time_year"]) - float(gam_ols.params["time_year"])) / abs(float(gam_ols.params["time_year"])) * 100, 2),
    }

    # ==========================================================
    # 6. 气象归一化（Meteorological Normalisation, Grange 2018 / Zhang 2017）
    # ==========================================================
    # 回顾性分析独立拟合全期，不参与选模和测试集评分。
    met_only_cols = ["TEMP", "TEMP_range", "PRES", "RH", "WSPM", "wind_u", "wind_v", "calm_ratio", "log_rain", "PRES_change_1d"]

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
    # 独立诊断 RF 的对数还原偏差，只使用前两年建树、第三年估计校准因子。
    from sklearn.base import clone
    early = train_df[train_df.date < "2015-03-01"]
    cal = train_df[train_df.date >= "2015-03-01"]
    check_rf = clone(rf_norm_model).fit(early, early.log_PM25)
    pred_test = check_rf.predict(test_df)
    bias_rows = []
    for method,ref in [("naive",None),("training",early),("calibration",cal)]:
        factor = 1. if ref is None else float(np.exp(ref.log_PM25 - check_rf.predict(ref)).mean())
        pred = np.maximum(0,np.exp(pred_test)*factor-1)
        bias_rows.append({"method":method, "factor":factor, "test_n":len(test_df),
                          "observed_mean":test_df.PM25.mean(), "predicted_mean":pred.mean(),
                          "bias":(pred-test_df.PM25).mean(),"mae":mean_absolute_error(test_df.PM25,pred)})
    pd.DataFrame(bias_rows).to_csv(METRICS_DIR/"rf_retransform_holdout.csv",index=False)

    rf_norm_model.fit(reg_df, reg_df["log_PM25"].values)
    rf_norm_resid = reg_df["log_PM25"].values - rf_norm_model.predict(reg_df)
    rf_norm_smear = float(np.mean(np.exp(rf_norm_resid)))

    rng = np.random.default_rng(2026)
    reg_df["ym"] = reg_df.date.dt.strftime("%Y-%m")
    months_sorted = sorted(reg_df.ym.unique())
    n_all = len(reg_df)
    rf_monthly_rows = []
    sample_met_rf = reg_df.iloc[rng.integers(0,n_all,size=200)][met_only_cols+["dayofyear","heating_season","dayofweek"]].reset_index(drop=True)
    for ym in months_sorted:
        sub_m = reg_df[reg_df["ym"] == ym]
        mid_time = float(sub_m["time_year"].mean())
        synth_list = []
        for st in meta["station"].values:
            tmp = sample_met_rf.copy()
            tmp["time_year"] = mid_time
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

    trends = summarise(reg_df, rf_monthly_df, METRICS_DIR)
    fc_results, fc_engine, intervals = forecast_experiment(df, FORECAST_NUM_FEATURES, METRICS_DIR)
    # 保存指标汇总表与原型系统离线推理包
    reg_results_df = pd.DataFrame(results_table)
    reg_results_df.to_csv(METRICS_DIR / "regression_model_comparison.csv", index=False, encoding="utf-8-sig")

    summary_json = {
        "sample_sizes": {"train":len(train_df),"test":len(test_df)},
        "model_selection": {"ridge_alpha":ridge_pipe.best_params_["reg__alpha"],
                            "lasso_alpha":lasso_pipe.best_params_["reg__alpha"]},
        "forecast_interval":intervals,
        "task_r1_attribution_models": results_table,
        "task_r2_nextday_forecast": fc_results,
        "ols_diagnostics": ols_diagnostics,
        "gam_aic_improvement_over_ols": round(gam_aic_gain, 2),
        "lmm_diagnostics": {
            "station_acf":ar_acf,
            "unconditional_ICC": round(icc_uncond, 4),
            "conditional_ICC": round(icc_cond, 4),
            "tau0_sq_station": round(tau0_sq, 5),
            "sigma_sq_within": round(sigma_sq, 5),
            "LRT_random_intercept_stat": round(float(lrt_ri_stat), 2),

            "LRT_random_slope_stat": round(float(lrt_rs_stat), 2),

            "AR1_rho_hat": round(rho_hat, 4),
            "AR1_post_DW": round(dw_ar1, 4),
            "AR1_post_ACF1": round(acf1_ar1, 4),
            "mean_SE_inflation_ratio": round(float(np.mean([c["se_inflation_ratio"] for c in coef_comparison])), 3),
        },
        "winsor995_sensitivity": winsor_sensitivity,
        "meteorological_normalisation_trends": trends,
        "gam_smooth_curves": gam_smooth_curves,
        "wind_tensor_surface": wind_tensor_surface,
    }
    with open(METRICS_DIR / "03_regression_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary_json, f, ensure_ascii=False, indent=2, allow_nan=False)

    # 仅保存必要的推理参数。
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
            **fc_engine,
        },
        MODELS_DIR / "regression_artifacts.joblib",
        compress=3,
    )

    print("\n=== Regression Model Comparison (Test: 2016-03 to 2017-02) ===")
    print(reg_results_df.to_string(index=False))
    print("\n=== OLS Diagnostics ===")
    print(json.dumps(ols_diagnostics, indent=2, allow_nan=False))
    print("\n=== LMM + AR(1) Diagnostics ===")
    print(json.dumps(summary_json["lmm_diagnostics"], indent=2, allow_nan=False))
    print("\n=== Meteorological Normalisation Trends (Theil-Sen ug/m3/yr) ===")
    print(json.dumps(summary_json["meteorological_normalisation_trends"], indent=2, allow_nan=False))
    print("Next-day model and interval coverage",intervals)


if __name__ == "__main__":
    run_regression_pipeline()
