"""在留出年前完成选模和误差校准。页面使用同一经验分布的均值、分位数和超标概率。"""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import Ridge
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, r2_score, mean_squared_error

from protocol import next_day


def distribution(engine, frame):
    center = engine["forecast_model"].predict(frame)
    # 浓度及区间均回到原尺度，预测抽样值不能小于 0。
    values = np.maximum(0, np.expm1(center[:, None] + engine["calibration_errors"][None, :]))
    lo, hi = np.quantile(values, [0.10, 0.90], axis=1)
    cdf = np.column_stack([(values <= k).mean(axis=1) for k in (35, 75, 150)])
    prob = np.diff(cdf, axis=1, prepend=0., append=1.)
    return values.mean(axis=1), lo, hi, prob


def forecast_experiment(df, features, metrics):
    tr, test = next_day(df, features)
    fit = tr[tr.target_date < "2015-03-01"]
    valid = fit[fit.target_date >= "2014-03-01"]
    early = fit[fit.target_date < "2014-03-01"]
    cal = tr[tr.target_date >= "2015-03-01"]
    def estimator(label):
        model = (Ridge(alpha=float(label.split("=")[-1])) if label.startswith("Ridge") else
                 HistGradientBoostingRegressor(max_iter=200, max_depth=5, learning_rate=.05,
                     min_samples_leaf=20, early_stopping=False, random_state=42))
        return make_pipeline(ColumnTransformer([
            ("num", StandardScaler(), features),
            ("cat", OneHotEncoder(drop="first", sparse_output=False, handle_unknown="ignore"), ["station"])
        ]), model)
    # 只在 Y2 比较候选项，Y3 整年保留给校准，不用它来选择模型。
    candidates = ["Ridge α=" + str(x) for x in (.1, 1, 10, 100, 1000)] + ["HistGradientBoosting"]
    loss = {}
    for name in candidates:
        fitted = estimator(name).fit(early, early.log_PM25_next)
        smear = np.exp(early.log_PM25_next - fitted.predict(early)).mean()
        pred = np.maximum(0, np.exp(fitted.predict(valid))*smear - 1)
        loss[name] = mean_absolute_error(valid.PM25_next, pred)
    winner = min(loss, key=loss.get)
    contenders = [min(candidates[:-1], key=loss.get), candidates[-1]]
    results = []
    y = test.PM25_next.to_numpy()
    for name in contenders:
        model = estimator(name).fit(fit, fit.log_PM25_next)
        errors = np.log1p(cal.PM25_next.to_numpy()) - model.predict(cal)
        engine = {"forecast_model": model, "calibration_errors": errors, "forecast_name": name,
                  "forecast_features": features}
        chunks = [distribution(engine, test.iloc[i:i+128]) for i in range(0, len(test), 128)]
        mean, low, high, prob = [np.concatenate(part) for part in zip(*chunks)]
        results.append({"model": name, "selected": name == winner, "validation_MAE": round(loss[name], 3),
                        "R2_orig": round(r2_score(y, mean), 4),
                        "RMSE_orig": round(np.sqrt(mean_squared_error(y, mean)), 2),
                        "MAE_orig": round(mean_absolute_error(y, mean), 2)})
        if name == winner:
            best = engine
            out = test[["station", "date", "target_date", "PM25_next"]].copy()
            out["prediction"], out["lower"], out["upper"] = mean, low, high
            out["p_heavy"] = prob[:, 3]
            out["covered"] = out.PM25_next.between(low, high)
            out["width"] = high - low
    out.to_csv(metrics / "forecast_holdout.csv", index=False, float_format="%.6f")
    def interval(block):
        return {"n": len(block), "coverage": round(float(block.covered.mean()), 4),
                "mean_width": round(float(block.width.mean()), 2)}
    groups = {"all": interval(out), "above150": interval(out[out.PM25_next > 150])}
    for season, months in zip(["spring","summer","autumn","winter"], [(3,4,5),(6,7,8),(9,10,11),(12,1,2)]):
        groups[season] = interval(out[out.target_date.dt.month.isin(months)])
    return results, best, {"model": winner, "n_fit": len(fit), "n_calibration": len(cal),
                           "validation_mae": loss, "coverage_by_group": groups}
