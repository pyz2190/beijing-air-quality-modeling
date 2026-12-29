"""在留出年前完成选模和误差校准。页面使用同一经验分布的均值、分位数和超标概率。"""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.linear_model import Ridge, LinearRegression
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, r2_score, mean_squared_error

from protocol import next_day, valid_days


def scenario_pool(df, features):
    """仅按输入日天气和浓度分类。回放要求次日实测可用，不按误差筛选。"""
    _, holdout = next_day(df, features)
    d = valid_days(holdout).sort_values(["station", "date"])
    filters = {
        "冬季静稳高湿雾霾": (d.season=="Winter") & (d.RH>=70) & (d.PM25>150) & (d.WSPM<1.5),
        "西北强风": (d.wind_u>0) & (d.wind_v<0) & (d.WSPM>=3.5),
        "春季晴好通风": (d.season=="Spring") & (d.PM25<=35) & (d.WSPM>=2),
        "夏季高湿降雨": (d.season=="Summer") & (d.RAIN>1) & (d.RH>70),
        "自选站点日": d.PM25.notna(),
    }
    return d, filters


def export_scenarios(df, engine, metrics):
    d, filters = scenario_pool(df,engine["forecast_features"])
    rows = []
    for name, mask in filters.items():
        if name == "自选站点日":
            continue
        case = d[mask].head(1)
        row = case.iloc[0]
        mean, lo, hi, p = distribution(engine, case)
        rows.append({"scenario":name, "station":row.station, "date":row.date,
                     "target_date":row.target_date, "PM25":row.PM25, "PM25_next":row.PM25_next,
                     "prediction":mean[0], "lower":lo[0], "upper":hi[0],
                     **{f"p{i}":v for i,v in enumerate(p[0])},
                     "alert_r5":int(p[0,3]>=1/6), "abs_error":abs(row.PM25_next-mean[0])})
    pd.DataFrame(rows).to_csv(metrics/"scenario_replay.csv",index=False,float_format="%.8f")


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
    cal = tr[tr.target_date >= "2015-03-01"]
    def estimator(label):
        if label == "OLS":
            model = LinearRegression()
        elif label.startswith("Ridge"):
            model = Ridge(alpha=float(label.split("=")[-1]))
        else:
            model = HistGradientBoostingRegressor(max_iter=200, max_depth=5, learning_rate=.05,
                                                   min_samples_leaf=20, early_stopping=False, random_state=42)
        return make_pipeline(ColumnTransformer([
            ("num", StandardScaler(), features),
            ("cat", OneHotEncoder(drop="first", sparse_output=False, handle_unknown="ignore"), ["station"])
        ]), model)
    # 只在 Y2 比较候选项，Y3 整年保留给校准，不用它来选择模型。
    candidates = ["OLS"] + ["Ridge α=" + str(x) for x in (.1, 1, 10, 100, 1000)] + ["HistGradientBoosting"]
    folds = []
    for start in pd.date_range("2014-03-01",periods=4,freq="3MS"):
        end = start + pd.DateOffset(months=3)
        early = fit.loc[fit.target_date < start]
        valid = fit.loc[fit.target_date.between(start,end,inclusive="left")]
        for name in candidates:
            fitted = estimator(name).fit(early, early.log_PM25_next)
            smear = np.exp(early.log_PM25_next - fitted.predict(early)).mean()
            pred = np.maximum(0, np.exp(fitted.predict(valid))*smear - 1)
            folds.append({"model":name,"train_end":early.target_date.max(),"valid_from":start,
                          "valid_to":end-pd.Timedelta(days=1),"n":len(valid),
                          "MAE":mean_absolute_error(valid.PM25_next,pred)})
    scores = pd.DataFrame(folds)
    scores.to_csv(metrics/"forecast_rolling_cv.csv",index=False)
    loss = {name:float(np.average(rows.MAE,weights=rows.n))
            for name,rows in scores.groupby("model",sort=False)}
    winner = min(loss, key=loss.get)
    contenders = ["OLS", min(candidates[1:-1], key=loss.get), candidates[-1]]
    results = []
    y = test.PM25_next.to_numpy()
    comparisons = test[["station", "date", "target_date", "PM25_next"]].copy()
    comparisons["persistence"] = test.PM25
    for name in contenders:
        model = estimator(name).fit(fit, fit.log_PM25_next)
        errors = np.log1p(cal.PM25_next.to_numpy()) - model.predict(cal)
        engine = {"forecast_model": model, "calibration_errors": errors, "forecast_name": name,
                  "forecast_features": features}
        chunks = [distribution(engine, test.iloc[i:i+128]) for i in range(0, len(test), 128)]
        mean, low, high, prob = [np.concatenate(part) for part in zip(*chunks)]
        comparisons[name] = mean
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
    comparisons.to_csv(metrics/"forecast_comparison.csv", index=False, float_format="%.8f")
    export_scenarios(df,best,metrics)
    out.to_csv(metrics / "forecast_holdout.csv", index=False, float_format="%.6f")
    def interval(block):
        return {"n": len(block), "coverage": round(float(block.covered.mean()), 4),
                "mean_width": round(float(block.width.mean()), 2)}
    groups = {"all": interval(out), "above150": interval(out[out.PM25_next > 150])}
    for season, months in zip(["spring","summer","autumn","winter"], [(3,4,5),(6,7,8),(9,10,11),(12,1,2)]):
        groups[season] = interval(out[out.target_date.dt.month.isin(months)])
    return results, best, {"model": winner, "n_fit": len(fit), "n_calibration": len(cal),
                           "validation_mae": loss, "coverage_by_group": groups,
                           "persistence_mae": round(mean_absolute_error(y,test.PM25), 2)}
