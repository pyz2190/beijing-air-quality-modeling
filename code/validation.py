# -*- coding: utf-8 -*-
"""
validation.py
在同一批站点日上比较预警损失和两套预测区间。前两年拟合岭回归，第三年估计分组与误差分位数，第四年评分。
"""
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from protocol import read_panel, next_day

ROOT = Path(__file__).resolve().parents[1]
MET = ROOT / "outputs" / "metrics"
KEY = ["station", "date", "target_date"]
PROBS = {"Logistic": "logistic", "GAM-Logit": "probability", "Ridge": "p_heavy"}


def seasons(dates: pd.Series) -> pd.Series:
    return dates.dt.month % 12 // 3


def grouped_intervals(engine: dict, cal: pd.DataFrame, inputs: pd.DataFrame):
    """组别仅由目标月份与模型对数预测值确定；三分位切点与残差分位数严格取自第三年校准集。"""
    model = engine["forecast_model"]
    eta = model.predict(cal)
    residual = np.log1p(cal.PM25_next.to_numpy()) - eta
    cuts = np.quantile(eta, [1 / 3, 2 / 3])
    # 0 = 冬，1 = 春，2 = 夏，3 = 秋；每季按预测水平三分位划分为 3 档，合计 12 组
    group = 3 * seasons(cal.target_date).to_numpy() + np.searchsorted(cuts, eta)
    inventory = []
    for key in range(12):
        local = residual[group == key]
        if len(local) < 20:
            raise ValueError(f"分层校准第 {key} 组样本不足 20 条")
        q10, q90 = np.quantile(local, [0.10, 0.90])
        inventory.append([key, len(local), *cuts, q10, q90])
    params = pd.DataFrame(inventory, columns=["group", "n", "cut_low", "cut_high", "q10", "q90"])
    center = model.predict(inputs)
    assigned = 3 * seasons(inputs.target_date).to_numpy() + np.searchsorted(cuts, center)
    offsets = params.loc[assigned, ["q10", "q90"]].to_numpy()
    limits = np.maximum(0.0, np.expm1(center[:, None] + offsets))
    return params, assigned, limits


def compare_intervals(cases: pd.DataFrame) -> pd.DataFrame:
    obs = cases.PM25_next
    season = seasons(cases.target_date)
    slices = {
        "all": obs.notna(),
        "heavy": cases.heavy_poll_next.eq(1),
        **{name: season.eq(i) for i, name in enumerate(["winter", "spring", "summer", "autumn"])},
    }
    rows = []
    for method, prefix in [("pooled", ""), ("stratified", "group_")]:
        lo, hi = cases[prefix + "lower"], cases[prefix + "upper"]
        width = hi - lo
        # 80% 名义区间 Winkler Interval Score (α = 0.20 => 2/α = 10)
        score = width + 10.0 * ((lo - obs).clip(lower=0.0) + (obs - hi).clip(lower=0.0))
        for subset, mask in slices.items():
            rows.append([
                method,
                subset,
                int(mask.sum()),
                float(obs.between(lo, hi)[mask].mean()),
                float(width[mask].mean()),
                float(score[mask].mean()),
                int((mask & (obs < lo)).sum()),
                int((mask & (obs > hi)).sum()),
            ])
    return pd.DataFrame(rows, columns=["method", "subset", "n", "coverage", "width", "score", "below", "above"])


def compare_decisions(cases: pd.DataFrame) -> pd.DataFrame:
    truth = cases.heavy_poll_next.eq(1)
    rows = []
    for ratio in range(1, 11):
        cutoff = 1.0 / (1.0 + ratio)
        ref = cases.probability.ge(cutoff)
        for model, column in PROBS.items():
            alert = cases[column].ge(cutoff)
            tp = int((alert & truth).sum())
            fp = int((alert & ~truth).sum())
            fn = int((~alert & truth).sum())
            tn = int((~alert & ~truth).sum())
            days = int(cases.loc[alert, "target_date"].nunique())
            rows.append([
                ratio,
                model,
                tp,
                fp,
                fn,
                tn,
                tp / (tp + fn),
                tp / (tp + fp) if (tp + fp) else 0.0,
                ratio * fn + fp,
                days,
                int((alert != ref).sum()),
            ])
    return pd.DataFrame(
        rows,
        columns=["ratio", "model", "TP", "FP", "FN", "TN", "recall", "precision", "loss", "alert_days", "disagree_gam"],
    )


def export():
    engine = joblib.load(ROOT / "outputs/models/regression_artifacts.joblib")
    train, test = next_day(read_panel(ROOT / "data"), engine["forecast_features"])
    cal = train[train.target_date.ge("2015-03-01")]
    params, group, limits = grouped_intervals(engine, cal, test[["station", "target_date"] + engine["forecast_features"]])
    # 外连接可能改变行序，原始标签随键一同保留到配对完成。
    base = test[KEY + ["PM25", "PM25_valid_hrs", "PM25_imputed", "heavy_poll_next"]].copy()
    base = base.rename(columns={"heavy_poll_next": "label"})
    base["group"] = group
    base["group_lower"], base["group_upper"] = limits.T
    for name in ("warning_holdout", "forecast_holdout"):
        frame = pd.read_csv(MET / f"{name}.csv", parse_dates=["date", "target_date"])
        base = base.merge(frame, on=KEY, how="outer", validate="one_to_one", indicator=True)
        if not base.pop("_merge").eq("both").all():
            raise ValueError("次日浓度预报与分类预警目标日不一致")
    if not base.heavy_poll_next.eq(base.pop("label")).all():
        raise ValueError("重污染标签不一致")
    for name, frame in [
        ("calibration_groups", params),
        ("paired_holdout", base),
        ("interval_comparison", compare_intervals(base)),
        ("decision_comparison", compare_decisions(base)),
    ]:
        frame.to_csv(MET / f"{name}.csv", index=False)


if __name__ == "__main__":
    export()
