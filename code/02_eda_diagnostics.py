# -*- coding: utf-8 -*-
"""
02_eda_diagnostics.py
探索性统计分析与经典假设违背诊断：
1. 12 站点空间异质性统计检验（单因素 ANOVA + 非参数 Kruskal-Wallis）
2. 采暖季 vs 非采暖季、南风 vs 北风对比检验（Mann-Whitney U + Cliff's delta / 效应量）
3. 协变量多重共线性诊断（VIF 方差膨胀因子）
4. 时间自相关诊断（站内 ACF/PACF、Ljung-Box Q 检验）
5. 气象-污染物相关矩阵与年度原始观测统计
"""

import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.outliers_influence import variance_inflation_factor
from statsmodels.stats.diagnostic import acorr_ljungbox
from statsmodels.tsa.stattools import acf, pacf

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
METRICS_DIR = BASE_DIR / "outputs" / "metrics"
METRICS_DIR.mkdir(parents=True, exist_ok=True)


def run_eda_diagnostics():
    df = pd.read_csv(DATA_DIR / "beijing_daily_modeling.csv", parse_dates=["date"])
    meta = pd.read_csv(DATA_DIR / "stations_metadata.csv")
    df = df.merge(meta[["station", "station_cn", "zone_cn", "lat", "lon", "ring_dist_km"]], on="station", how="left")

    # 1. 12 站点描述性统计与空间异质性检验
    station_stats = (
        df.groupby(["station", "station_cn", "zone", "zone_cn", "lat", "lon", "ring_dist_km"], as_index=False)
        .agg(
            pm25_mean=("PM25", "mean"),
            pm25_sd=("PM25", "std"),
            pm25_median=("PM25", "median"),
            pm25_p90=("PM25", lambda s: np.percentile(s, 90)),
            heavy_days=("heavy_poll", "sum"),
            heavy_pct=("heavy_poll", lambda s: s.mean() * 100),
            wspm_mean=("WSPM", "mean"),
            rh_mean=("RH", "mean"),
        )
        .sort_values("pm25_mean", ascending=False)
    )
    station_stats.to_csv(METRICS_DIR / "station_descriptive_stats.csv", index=False, encoding="utf-8-sig", float_format="%.3f")

    groups_pm25 = [g["PM25"].values for _, g in df.groupby("station")]
    groups_log = [g["log_PM25"].values for _, g in df.groupby("station")]
    f_stat, f_p = stats.f_oneway(*groups_log)
    kw_stat, kw_p = stats.kruskal(*groups_pm25)

    # 2. 采暖季 vs 非采暖季；南风(wind_v > 0.3) vs 北风(wind_v < -0.3)
    heat_1 = df.loc[df["heating_season"] == 1, "PM25"]
    heat_0 = df.loc[df["heating_season"] == 0, "PM25"]
    u_heat, p_heat = stats.mannwhitneyu(heat_1, heat_0, alternative="two-sided")

    south_w = df.loc[df["wind_v"] > 0.3, "PM25"]
    north_w = df.loc[df["wind_v"] < -0.3, "PM25"]
    u_wind, p_wind = stats.mannwhitneyu(south_w, north_w, alternative="two-sided")

    # 3. 观测年度与季节统计
    obs_year_stats = (
        df.groupby("obs_year", as_index=False)
        .agg(
            pm25_mean=("PM25", "mean"),
            pm25_median=("PM25", "median"),
            heavy_pct=("heavy_poll", lambda s: s.mean() * 100),
            wspm_mean=("WSPM", "mean"),
            rh_mean=("RH", "mean"),
            calm_pct=("calm_ratio", lambda s: s.mean() * 100),
        )
    )
    obs_year_stats.to_csv(METRICS_DIR / "obs_year_stats.csv", index=False, float_format="%.3f")

    season_order = ["Spring", "Summer", "Autumn", "Winter"]
    season_stats = (
        df.groupby("season", as_index=False)
        .agg(
            pm25_mean=("PM25", "mean"),
            pm25_median=("PM25", "median"),
            heavy_pct=("heavy_poll", lambda s: s.mean() * 100),
            o3_mean=("O3", "mean"),
            so2_mean=("SO2", "mean"),
            no2_mean=("NO2", "mean"),
        )
    )
    season_stats["season"] = pd.Categorical(season_stats["season"], categories=season_order, ordered=True)
    season_stats = season_stats.sort_values("season")
    season_stats.to_csv(METRICS_DIR / "season_stats.csv", index=False, float_format="%.3f")

    # 4. VIF 多重共线性检验（对比：引入全部气象原变量 vs 剔除强共线露点 DEWP 后的精简气象特征集）
    vif_full_cols = ["TEMP", "PRES", "DEWP", "RH", "TEMP_range", "WSPM", "wind_u", "wind_v", "calm_ratio", "log_rain", "time_year"]
    vif_clean_cols = ["TEMP", "PRES", "RH", "TEMP_range", "WSPM", "wind_u", "wind_v", "calm_ratio", "log_rain", "time_year", "heating_season"]

    def compute_vif(cols):
        X = df[cols].dropna().copy()
        X = (X - X.mean()) / X.std()
        X["const"] = 1.0
        vals = {}
        for i, c in enumerate(cols):
            vals[c] = round(float(variance_inflation_factor(X.values, i)), 3)
        return vals

    vif_full = compute_vif(vif_full_cols)
    vif_clean = compute_vif(vif_clean_cols)

    # 5. 时间自相关诊断（以全市日均序列及代表站点东四为例）
    city_daily = df.groupby("date", as_index=False)["PM25"].mean().sort_values("date")
    city_log = np.log1p(city_daily["PM25"].values)
    acf_vals = acf(city_log, nlags=14, fft=True)
    pacf_vals = pacf(city_log, nlags=14, method="ywm")
    lb_df = acorr_ljungbox(city_log, lags=[1, 3, 7, 14], return_df=True)

    # 站内平均 lag-1 自相关系数
    station_lag1_acfs = {}
    for st, g in df.sort_values("date").groupby("station"):
        s = g["log_PM25"].values
        station_lag1_acfs[st] = round(float(np.corrcoef(s[:-1], s[1:])[0, 1]), 4)

    # 6. 相关性矩阵（Spearman 秩相关，适合偏态数据）
    corr_cols = ["PM25", "PM10", "SO2", "NO2", "CO", "O3", "TEMP", "TEMP_range", "PRES", "DEWP", "RH", "RAIN", "WSPM", "wind_u", "wind_v", "calm_ratio"]
    corr_spearman = df[corr_cols].corr(method="spearman")
    corr_spearman.to_csv(METRICS_DIR / "spearman_corr_matrix.csv", float_format="%.4f")

    summary = {
        "overall": {
            "n_obs": int(len(df)),
            "pm25_mean": round(float(df["PM25"].mean()), 2),
            "pm25_sd": round(float(df["PM25"].std()), 2),
            "pm25_median": round(float(df["PM25"].median()), 2),
            "pm25_p90": round(float(np.percentile(df["PM25"], 90)), 2),
            "pm25_p95": round(float(np.percentile(df["PM25"], 95)), 2),
            "heavy_poll_pct": round(float(df["heavy_poll"].mean() * 100), 2),
        },
        "spatial_heterogeneity": {
            "anova_log_pm25_F": round(float(f_stat), 3),
            "anova_log_pm25_p": float(f_p),
            "kruskal_pm25_H": round(float(kw_stat), 3),
            "kruskal_pm25_p": float(kw_p),
            "highest_station": station_stats.iloc[0][["station", "station_cn", "pm25_mean", "heavy_pct"]].to_dict(),
            "lowest_station": station_stats.iloc[-1][["station", "station_cn", "pm25_mean", "heavy_pct"]].to_dict(),
        },
        "regime_tests": {
            "heating_mean": round(float(heat_1.mean()), 2),
            "non_heating_mean": round(float(heat_0.mean()), 2),
            "heating_diff_pct": round(float((heat_1.mean() - heat_0.mean()) / heat_0.mean() * 100), 2),
            "heating_mwu_p": float(p_heat),
            "south_wind_mean": round(float(south_w.mean()), 2),
            "north_wind_mean": round(float(north_w.mean()), 2),
            "south_vs_north_ratio": round(float(south_w.mean() / north_w.mean()), 2),
            "wind_mwu_p": float(p_wind),
        },
        "vif_with_dewp": vif_full,
        "vif_selected": vif_clean,
        "temporal_autocorrelation": {
            "city_log_pm25_acf_lag1_to_7": [round(float(x), 4) for x in acf_vals[1:8]],
            "city_log_pm25_pacf_lag1_to_7": [round(float(x), 4) for x in pacf_vals[1:8]],
            "ljung_box_Q": {str(int(idx)): {"stat": round(float(row["lb_stat"]), 2), "p": float(row["lb_pvalue"])} for idx, row in lb_df.iterrows()},
            "station_mean_lag1_acf": round(float(np.mean(list(station_lag1_acfs.values()))), 4),
            "station_lag1_acfs": station_lag1_acfs,
        },
        "top_spearman_with_pm25": {
            k: round(float(v), 4)
            for k, v in corr_spearman["PM25"].drop("PM25").sort_values(key=abs, ascending=False).items()
        },
    }

    with open(METRICS_DIR / "02_eda_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print("EDA & statistical diagnostics completed!")
    print(f"Overall PM2.5: mean={summary['overall']['pm25_mean']}, median={summary['overall']['pm25_median']}, heavy={summary['overall']['heavy_poll_pct']}%")
    print(f"Spatial ANOVA F={summary['spatial_heterogeneity']['anova_log_pm25_F']} (p={summary['spatial_heterogeneity']['anova_log_pm25_p']:.2e})")
    print(f"Heating vs Non-heating: {summary['regime_tests']['heating_mean']} vs {summary['regime_tests']['non_heating_mean']} (+{summary['regime_tests']['heating_diff_pct']}%)")
    print(f"South vs North wind PM2.5: {summary['regime_tests']['south_wind_mean']} vs {summary['regime_tests']['north_wind_mean']} ({summary['regime_tests']['south_vs_north_ratio']}x)")
    print(f"VIF max (with DEWP)={max(vif_full.values())}, VIF max (selected)={max(vif_clean.values())}")
    print(f"City log-PM2.5 ACF(1)={summary['temporal_autocorrelation']['city_log_pm25_acf_lag1_to_7'][0]}, mean station ACF(1)={summary['temporal_autocorrelation']['station_mean_lag1_acf']}")


if __name__ == "__main__":
    run_eda_diagnostics()
