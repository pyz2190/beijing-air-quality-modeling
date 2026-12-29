"""仅回顾历史，不用于留出年预测。对 GAM 用经验气候分布的完整积分。"""
import numpy as np
import pandas as pd
import patsy
from scipy.stats import theilslopes

FORMULA = ("1 + cr(time_year, df={df}, constraints='center') + heating_season + is_weekend "
           "+ cr(TEMP, df=4, constraints='center') + cr(RH, df=4, constraints='center') + cr(PRES, df=3, constraints='center') + cr(WSPM, df=4, constraints='center') "
           "+ cr(TEMP_range, df=3, constraints='center') + calm_ratio + log_rain + PRES_change_1d "
           "+ cc(dayofyear, df=5, constraints='center') + te(cr(wind_u, df=4), cr(wind_v, df=4), constraints='center') + C(station)")


def normalized_gam(data, df=10):
    """同月基准保留日期项，全年基准同时平均季节项。按原浓度尺度求期望。"""
    # df 表示中心化前的基函数数目。中心化吸收一项常数以避免与截距共线。
    x = patsy.dmatrix(FORMULA.format(df=df-1), data, return_type="dataframe")
    met = np.array([any(k in col for k in ("TEMP","RH","PRES","WSPM","wind_u","wind_v",
                                           "log_rain","calm_ratio")) for col in x])
    seasonal = np.array(["dayofyear" in col or "heating_season" in col for col in x])
    X = x.to_numpy()
    inv = np.linalg.pinv(X)
    y = data.log_PM25.to_numpy()
    beta = inv @ y
    mu = X @ beta
    err = y - mu
    smear = np.exp(err).mean()
    # 风场和其他天气项成组处理；用所有有效站点日的联合经验分布。
    weather = X[:, met] @ beta[met]
    factors = pd.Series(np.exp(weather)).groupby(data.month.to_numpy()).transform("mean").to_numpy()
    same_month = np.maximum(0, np.exp(mu-weather)*smear*factors-1)
    actual = np.maximum(0, np.exp(mu)*smear-1)
    fixed = ~(met | seasonal)
    def smooth(b, scale):
        trend = X[:,fixed] @ b[fixed]
        climate = X[:,~fixed] @ b[~fixed]
        return np.maximum(0, np.exp(trend)*scale*np.exp(climate).mean(axis=0)-1)
    annual = smooth(beta, smear)
    # 固定观测设计的分块野生自助法。同日所有站点使用相同符号，连续若干日为一块。
    # 固定设计矩阵的广义逆可复用，每次重估全部系数及反变换因子。
    month, dates = pd.factorize(data.date.dt.to_period("M"), sort=True)
    time = data.groupby(data.date.dt.to_period("M")).time_year.mean().to_numpy()
    day = (data.date - data.date.min()).dt.days.to_numpy()
    def monthly(a):
        return np.bincount(month, weights=a) / np.bincount(month)
    def bootstrap(length, repeats):
        rng = np.random.default_rng(2026 + length)
        slopes = []
        for pos in range(0, repeats, 24):
            n = min(repeats-pos, 24)
            blocks = (day[:,None] + rng.integers(length,size=(1,n))) // length
            signs = rng.choice([-1.,1.],size=(blocks.max()+1,n))
            yb = mu[:,None] + err[:,None]*signs[blocks, np.arange(n)]
            coef = inv @ yb
            series = smooth(coef, np.exp(yb-X@coef).mean(axis=0))
            slopes.extend(theilslopes(monthly(v),time).slope for v in series.T)
        return {"block_days":length,"replicates":repeats,
                "percentile_95":np.quantile(slopes,[.025,.975]).round(3).tolist()}
    details = {"time_df":df, "slope":round(float(theilslopes(monthly(annual),time).slope),3),
               "months":len(dates), "acf1":round(float(pd.Series(monthly(annual)).autocorr()),4),
               "sensitivity":[bootstrap(k,499) for k in (14,30,60)] if df==10 else []}
    if df == 10:
        # 同一历月的 E[B·M] - E[B]E[M] 等于经验协方差。
        # B 含还原因子、站点与日期项，M 包含全部天气项。
        base, mult = np.exp(mu-weather)*smear, np.exp(weather)
        audit = []
        for m in range(1,13):
            j = data.month.to_numpy()==m
            cov = np.mean((base[j]-base[j].mean())*(mult[j]-mult[j].mean()))
            audit.append({"month":m,"n":int(j.sum()),"covariance":float(cov),
                          "mean_weather":float((actual[j]-same_month[j]).mean())})
        details["weather_audit"] = audit
    return actual, same_month, annual, details


def summarise(data, rf, metrics):
    d = data.copy()
    d["fitted"], d["pm25_gam_seasonal_norm"], d["pm25_gam_norm"], detail = normalized_gam(d)
    # 对每种时间基函数设定，同时比较趋势、去趋势后季节幅度和年度分解。
    sensitivity = []
    detail["df_sensitivity"] = {}
    for k in (8,10,12):
        if k == 10:
            f,n,a,t = d.fitted,d.pm25_gam_seasonal_norm,d.pm25_gam_norm,detail
        else:
            f,n,a,t = normalized_gam(d,k)
        detail["df_sensitivity"][str(k)] = t["slope"]
        temp = d[["obs_year","month","ym","time_year","PM25"]].copy()
        temp["standard"],temp["weather"],temp["unexplained"] = n, f-n, d.PM25-f
        temp["annual"] = a
        m = temp.groupby("ym")[["month","time_year","annual"]].mean()
        trend = theilslopes(m.annual,m.time_year).slope
        seasonal = (m.annual-trend*m.time_year).groupby(m.month).mean()
        amplitude = seasonal.max()-seasonal.min()
        for year,group in temp.groupby("obs_year"):
            sensitivity.append({"basis":k,"obs_year":year,"annual_slope":trend,
                                "month_range_detrended":amplitude,
                                **group[["PM25","standard","weather","unexplained"]].mean().to_dict()})
    pd.DataFrame(sensitivity).to_csv(metrics/"gam_basis_sensitivity.csv",index=False)
    d["pm25_obs"] = d.PM25
    d["weather"] = d.fitted - d.pm25_gam_seasonal_norm
    d["unexplained"] = d.pm25_obs - d.fitted
    cols = ["time_year", "pm25_obs", "fitted", "pm25_gam_seasonal_norm",
            "pm25_gam_norm", "weather", "unexplained"]
    monthly = d.groupby(["ym","obs_year"], as_index=False)[cols].mean().merge(rf,on="ym", validate="1:1")
    annual = d.groupby("obs_year", as_index=False)[cols].mean()
    annual = annual.merge(monthly.groupby("obs_year",as_index=False).rf_norm_pm25.mean(),on="obs_year")
    for key in ("pm25_obs","pm25_gam_seasonal_norm","weather","unexplained"):
        annual[key+"_vs_Y1"] = annual[key] - annual[key].iloc[0]
        annual[key+"_yoy"] = annual[key].diff()
    annual.to_csv(metrics/"annual_weather_emission_decomposition.csv",index=False,float_format="%.7f")
    monthly.to_csv(metrics/"meteorological_normalisation_monthly.csv",index=False,float_format="%.7f")
    def slope(col):
        return {"theil_sen_slope_ug_per_yr":round(float(theilslopes(monthly[col],monthly.time_year).slope),3)}
    return {"observed":slope("pm25_obs"), "gam_normalised":{**slope("pm25_gam_norm"),**detail},
            "rf_normalised":slope("rf_norm_pm25"),"rf_samples":200}
