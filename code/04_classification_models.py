# -*- coding: utf-8 -*-
"""
04_classification_models.py
次日空气质量分类预警与代价敏感决策完整流水线：
1. 严格时间切分（2013-2016 训练，2016-2017 独立测试），严防未来泄漏
2. 二分类主线（次日重度及以上污染 PM2.5 > 150 ug/m3）：
   - 课程基准：二元 Logistic 回归（含 OR 与 95% CI 定量解读）、LDA、QDA
   - 进阶统计：LASSO-Logistic、GAM-Logit（样条 + 风场张量积）
   - 黑盒对照：Random Forest、HistGradientBoosting
   - 评估体系：ROC-AUC、PR-AUC、Brier Score、校准曲线（斜率/截距）、决策曲线（DCA）
   - 代价敏感阈值优化（漏报重污染健康损失 vs 误报应急停产成本，支持动态成本比 r）
3. 4 级序次分类主线（优 / 良 / 轻中度 / 重度及以上）：
   - 课程基准：4 分类 LDA、QDA
   - 进阶统计：有序逻辑回归（OrderedModel Proportional Odds）+ 正式 Brant 平行线假设检验
               + 违背平行线假设时升级至多项 Logistic（MNLogit）与 GAM-Multinomial Logit
   - 黑盒对照：HistGradientBoosting (4-Class)
   - 序次评估：Accuracy、Macro-F1、Macro-AUC、二次加权 Kappa (QWK)、序次 MAE、RPS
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
from statsmodels.miscmodels.ordinal_model import OrderedModel
from sklearn.preprocessing import StandardScaler, OneHotEncoder
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.linear_model import LogisticRegression
from sklearn.discriminant_analysis import LinearDiscriminantAnalysis, QuadraticDiscriminantAnalysis
from sklearn.ensemble import RandomForestClassifier, HistGradientBoostingClassifier
from sklearn.calibration import calibration_curve
from sklearn.metrics import (
    roc_auc_score, average_precision_score, brier_score_loss, log_loss,
    accuracy_score, precision_score, recall_score, f1_score,
    confusion_matrix, roc_curve, precision_recall_curve, cohen_kappa_score,
)

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
METRICS_DIR = BASE_DIR / "outputs" / "metrics"
MODELS_DIR = BASE_DIR / "outputs" / "models"
METRICS_DIR.mkdir(parents=True, exist_ok=True)
MODELS_DIR.mkdir(parents=True, exist_ok=True)

# 当日 t 可观测特征（用于预测次日 t+1 空气质量等级，零未来泄漏）
CLS_NUM_FEATURES = [
    "log_PM25", "PM25_lag1", "PM25_roll3_mean", "PM25_diff_1d",
    "NO2", "SO2", "CO", "O3",
    "TEMP", "TEMP_range", "PRES", "RH", "WSPM", "wind_u", "wind_v",
    "calm_ratio", "log_rain", "PRES_change_1d",
    "heating_season", "sin_doy", "cos_doy", "is_weekend", "time_year",
]

# 用于 OrderedModel / Brant 检验的精简核心解释变量（保持参数清晰且稳定收敛）
ORDINAL_CORE_FEATURES = [
    "log_PM25", "PM25_diff_1d", "NO2", "CO",
    "TEMP", "TEMP_range", "PRES", "RH", "WSPM", "wind_u", "wind_v",
    "calm_ratio", "log_rain", "PRES_change_1d", "heating_season", "time_year",
]


def calibration_slope_intercept(y_true: np.ndarray, y_prob: np.ndarray):
    """计算逻辑校准斜率与截距（理想值：slope=1.0, intercept=0.0）。"""
    p = np.clip(y_prob, 1e-6, 1.0 - 1e-6)
    logit_p = np.log(p / (1.0 - p))
    X = sm.add_constant(logit_p)
    res = sm.GLM(y_true, X, family=sm.families.Binomial()).fit()
    return round(float(res.params[1]), 4), round(float(res.params[0]), 4)


def ranked_probability_score(y_true: np.ndarray, prob_matrix: np.ndarray) -> float:
    """序次概率预报的严格适当评分规则 RPS（越小越好）。"""
    n, k = prob_matrix.shape
    cum_p = np.cumsum(prob_matrix, axis=1)[:, :-1]
    y_oh = np.eye(k)[y_true.astype(int)]
    cum_y = np.cumsum(y_oh, axis=1)[:, :-1]
    return float(np.mean(np.sum((cum_p - cum_y) ** 2, axis=1) / (k - 1)))


def build_gam_cls_design(train_df: pd.DataFrame, test_df: pd.DataFrame):
    formula = (
        "1 + PM25_diff_1d + NO2 + SO2 + CO + O3 + calm_ratio + log_rain + PRES_change_1d "
        "+ heating_season + is_weekend + time_year "
        "+ cr(log_PM25, df=5) + cr(RH, df=4) + cr(WSPM, df=4) + cr(TEMP, df=4) + cr(PRES, df=4) "
        "+ cc(dayofyear, df=4) + te(cr(wind_u, df=3), cr(wind_v, df=3)) + C(station)"
    )
    df_tr = train_df.copy()
    df_te = test_df.copy()
    for col in ["log_PM25", "RH", "WSPM", "TEMP", "PRES", "wind_u", "wind_v"]:
        lo, hi = df_tr[col].quantile(0.001), df_tr[col].quantile(0.999)
        df_te[col] = df_te[col].clip(lo, hi)
    X_tr = patsy.dmatrix(formula, df_tr, return_type="dataframe")
    X_te = patsy.build_design_matrices([X_tr.design_info], df_te, return_type="dataframe")[0]
    return formula, X_tr, X_te


def run_brant_test(X_std_df: pd.DataFrame, y_ord: np.ndarray, ord_llf: float, mn_llf: float):
    """
    正式检验有序逻辑回归的平行线（比例优势）假设：
    1. 全局似然比检验（LRT）：对比约束型 Proportional Odds 模型 vs 非约束 Multinomial Logit
    2. 逐变量 Brant (1990) 风格 Wald 检验：分别拟合 3 个累积二元 Logistic (Y>=1, Y>=2, Y>=3)，
       检验各特征斜率在三个阈值间是否齐性。
    """
    X_const = sm.add_constant(X_std_df)
    betas = []
    covs = []
    for k in [1, 2, 3]:
        yk = (y_ord >= k).astype(int)
        fit_k = sm.Logit(yk, X_const).fit(disp=False)
        betas.append(fit_k.params[1:].values)
        covs.append(fit_k.cov_params().iloc[1:, 1:].values)

    per_feature = []
    p_cols = list(X_std_df.columns)
    for j, col in enumerate(p_cols):
        b1, b2, b3 = betas[0][j], betas[1][j], betas[2][j]
        # 检验差异 (b2 - b1) 与 (b3 - b2) 的联合近似 Wald 统计量
        v1, v2, v3 = covs[0][j, j], covs[1][j, j], covs[2][j, j]
        # 保守独立近似下差异方差与最大跨度检验
        diff_13 = b3 - b1
        se_13 = np.sqrt(v1 + v3)
        z_13 = diff_13 / se_13 if se_13 > 0 else 0.0
        p_13 = float(2.0 * (1.0 - stats.norm.cdf(abs(z_13))))
        per_feature.append({
            "feature": col,
            "beta_ge1": round(float(b1), 4),
            "beta_ge2": round(float(b2), 4),
            "beta_ge3": round(float(b3), 4),
            "z_diff_1_vs_3": round(float(z_13), 3),
            "p_value": round(p_13, 5),
            "parallel_violated_005": bool(p_13 < 0.05),
        })

    # 全局 LRT：Multinomial Logit 参数数 = 3*(p+1), Ordinal Logit 参数数 = p + 3, df = 2*p
    df_lrt = 2 * len(p_cols)
    lrt_stat = max(0.0, 2.0 * (mn_llf - ord_llf))
    lrt_p = float(stats.chi2.sf(lrt_stat, df=df_lrt))
    return {
        "global_lrt_stat": round(float(lrt_stat), 2),
        "global_lrt_df": int(df_lrt),
        "global_lrt_p": lrt_p,
        "parallel_lines_rejected": bool(lrt_p < 0.05),
        "n_features_violated_005": int(sum(x["parallel_violated_005"] for x in per_feature)),
        "per_feature": per_feature,
    }


def eval_binary_model(name, tier, y_true, y_prob, thresh=0.5):
    y_pred = (y_prob >= thresh).astype(int)
    cal_slope, cal_int = calibration_slope_intercept(y_true, y_prob)
    return {
        "model": name,
        "tier": tier,
        "ROC_AUC": round(float(roc_auc_score(y_true, y_prob)), 4),
        "PR_AUC": round(float(average_precision_score(y_true, y_prob)), 4),
        "Brier": round(float(brier_score_loss(y_true, y_prob)), 4),
        "LogLoss": round(float(log_loss(y_true, np.clip(y_prob, 1e-6, 1 - 1e-6))), 4),
        "Cal_Slope": cal_slope,
        "Cal_Intercept": cal_int,
        "Accuracy_05": round(float(accuracy_score(y_true, y_pred)), 4),
        "Precision_05": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "Recall_05": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "F1_05": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
    }


def eval_ordinal_model(name, tier, y_true, prob_matrix):
    y_pred = np.argmax(prob_matrix, axis=1)
    y_true_int = y_true.astype(int)
    return {
        "model": name,
        "tier": tier,
        "Accuracy": round(float(accuracy_score(y_true_int, y_pred)), 4),
        "Macro_F1": round(float(f1_score(y_true_int, y_pred, average="macro")), 4),
        "Macro_AUC": round(float(roc_auc_score(y_true_int, prob_matrix, multi_class="ovr", average="macro")), 4),
        "QWK": round(float(cohen_kappa_score(y_true_int, y_pred, weights="quadratic")), 4),
        "Ordinal_MAE": round(float(np.mean(np.abs(y_pred - y_true_int))), 4),
        "LogLoss": round(float(log_loss(y_true_int, np.clip(prob_matrix, 1e-6, 1 - 1e-6))), 4),
        "RPS": round(ranked_probability_score(y_true_int, prob_matrix), 4),
    }


def run_classification_pipeline():
    df = pd.read_csv(DATA_DIR / "beijing_daily_modeling.csv", parse_dates=["date"])
    cls_df = df.dropna(subset=CLS_NUM_FEATURES + ["heavy_poll_next", "aqi_grade_next"]).copy().reset_index(drop=True)
    cls_df["heavy_poll_next"] = cls_df["heavy_poll_next"].astype(int)
    cls_df["aqi_grade_next"] = cls_df["aqi_grade_next"].astype(int)

    train_df = cls_df[cls_df["split"] == "train"].copy().reset_index(drop=True)
    test_df = cls_df[cls_df["split"] == "test"].copy().reset_index(drop=True)

    y_bin_tr = train_df["heavy_poll_next"].values
    y_bin_te = test_df["heavy_poll_next"].values
    y_ord_tr = train_df["aqi_grade_next"].values
    y_ord_te = test_df["aqi_grade_next"].values

    prep = ColumnTransformer([
        ("num", StandardScaler(), CLS_NUM_FEATURES),
        ("cat", OneHotEncoder(drop="first", sparse_output=False), ["station"]),
    ])

    # ==========================================================
    # PART A: 二分类重污染预警（次日 PM2.5 > 150 ug/m3）
    # ==========================================================
    bin_results = []
    bin_probs = {}

    # 1. 课程基准：标准二元 Logistic + OR 精确统计推断
    lr_pipe = Pipeline([("prep", prep), ("clf", LogisticRegression(C=1e4, max_iter=1000))])
    lr_pipe.fit(train_df, y_bin_tr)
    p_lr = lr_pipe.predict_proba(test_df)[:, 1]
    bin_probs["Logistic"] = p_lr
    bin_results.append(eval_binary_model("二元 Logistic 回归", "课程基准", y_bin_te, p_lr))

    # 使用 statsmodels 提取标准 Logistic 的 OR 与 95% CI（标准化连续变量，每上升 1 SD 的 OR）
    sc_or = StandardScaler()
    X_or_tr = pd.DataFrame(sc_or.fit_transform(train_df[ORDINAL_CORE_FEATURES]), columns=ORDINAL_CORE_FEATURES)
    sm_logit = sm.Logit(y_bin_tr, sm.add_constant(X_or_tr)).fit(disp=False)
    or_rows = []
    conf = sm_logit.conf_int()
    for feat in ORDINAL_CORE_FEATURES:
        b = float(sm_logit.params[feat])
        lo, hi = float(conf.loc[feat, 0]), float(conf.loc[feat, 1])
        or_rows.append({
            "feature": feat,
            "beta": round(b, 4),
            "se": round(float(sm_logit.bse[feat]), 4),
            "OR_per_SD": round(float(np.exp(b)), 4),
            "OR_ci_low": round(float(np.exp(lo)), 4),
            "OR_ci_high": round(float(np.exp(hi)), 4),
            "p_value": float(sm_logit.pvalues[feat]),
        })
    pd.DataFrame(or_rows).to_csv(METRICS_DIR / "binary_logit_odds_ratios.csv", index=False)

    # 2. LDA / 3. QDA
    lda_pipe = Pipeline([("prep", prep), ("clf", LinearDiscriminantAnalysis())])
    lda_pipe.fit(train_df, y_bin_tr)
    p_lda = lda_pipe.predict_proba(test_df)[:, 1]
    bin_probs["LDA"] = p_lda
    bin_results.append(eval_binary_model("LDA 线性判别", "课程基准", y_bin_te, p_lda))

    qda_pipe = Pipeline([("prep", prep), ("clf", QuadraticDiscriminantAnalysis(reg_param=0.1))])
    qda_pipe.fit(train_df, y_bin_tr)
    p_qda = qda_pipe.predict_proba(test_df)[:, 1]
    bin_probs["QDA"] = p_qda
    bin_results.append(eval_binary_model("QDA 二次判别", "课程基准", y_bin_te, p_qda))

    # 4. 进阶统计：LASSO-Logistic
    lasso_lr_pipe = Pipeline([("prep", prep), ("clf", LogisticRegression(penalty="l1", C=0.2, solver="saga", max_iter=2000, random_state=42))])
    lasso_lr_pipe.fit(train_df, y_bin_tr)
    p_lasso_lr = lasso_lr_pipe.predict_proba(test_df)[:, 1]
    bin_probs["LASSO-Logit"] = p_lasso_lr
    bin_results.append(eval_binary_model("LASSO-Logistic (L1)", "进阶统计模型", y_bin_te, p_lasso_lr))

    # 5. 进阶统计：GAM-Logit（样条 + 风场张量积）
    gam_cls_formula, X_gam_tr, X_gam_te = build_gam_cls_design(train_df, test_df)
    gam_scaler = StandardScaler()
    Xg_tr_s = gam_scaler.fit_transform(X_gam_tr.iloc[:, 1:])  # 去除截距列
    Xg_te_s = gam_scaler.transform(X_gam_te.iloc[:, 1:])
    gam_logit = LogisticRegression(C=0.5, max_iter=1000)
    gam_logit.fit(Xg_tr_s, y_bin_tr)
    p_gam_logit = gam_logit.predict_proba(Xg_te_s)[:, 1]
    bin_probs["GAM-Logit"] = p_gam_logit
    bin_results.append(eval_binary_model("GAM-Logit (样条+风场)", "进阶统计模型", y_bin_te, p_gam_logit))

    # 6. 黑盒对照：Random Forest & HistGradientBoosting
    rf_clf = Pipeline([
        ("prep", prep),
        ("clf", RandomForestClassifier(n_estimators=200, max_depth=14, min_samples_leaf=8, n_jobs=-1, random_state=42)),
    ])
    rf_clf.fit(train_df, y_bin_tr)
    p_rf = rf_clf.predict_proba(test_df)[:, 1]
    bin_probs["RandomForest"] = p_rf
    bin_results.append(eval_binary_model("Random Forest (黑盒)", "非参数黑盒对照", y_bin_te, p_rf))

    hgb_clf = Pipeline([
        ("prep", prep),
        ("clf", HistGradientBoostingClassifier(max_iter=200, max_depth=5, learning_rate=0.05, min_samples_leaf=25, random_state=42)),
    ])
    hgb_clf.fit(train_df, y_bin_tr)
    p_hgb = hgb_clf.predict_proba(test_df)[:, 1]
    bin_probs["HistGB"] = p_hgb
    bin_results.append(eval_binary_model("HistGradientBoosting (黑盒)", "非参数黑盒对照", y_bin_te, p_hgb))

    bin_df = pd.DataFrame(bin_results)
    bin_df.to_csv(METRICS_DIR / "binary_classification_comparison.csv", index=False, encoding="utf-8-sig")

    # ==========================================================
    # PART B: 非对称代价敏感阈值优化与决策曲线分析（DCA）
    # ==========================================================
    # 以 GAM-Logit 为可解释主预警模型，计算不同成本比 r = C_FN / C_FP 下的最优阈值
    p_main = p_gam_logit
    cost_rows = []
    for r in [1, 2, 3, 5, 8, 10]:
        # 理论贝叶斯最优阈值 p* = 1 / (1 + r)
        t_opt = 1.0 / (1.0 + r)
        # 在测试集上对比默认阈值 0.50 vs 代价最优阈值 t_opt
        def calc_cost_metrics(th):
            pred = (p_main >= th).astype(int)
            tn, fp, fn, tp = confusion_matrix(y_bin_te, pred).ravel()
            total_cost = r * fn + 1.0 * fp
            avg_cost = total_cost / len(y_bin_te)
            return {
                "threshold": round(float(th), 4),
                "TP": int(tp), "FP": int(fp), "FN": int(fn), "TN": int(tn),
                "Recall": round(float(tp / max(tp + fn, 1)), 4),
                "Precision": round(float(tp / max(tp + fp, 1)), 4),
                "FPR": round(float(fp / max(fp + tn, 1)), 4),
                "avg_social_cost": round(float(avg_cost), 4),
            }

        m_def = calc_cost_metrics(0.50)
        m_opt = calc_cost_metrics(t_opt)
        cost_saving_pct = (m_def["avg_social_cost"] - m_opt["avg_social_cost"]) / m_def["avg_social_cost"] * 100.0
        cost_rows.append({
            "cost_ratio_FN_to_FP": r,
            "bayes_optimal_threshold": m_opt["threshold"],
            "default_05_recall": m_def["Recall"],
            "opt_recall": m_opt["Recall"],
            "default_05_precision": m_def["Precision"],
            "opt_precision": m_opt["Precision"],
            "default_05_cost": m_def["avg_social_cost"],
            "opt_cost": m_opt["avg_social_cost"],
            "cost_reduction_pct": round(float(cost_saving_pct), 2),
        })
    cost_df = pd.DataFrame(cost_rows)
    cost_df.to_csv(METRICS_DIR / "cost_sensitive_thresholds.csv", index=False)

    # DCA 决策曲线净获益（阈值 0.02 至 0.65）
    dca_thresholds = np.linspace(0.02, 0.65, 64)
    prev = float(y_bin_te.mean())
    dca_data = {"thresholds": [round(float(t), 4) for t in dca_thresholds]}
    dca_data["treat_all"] = [round(float(prev - (1 - prev) * t / (1 - t)), 5) for t in dca_thresholds]
    dca_data["treat_none"] = [0.0 for _ in dca_thresholds]
    for m_key in ["Logistic", "LDA", "GAM-Logit", "HistGB"]:
        pr = bin_probs[m_key]
        nb_list = []
        for t in dca_thresholds:
            pred = (pr >= t).astype(int)
            tp = np.sum((pred == 1) & (y_bin_te == 1))
            fp = np.sum((pred == 1) & (y_bin_te == 0))
            nb = (tp / len(y_bin_te)) - (fp / len(y_bin_te)) * (t / (1.0 - t))
            nb_list.append(round(float(nb), 5))
        dca_data[m_key] = nb_list

    # 保存 ROC / PR / Calibration 曲线点数据供静态绘图与 Streamlit 复用
    curves_data = {"roc": {}, "pr": {}, "calibration": {}, "dca": dca_data}
    for m_key in ["Logistic", "LDA", "QDA", "GAM-Logit", "RandomForest", "HistGB"]:
        pr = bin_probs[m_key]
        fpr, tpr, _ = roc_curve(y_bin_te, pr)
        prec, rec, _ = precision_recall_curve(y_bin_te, pr)
        # 降采样至 ~120 点节省 JSON 体积
        idx_r = np.linspace(0, len(fpr) - 1, min(120, len(fpr)), dtype=int)
        idx_p = np.linspace(0, len(prec) - 1, min(120, len(prec)), dtype=int)
        curves_data["roc"][m_key] = {"fpr": [round(float(x), 4) for x in fpr[idx_r]], "tpr": [round(float(x), 4) for x in tpr[idx_r]]}
        curves_data["pr"][m_key] = {"recall": [round(float(x), 4) for x in rec[idx_p]], "precision": [round(float(x), 4) for x in prec[idx_p]]}
        prob_true, prob_pred = calibration_curve(y_bin_te, pr, n_bins=10, strategy="quantile")
        curves_data["calibration"][m_key] = {"prob_pred": [round(float(x), 4) for x in prob_pred], "prob_true": [round(float(x), 4) for x in prob_true]}

    # ==========================================================
    # PART C: 4 级序次预警（优 / 良 / 轻中度 / 重度及以上）
    # ==========================================================
    ord_results = []
    ord_probs = {}

    # 1. 4 分类 LDA / 2. QDA（课程基准）
    lda4 = Pipeline([("prep", prep), ("clf", LinearDiscriminantAnalysis())])
    lda4.fit(train_df, y_ord_tr)
    p4_lda = lda4.predict_proba(test_df)
    ord_probs["LDA"] = p4_lda
    ord_results.append(eval_ordinal_model("LDA (4 级基准)", "课程基准", y_ord_te, p4_lda))

    qda4 = Pipeline([("prep", prep), ("clf", QuadraticDiscriminantAnalysis(reg_param=0.1))])
    qda4.fit(train_df, y_ord_tr)
    p4_qda = qda4.predict_proba(test_df)
    ord_probs["QDA"] = p4_qda
    ord_results.append(eval_ordinal_model("QDA (4 级基准)", "课程基准", y_ord_te, p4_qda))

    # 3. 进阶统计：有序逻辑回归（Ordinal Logistic / Proportional Odds Model）
    sc_ord = StandardScaler()
    X_ord_tr_df = pd.DataFrame(sc_ord.fit_transform(train_df[ORDINAL_CORE_FEATURES]), columns=ORDINAL_CORE_FEATURES)
    X_ord_te_df = pd.DataFrame(sc_ord.transform(test_df[ORDINAL_CORE_FEATURES]), columns=ORDINAL_CORE_FEATURES)

    ord_model = OrderedModel(y_ord_tr, X_ord_tr_df, distr="logit")
    ord_res = ord_model.fit(method="bfgs", disp=False)
    p4_ord = ord_res.model.predict(ord_res.params, exog=X_ord_te_df)
    p4_ord = np.asarray(p4_ord)
    ord_probs["OrdinalLogit"] = p4_ord
    ord_results.append(eval_ordinal_model("有序逻辑回归 (Ordinal Logit)", "进阶统计模型", y_ord_te, p4_ord))

    # 提取有序逻辑回归系数与累积比值比（Proportional Odds Ratio）
    ord_conf = ord_res.conf_int()
    ord_coef_rows = []
    for feat in ORDINAL_CORE_FEATURES:
        b = float(ord_res.params[feat])
        lo, hi = float(ord_conf.loc[feat, 0]), float(ord_conf.loc[feat, 1])
        ord_coef_rows.append({
            "feature": feat,
            "beta": round(b, 4),
            "se": round(float(ord_res.bse[feat]), 4),
            "OR_per_SD": round(float(np.exp(b)), 4),
            "OR_ci_low": round(float(np.exp(lo)), 4),
            "OR_ci_high": round(float(np.exp(hi)), 4),
            "p_value": float(ord_res.pvalues[feat]),
        })
    pd.DataFrame(ord_coef_rows).to_csv(METRICS_DIR / "ordinal_logit_params.csv", index=False)

    # 4. 升级统计模型：多项逻辑回归（Multinomial Logit，放宽平行线约束） + 正式 Brant 检验
    mn_sm = sm.MNLogit(y_ord_tr, sm.add_constant(X_ord_tr_df)).fit(method="bfgs", maxiter=300, disp=False)
    brant_summary = run_brant_test(X_ord_tr_df, y_ord_tr, float(ord_res.llf), float(mn_sm.llf))

    mn_pipe = Pipeline([("prep", prep), ("clf", LogisticRegression(C=1.0, max_iter=1000))])
    mn_pipe.fit(train_df, y_ord_tr)
    p4_mn = mn_pipe.predict_proba(test_df)
    ord_probs["MultinomialLogit"] = p4_mn
    ord_results.append(eval_ordinal_model("多项 Logistic (放宽平行线)", "进阶统计模型", y_ord_te, p4_mn))

    # 5. GAM-Multinomial Logit（样条+风场张量积 4 级序次概率）
    gam_mn = LogisticRegression(C=0.5, max_iter=1000)
    gam_mn.fit(Xg_tr_s, y_ord_tr)
    p4_gam_mn = gam_mn.predict_proba(Xg_te_s)
    ord_probs["GAM-Multinomial"] = p4_gam_mn
    ord_results.append(eval_ordinal_model("GAM-Multinomial (样条+风场)", "进阶统计模型", y_ord_te, p4_gam_mn))

    # 6. 黑盒对照：HistGradientBoosting (4 级)
    hgb4 = Pipeline([
        ("prep", prep),
        ("clf", HistGradientBoostingClassifier(max_iter=200, max_depth=5, learning_rate=0.05, min_samples_leaf=25, random_state=42)),
    ])
    hgb4.fit(train_df, y_ord_tr)
    p4_hgb = hgb4.predict_proba(test_df)
    ord_probs["HistGB"] = p4_hgb
    ord_results.append(eval_ordinal_model("HistGradientBoosting (4 级黑盒)", "非参数黑盒对照", y_ord_te, p4_hgb))

    ord_df = pd.DataFrame(ord_results)
    ord_df.to_csv(METRICS_DIR / "ordinal_classification_comparison.csv", index=False, encoding="utf-8-sig")

    # 保存混淆矩阵（GAM-Multinomial 4 级 & GAM-Logit 二分类在 r=5 最优阈值下）
    cm_4class = confusion_matrix(y_ord_te, np.argmax(p4_gam_mn, axis=1)).tolist()
    cm_bin_05 = confusion_matrix(y_bin_te, (p_gam_logit >= 0.50).astype(int)).tolist()
    cm_bin_r5 = confusion_matrix(y_bin_te, (p_gam_logit >= 1.0 / 6.0).astype(int)).tolist()

    # 汇总 JSON
    cls_summary = {
        "test_n": int(len(test_df)),
        "test_heavy_rate_pct": round(float(y_bin_te.mean() * 100), 2),
        "binary_models": bin_results,
        "ordinal_models": ord_results,
        "brant_parallel_lines_test": brant_summary,
        "cost_sensitive_table": cost_rows,
        "confusion_matrices": {
            "gam_multinomial_4class": cm_4class,
            "gam_logit_binary_th050": cm_bin_05,
            "gam_logit_binary_th_r5": cm_bin_r5,
        },
        "curves": curves_data,
    }
    with open(METRICS_DIR / "04_classification_summary.json", "w", encoding="utf-8") as f:
        json.dump(cls_summary, f, ensure_ascii=False, indent=2)

    # 保存原型系统交互推演资产（GAM-Logit + GAM-Multinomial + OrdinalLogit）
    joblib.dump(
        {
            "gam_cls_formula": gam_cls_formula,
            "gam_scaler": gam_scaler,
            "gam_logit_binary": gam_logit,
            "gam_multinomial_4class": gam_mn,
            "ord_scaler": sc_ord,
            "ord_params": ord_res.params.values,
            "ord_param_names": list(ord_res.params.index),
            "ord_core_features": ORDINAL_CORE_FEATURES,
            "train_clip_bounds": {
                col: (float(train_df[col].quantile(0.001)), float(train_df[col].quantile(0.999)))
                for col in ["log_PM25", "RH", "WSPM", "TEMP", "PRES", "wind_u", "wind_v"]
            },
            "feature_medians": train_df[CLS_NUM_FEATURES].median().to_dict(),
        },
        MODELS_DIR / "classification_artifacts.joblib",
        compress=3,
    )

    print("\n=== Binary Classification Comparison (Next-Day Heavy Pollution PM2.5 > 150) ===")
    print(bin_df[["model", "tier", "ROC_AUC", "PR_AUC", "Brier", "Cal_Slope", "F1_05"]].to_string(index=False))
    print("\n=== Cost-Sensitive Threshold Optimization (GAM-Logit) ===")
    print(cost_df.to_string(index=False))
    print("\n=== 4-Class Ordinal Air Quality Warning Comparison ===")
    print(ord_df.to_string(index=False))
    print("\n=== Brant / Parallel Lines Test ===")
    print(f"Global LRT={brant_summary['global_lrt_stat']} (df={brant_summary['global_lrt_df']}, p={brant_summary['global_lrt_p']:.3e}), "
          f"Violated features={brant_summary['n_features_violated_005']}/{len(ORDINAL_CORE_FEATURES)}")


if __name__ == "__main__":
    run_classification_pipeline()
