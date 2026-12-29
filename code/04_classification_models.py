# -*- coding: utf-8 -*-
"""次日 PM2.5 二分类、四档分类、平行线联合 Wald 检验及站点日代价分析。"""

import json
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

from protocol import next_day, read_panel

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

# 用于 OrderedModel / 平行线检验的精简核心解释变量（保持参数清晰且稳定收敛）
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


def hac_covariance(influence, dates, lag=7):
    # 各模型影响函数逐行拼接后按日期汇总，保留阈值间及同日站点间相关。
    # 无观测的日历日应保留为零贡献，不能把相隔两天的观测当作相邻日。
    daily = pd.DataFrame(influence, index=pd.DatetimeIndex(dates)).groupby(level=0).sum()
    scores = daily.asfreq("D", fill_value=0).to_numpy()
    cov = scores.T @ scores
    for k in range(1, lag + 1):
        cross = scores[k:].T @ scores[:-k]
        cov += (1 - k/(lag+1)) * (cross + cross.T)
    return cov


def robust_se(fit, dates):
    inf = fit.model.score_obs(np.asarray(fit.params)) @ np.asarray(fit.cov_params())
    return np.sqrt(np.diag(hac_covariance(inf, dates)))


def parallel_wald(x, y, dates, lag=7):
    """三个累积 Logit 的相邻斜率差联合检验，不依赖多项模型的似然。"""
    features = list(x.columns)
    p = len(features)
    design = sm.add_constant(x.to_numpy())
    betas, influences = [], []
    for k in (1, 2, 3):
        fit = sm.Logit((y >= k).astype(int), design).fit(disp=False)
        if not fit.mle_retvals["converged"]:
            raise RuntimeError("累积 Logit 未收敛")
        betas.append(fit.params[1:])
        influences.append((fit.model.score_obs(fit.params) @ fit.cov_params())[:,1:])
    diff = np.diff(betas,axis=0).ravel()
    changes = np.hstack([influences[j+1] - influences[j] for j in range(2)])
    cov = hac_covariance(changes, dates, lag)
    def test(idx):
        vector = diff[idx]
        block = cov[np.ix_(idx,idx)]
        if np.linalg.matrix_rank(block) != len(idx):
            raise ValueError("检验协方差秩不足")
        stat = float(vector @ np.linalg.solve(block, vector))
        return stat, float(stats.chi2.sf(stat,len(idx)))
    w, pv = test(np.arange(2*p))
    rows = []
    for j, col in enumerate(features):
        stat, pval = test([j,j+p])
        rows.append({"feature":col, **{f"beta_ge{k+1}":round(float(b[j]),4) for k,b in enumerate(betas)},
                     "wald":stat, "p_value":pval, "p_bonferroni":min(1.,p*pval),
                     "parallel_violated_005":p*pval < .05})
    return {"wald":w,"df":2*p,"p_value":pv,"lag_days":lag,"features":p,
            "n_raw":sum(row["p_value"]<.05 for row in rows),
            "n_adjusted":sum(row["parallel_violated_005"] for row in rows), "per_feature":rows}


def paired_auc(test, y, gam, baseline):
    # 按日历周成对抽样，不拆开同日站点。留出年最后一块可以不足七日。
    groups = test.groupby((test.target_date-test.target_date.min()).dt.days//7).indices
    chunks = list(groups.values())
    rng = np.random.default_rng(2026)
    draws = []
    for _ in range(1000):
        idx = np.concatenate([chunks[i] for i in rng.integers(len(chunks), size=len(chunks))])
        if np.unique(y[idx]).size == 2:
            draws.append(roc_auc_score(y[idx],gam[idx])-roc_auc_score(y[idx],baseline[idx]))
    return {"difference":float(roc_auc_score(y,gam)-roc_auc_score(y,baseline)),
            "interval":np.quantile(draws,[.025,.975]).tolist(),"replicates":len(draws)}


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
        "LogLoss": round(float(log_loss(y_true_int, prob_matrix)), 4),
        "RPS": round(ranked_probability_score(y_true_int, prob_matrix), 4),
    }


def run_classification_pipeline():
    train_df, test_df = next_day(read_panel(DATA_DIR), CLS_NUM_FEATURES)
    for sample in (train_df, test_df):
        sample["heavy_poll_next"] = sample["heavy_poll_next"].astype(int)
        sample["grade_next"] = sample["grade_next"].astype(int)

    y_bin_tr = train_df["heavy_poll_next"].values
    y_bin_te = test_df["heavy_poll_next"].values
    y_ord_tr = train_df["grade_next"].values
    y_ord_te = test_df["grade_next"].values

    prep = ColumnTransformer([
        ("num", StandardScaler(), CLS_NUM_FEATURES),
        ("cat", OneHotEncoder(drop="first", sparse_output=False), ["station"]),
    ])

    # ==========================================================
    # PART A: 二分类重污染预警（次日 PM2.5 > 150 ug/m3）
    # ==========================================================
    bin_results = []
    bin_probs = {}

    # 1. 课程基准：标准二元 Logistic 与单独的 16 项稳健 OR 分析
    lr_pipe = Pipeline([("prep", prep), ("clf", LogisticRegression(C=1e4, max_iter=1000))])
    lr_pipe.fit(train_df, y_bin_tr)
    p_lr = lr_pipe.predict_proba(test_df)[:, 1]
    bin_probs["Logistic"] = p_lr
    bin_results.append(eval_binary_model("二元 Logistic 回归", "课程基准", y_bin_te, p_lr))

    # 使用 statsmodels 提取标准 16 项核心 Logistic 的 OR 与 95% CI（标准化连续变量，每上升 1 SD 的 OR）
    sc_or = StandardScaler()
    X_or_tr = pd.DataFrame(sc_or.fit_transform(train_df[ORDINAL_CORE_FEATURES]), columns=ORDINAL_CORE_FEATURES)
    sm_logit = sm.Logit(y_bin_tr, sm.add_constant(X_or_tr)).fit(disp=False)
    or_rows = []
    se_bin = pd.Series(robust_se(sm_logit, train_df.target_date),index=sm_logit.params.index)
    for feat in ORDINAL_CORE_FEATURES:
        b = float(sm_logit.params[feat])
        se = float(se_bin[feat])
        lo, hi = b-1.96*se, b+1.96*se
        or_rows.append({
            "feature": feat,
            "beta": round(b, 4),
            "se": round(se, 4),
            "OR_per_SD": round(float(np.exp(b)), 4),
            "OR_ci_low": round(float(np.exp(lo)), 4),
            "OR_ci_high": round(float(np.exp(hi)), 4),
            "p_value": float(2*stats.norm.sf(abs(b/se))),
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
    lasso_lr_pipe = Pipeline([("prep", prep), ("clf", LogisticRegression(l1_ratio=1.0, C=0.2, solver="saga", max_iter=2000, random_state=42))])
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
        ("clf", HistGradientBoostingClassifier(early_stopping=False,max_iter=200, max_depth=5, learning_rate=0.05, min_samples_leaf=25, random_state=42)),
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
    for r in range(1,11):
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
                "avg_weighted_cost": float(avg_cost),
            }

        m_def = calc_cost_metrics(0.50)
        m_opt = calc_cost_metrics(t_opt)
        cost_saving_pct = (m_def["avg_weighted_cost"] - m_opt["avg_weighted_cost"]) / m_def["avg_weighted_cost"] * 100.0
        daily_alerts = test_df.assign(alert=np.asarray(p_main) >= t_opt).groupby("target_date").alert.sum()
        cost_rows.append({
            "target_days": int(len(daily_alerts)),
            "alert_days": int(daily_alerts.gt(0).sum()),
            "six_station_days": int(daily_alerts.ge(6).sum()),
            "cost_ratio_FN_to_FP": r,
            "bayes_optimal_threshold": t_opt,
            **{k:m_opt[k] for k in ("TP","FP","FN","TN")},
            "default_05_recall": m_def["Recall"],
            "opt_recall": m_opt["Recall"],
            "default_05_precision": m_def["Precision"],
            "opt_precision": m_opt["Precision"],
            "default_05_cost": m_def["avg_weighted_cost"],
            "opt_cost": m_opt["avg_weighted_cost"],
            "cost_reduction_pct": round(float(cost_saving_pct), 2),
        })
    cost_df = pd.DataFrame(cost_rows)
    cost_df.to_csv(METRICS_DIR / "cost_sensitive_thresholds.csv", index=False)
    scored = test_df[["station", "date", "target_date", "heavy_poll_next"]].copy()
    scored["probability"] = p_main
    scored["logistic"] = p_lr
    scored.to_csv(METRICS_DIR / "warning_holdout.csv",index=False)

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
    if not ord_res.mle_retvals["converged"]:
        raise RuntimeError("有序 Logit 未收敛")
    se_ord = pd.Series(robust_se(ord_res, train_df.target_date),index=ord_res.params.index)
    ord_coef_rows = []
    for feat in ORDINAL_CORE_FEATURES:
        b = float(ord_res.params[feat])
        se = float(se_ord[feat])
        lo, hi = b - 1.96*se, b + 1.96*se
        ord_coef_rows.append({
            "feature": feat,
            "beta": round(b, 4),
            "se": round(se, 4),
            "OR_per_SD": round(float(np.exp(b)), 4),
            "OR_ci_low": round(float(np.exp(lo)), 4),
            "OR_ci_high": round(float(np.exp(hi)), 4),
            "p_value": float(2*stats.norm.sf(abs(b/se))),
        })
    pd.DataFrame(ord_coef_rows).to_csv(METRICS_DIR / "ordinal_logit_params.csv", index=False)

    # 同一组 16 项变量、同一标准化和训练样本，比较无惩罚多项与有序 Logit。
    # 相同样本和标准化尺度，逐组去掉相关变量，检查有序模型系数漂移。
    checks = []
    for label,drop in [("full",[]),("no_calm",["calm_ratio"]),("no_speed",["WSPM"]),
                       ("no_vector",["wind_u","wind_v"]),("no_NO2",["NO2"]),
                       ("no_current_PM",["log_PM25","PM25_diff_1d"])]:
        x = X_ord_tr_df.drop(columns=drop)
        fit = ord_res if not drop else OrderedModel(y_ord_tr,x,distr="logit").fit(
            method="bfgs",maxiter=250,disp=False)
        if not fit.mle_retvals["converged"]:
            raise RuntimeError(f"有序回归敏感性模型未收敛 {label}")
        for term in ("WSPM","calm_ratio","CO"):
            if term in x:
                checks.append({"specification":label,"feature":term,"n":len(x),
                               "beta":fit.params[term],"OR":np.exp(fit.params[term])})
    pd.DataFrame(checks).to_csv(METRICS_DIR/"ordinal_sensitivity.csv",index=False)
    parallel = parallel_wald(X_ord_tr_df,y_ord_tr,train_df.target_date)
    mn_model = sm.MNLogit(y_ord_tr,sm.add_constant(X_ord_tr_df)).fit(method="newton",maxiter=200,disp=False)
    if not mn_model.mle_retvals["converged"]:
        raise RuntimeError("多项 Logit 未收敛")
    p4_mn = np.asarray(mn_model.predict(sm.add_constant(X_ord_te_df)))
    ord_probs["MultinomialLogit"] = p4_mn
    ord_results.append(eval_ordinal_model("多项 Logistic (16 项)", "进阶统计模型", y_ord_te, p4_mn))

    # 5. GAM-Multinomial Logit（样条+风场张量积 4 级序次概率）
    gam_mn = LogisticRegression(C=0.5, max_iter=1000)
    gam_mn.fit(Xg_tr_s, y_ord_tr)
    p4_gam_mn = gam_mn.predict_proba(Xg_te_s)
    ord_probs["GAM-Multinomial"] = p4_gam_mn
    ord_results.append(eval_ordinal_model("GAM-Multinomial (样条+风场)", "进阶统计模型", y_ord_te, p4_gam_mn))

    # 6. 黑盒对照：HistGradientBoosting (4 级)
    hgb4 = Pipeline([
        ("prep", prep),
        ("clf", HistGradientBoostingClassifier(early_stopping=False,max_iter=200, max_depth=5, learning_rate=0.05, min_samples_leaf=25, random_state=42)),
    ])
    hgb4.fit(train_df, y_ord_tr)
    p4_hgb = hgb4.predict_proba(test_df)
    ord_probs["HistGB"] = p4_hgb
    ord_results.append(eval_ordinal_model("HistGradientBoosting (4 级黑盒)", "非参数黑盒对照", y_ord_te, p4_hgb))

    # 7. 同特征集受控对照：将 LDA、QDA 限定在与有序和多项 Logit 相同的 16 项输入，隔离特征维度差异
    for label, clf in [
        ("LDA 同特征 (16 项)", LinearDiscriminantAnalysis()),
        ("QDA 同特征 (16 项)", QuadraticDiscriminantAnalysis(reg_param=0.1)),
    ]:
        proba = clf.fit(X_ord_tr_df, y_ord_tr).predict_proba(X_ord_te_df)
        ord_results.append(eval_ordinal_model(label, "16 项同特征对照", y_ord_te, proba))

    ord_df = pd.DataFrame(ord_results)
    ord_df.to_csv(METRICS_DIR / "ordinal_classification_comparison.csv", index=False, encoding="utf-8-sig")

    # 保存混淆矩阵（GAM-Multinomial 4 级 & GAM-Logit 二分类在 r=5 最优阈值下）
    cm_4class = confusion_matrix(y_ord_te, np.argmax(p4_gam_mn, axis=1)).tolist()
    cm_bin_05 = confusion_matrix(y_bin_te, (p_gam_logit >= 0.50).astype(int)).tolist()
    cm_bin_r5 = confusion_matrix(y_bin_te, (p_gam_logit >= 1.0 / 6.0).astype(int)).tolist()

    # 汇总 JSON
    cls_summary = {
        "train_n":len(train_df),
        "train_last_target":str(train_df.target_date.max().date()),
        "test_first_target":str(test_df.target_date.min().date()),
        "auc_comparison":paired_auc(test_df,y_bin_te,p_main,p_lr),
        "test_n": int(len(test_df)),
        "test_heavy_rate_pct": round(float(y_bin_te.mean() * 100), 2),
        "binary_models": bin_results,
        "ordinal_models": ord_results,
        "parallel_wald":parallel,
        "cost_sensitive_table": cost_rows,
        "confusion_matrices": {
            "multinomial_4class":confusion_matrix(y_ord_te,np.argmax(p4_mn,axis=1)).tolist(),
            "gam_multinomial_4class": cm_4class,
            "gam_logit_binary_th050": cm_bin_05,
            "gam_logit_binary_th_r5": cm_bin_r5,
        },
        "curves": curves_data,
    }
    with open(METRICS_DIR / "04_classification_summary.json", "w", encoding="utf-8") as f:
        json.dump(cls_summary, f, ensure_ascii=False, indent=2, allow_nan=False)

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
    print("Parallel slopes, joint Wald",parallel["wald"],parallel["df"],parallel["p_value"])


if __name__ == "__main__":
    run_classification_pipeline()
