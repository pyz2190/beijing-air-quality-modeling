# -*- coding: utf-8 -*-
"""
01_data_prep.py
北京 12 站点空气质量数据清洗、日尺度面板聚合、缺失诊断与无泄漏特征工程
数据集来源：UCI Beijing Multi-Site Air-Quality Dataset (2013-03-01 至 2017-02-28, CC BY 4.0)
原始论文：Zhang et al. (2017), Proceedings of the Royal Society A, 473(2205), 20170457.
"""

import json
from protocol import CUT, MIN_HOURS
from io import BytesIO
import tarfile
import zipfile
import urllib.request
from pathlib import Path
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
RAW_CACHE_DIR = BASE_DIR / "raw_cache"
PRSA_DIR = RAW_CACHE_DIR / "prsa" / "PRSA_Data_20130301-20170228"
DATA_DIR = BASE_DIR / "data"
METRICS_DIR = BASE_DIR / "outputs" / "metrics"

DATA_DIR.mkdir(parents=True, exist_ok=True)
METRICS_DIR.mkdir(parents=True, exist_ok=True)

# 12 个国控监测站地理与功能区元数据（依据 Zhang et al., 2017 与北京市生态环境监测中心）
STATIONS_META = [
    {"station": "Aotizhongxin", "station_cn": "奥体中心", "lat": 39.982, "lon": 116.397, "zone": "Urban", "zone_cn": "城区", "ring_dist_km": 7.8},
    {"station": "Dongsi", "station_cn": "东四", "lat": 39.929, "lon": 116.417, "zone": "Urban", "zone_cn": "城区", "ring_dist_km": 2.9},
    {"station": "Guanyuan", "station_cn": "官园", "lat": 39.929, "lon": 116.339, "zone": "Urban", "zone_cn": "城区", "ring_dist_km": 5.3},
    {"station": "Nongzhanguan", "station_cn": "农展馆", "lat": 39.937, "lon": 116.461, "zone": "Urban", "zone_cn": "城区", "ring_dist_km": 6.4},
    {"station": "Tiantan", "station_cn": "天坛", "lat": 39.886, "lon": 116.407, "zone": "Urban", "zone_cn": "城区", "ring_dist_km": 3.5},
    {"station": "Wanliu", "station_cn": "万柳", "lat": 39.987, "lon": 116.287, "zone": "Urban", "zone_cn": "城区", "ring_dist_km": 11.7},
    {"station": "Wanshouxigong", "station_cn": "万寿西宫", "lat": 39.878, "lon": 116.352, "zone": "Urban", "zone_cn": "城区", "ring_dist_km": 5.2},
    {"station": "Gucheng", "station_cn": "古城", "lat": 39.914, "lon": 116.184, "zone": "Transition", "zone_cn": "城郊过渡", "ring_dist_km": 17.8},
    {"station": "Changping", "station_cn": "昌平", "lat": 40.217, "lon": 116.230, "zone": "Suburban", "zone_cn": "远郊城镇", "ring_dist_km": 36.2},
    {"station": "Shunyi", "station_cn": "顺义", "lat": 40.127, "lon": 116.655, "zone": "Suburban", "zone_cn": "远郊城镇", "ring_dist_km": 32.1},
    {"station": "Huairou", "station_cn": "怀柔", "lat": 40.328, "lon": 116.628, "zone": "Suburban", "zone_cn": "远郊城镇", "ring_dist_km": 50.6},
    {"station": "Dingling", "station_cn": "定陵", "lat": 40.292, "lon": 116.220, "zone": "Background", "zone_cn": "北部对照", "ring_dist_km": 44.3},
]

# 16 方位风向到气象方位角映射（风来向，正北=0°，顺时针递增）
WD_TO_DEG = {
    "N": 0.0, "NNE": 22.5, "NE": 45.0, "ENE": 67.5,
    "E": 90.0, "ESE": 112.5, "SE": 135.0, "SSE": 157.5,
    "S": 180.0, "SSW": 202.5, "SW": 225.0, "WSW": 247.5,
    "W": 270.0, "WNW": 292.5, "NW": 315.0, "NNW": 337.5,
}


def ensure_raw_data():
    """若本地未解压原始小时数据，则自动从 UCI 下载并解压。"""
    if PRSA_DIR.exists() and len(list(PRSA_DIR.glob("*.csv"))) == 12:
        return
    RAW_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    outer_zip = RAW_CACHE_DIR / "uci_beijing.zip"
    if not outer_zip.exists():
        url = "https://archive.ics.uci.edu/static/public/501/beijing+multi+site+air+quality+data.zip"
        print(f"Downloading UCI dataset from {url} ...")
        urllib.request.urlretrieve(url, outer_zip)
    extracted_dir = RAW_CACHE_DIR / "extracted"
    with zipfile.ZipFile(outer_zip, "r") as zf:
        zf.extractall(extracted_dir)
    inner_zip = extracted_dir / "PRSA2017_Data_20130301-20170228.zip"
    with zipfile.ZipFile(inner_zip, "r") as zf:
        zf.extractall(RAW_CACHE_DIR / "prsa")


def calc_relative_humidity(temp_c: pd.Series, dewp_c: pd.Series) -> pd.Series:
    """使用 Magnus-Tetens 公式由气温与露点温度计算相对湿度 (%)。"""
    a, b = 17.625, 243.04
    rh = 100.0 * np.exp((a * dewp_c) / (b + dewp_c) - (a * temp_c) / (b + temp_c))
    return rh.clip(0.0, 100.0)


def mode_or_nan(series: pd.Series):
    s = series.dropna()
    if s.empty:
        return np.nan
    return s.mode().iloc[0]


def classify_pm_grade(pm25: pd.Series) -> pd.Series:
    """
    依据中国《环境空气质量标准》(GB 3095-2012) 及 AQI 技术规定 (HJ 633-2012)
    将日均 PM2.5 划分为 4 级序次标签：
    0: 优 (<=35), 1: 良 (35-75], 2: 轻中度污染 (75-150], 3: 重度及以上污染 (>150)
    """
    bins = [-np.inf, 35.0, 75.0, 150.0, np.inf]
    return pd.cut(pm25, bins=bins, labels=[0, 1, 2, 3]).astype("float")


def hourly_frames():
    """优先按站读取随附的小时表，支持没有缓存和网络的空目录。"""
    archive = DATA_DIR / "hourly.tar.xz"
    expected = {f"PRSA_Data_{s['station']}_20130301-20170228.csv" for s in STATIONS_META}
    if archive.exists():
        with tarfile.open(archive, "r|xz") as tar:
            for member in tar:
                if not member.isfile() or member.name not in expected:
                    raise ValueError(f"Unexpected station record: {member.name}")
                expected.remove(member.name)
                yield pd.read_csv(BytesIO(tar.extractfile(member).read()))
        if expected:
            raise ValueError(f"Missing station records: {sorted(expected)}")
    else:
        ensure_raw_data()
        for name in sorted(expected):
            yield pd.read_csv(PRSA_DIR / name)


def build_daily_panel():

    meta_df = pd.DataFrame(STATIONS_META)
    meta_df.to_csv(DATA_DIR / "stations_metadata.csv", index=False, encoding="utf-8-sig")

    hourly_missing_records = []
    daily_frames = []
    total_hourly_rows = 0

    pollutant_cols = ["PM2.5", "PM10", "SO2", "NO2", "CO", "O3"]
    met_cols = ["TEMP", "PRES", "DEWP", "RAIN", "wd", "WSPM"]

    for df in hourly_frames():
        station = df["station"].iloc[0]
        total_hourly_rows += len(df)

        # 记录小时尺度缺失统计
        miss_rec = {"station": station, "hourly_rows": int(len(df))}
        for col in pollutant_cols + met_cols:
            miss_rec[f"miss_pct_{col}"] = round(float(df[col].isna().mean() * 100), 3)
        hourly_missing_records.append(miss_rec)

        # 构建日期与派生小时气象量
        df["date"] = pd.to_datetime(df[["year", "month", "day"]])
        df["RH"] = calc_relative_humidity(df["TEMP"], df["DEWP"])
        df["wd_deg"] = df["wd"].map(WD_TO_DEG)
        rad = np.deg2rad(df["wd_deg"])
        # 气象学风矢量分解：u > 0 为西风（自西向东），v > 0 为南风（自南向北，易输送华北平原污染物）
        df["wind_u"] = -df["WSPM"] * np.sin(rad)
        df["wind_v"] = -df["WSPM"] * np.cos(rad)
        df["is_calm"] = (df["WSPM"] <= 1.0).astype(float)
        df.loc[df["WSPM"].isna(), "is_calm"] = np.nan

        # 聚合为日尺度面板
        g = df.groupby("date", as_index=False)
        daily = g.agg(
            PM25=("PM2.5", "mean"),
            PM25_max=("PM2.5", "max"),
            PM25_valid_hrs=("PM2.5", "count"),
            PM10=("PM10", "mean"),
            SO2=("SO2", "mean"),
            NO2=("NO2", "mean"),
            CO=("CO", "mean"),
            O3=("O3", "mean"),
            TEMP=("TEMP", "mean"),
            TEMP_min=("TEMP", "min"),
            TEMP_max=("TEMP", "max"),
            PRES=("PRES", "mean"),
            DEWP=("DEWP", "mean"),
            RH=("RH", "mean"),
            RAIN=("RAIN", "sum"),
            WSPM=("WSPM", "mean"),
            wind_u=("wind_u", "mean"),
            wind_v=("wind_v", "mean"),
            calm_ratio=("is_calm", "mean"),
            wd_dominant=("wd", mode_or_nan),
        )
        daily["station"] = station
        daily["TEMP_range"] = daily["TEMP_max"] - daily["TEMP_min"]
        daily["wind_vec_speed"] = np.sqrt(daily["wind_u"] ** 2 + daily["wind_v"] ** 2)
        # 合成风来向角（0-360°）
        vec_deg = (np.rad2deg(np.arctan2(-daily["wind_u"], -daily["wind_v"])) + 360.0) % 360.0
        daily["wind_angle_deg"] = vec_deg
        daily_frames.append(daily)

    raw_daily = pd.concat(daily_frames, ignore_index=True)
    raw_daily = raw_daily.sort_values(["station", "date"]).reset_index(drop=True)
    raw_daily["date_str"] = raw_daily["date"].dt.strftime("%Y-%m-%d")

    # 保存原始日尺度面板（保留真实缺失值以供缺失诊断可视化）
    raw_export_cols = [
        "date_str", "station", "PM25", "PM25_max", "PM25_valid_hrs",
        "PM10", "SO2", "NO2", "CO", "O3",
        "TEMP", "TEMP_min", "TEMP_max", "TEMP_range", "PRES", "DEWP", "RH",
        "RAIN", "WSPM", "wind_u", "wind_v", "wind_vec_speed", "wind_angle_deg",
        "calm_ratio", "wd_dominant",
    ]
    raw_out = raw_daily[raw_export_cols].rename(columns={"date_str": "date"})
    raw_out.to_csv(DATA_DIR / "beijing_daily_panel_raw.csv.xz", index=False, float_format="%.2f")

    # 统计日尺度原始缺失率
    daily_cols_check = ["PM25", "PM10", "SO2", "NO2", "CO", "O3", "TEMP", "PRES", "DEWP", "RH", "WSPM", "wind_u", "wind_v"]
    daily_missing_before = {
        c: {"count": int(raw_daily[c].isna().sum()), "pct": round(float(raw_daily[c].isna().mean() * 100), 3)}
        for c in daily_cols_check
    }

    # =========================
    # 无时间泄漏数据清洗与插补
    # =========================
    clean = raw_daily.merge(meta_df, on="station", how="left")
    clean = clean.sort_values(["station", "date"]).reset_index(drop=True)

    # 低于 6 小时的浓度只对输入做因果填补。评分标签统一要求至少 20 小时。
    low_valid_mask = clean["PM25_valid_hrs"] < 6
    low_valid_days = int(low_valid_mask.sum())
    observed = clean["PM25"].where(clean.PM25_valid_hrs >= MIN_HOURS)
    clean["PM25_imputed"] = low_valid_mask.astype(int)
    clean.loc[low_valid_mask, "PM25"] = np.nan

    # 第 1 步：同日同功能区空间中位数插补（完全不涉及未来日期！）
    # 第 2 步：同日全市空间中位数插补
    # 第 3 步仅沿站内时间轴前向传播，保留仍未解决的缺失。
    impute_cols = [
        "PM25", "PM25_max", "PM10", "SO2", "NO2", "CO", "O3",
        "TEMP", "TEMP_min", "TEMP_max", "TEMP_range", "PRES", "DEWP", "RH",
        "RAIN", "WSPM", "wind_u", "wind_v", "wind_vec_speed", "wind_angle_deg", "calm_ratio",
    ]
    clean["month"] = clean["date"].dt.month
    for col in impute_cols:
        zone_med = clean.groupby(["date", "zone"])[col].transform("median")
        clean[col] = clean[col].fillna(zone_med)
        city_med = clean.groupby("date")[col].transform("median")
        clean[col] = clean[col].fillna(city_med)
        clean[col] = clean.groupby("station")[col].ffill(limit=5)
    clean["wd_dominant"] = clean.groupby("station")["wd_dominant"].ffill(limit=5)

    # 物理边界校验（如非负约束）
    for col in ["PM25", "PM25_max", "PM10", "SO2", "NO2", "CO", "O3", "RAIN", "WSPM", "wind_vec_speed"]:
        clean[col] = clean[col].clip(lower=0.0)
    clean["RH"] = clean["RH"].clip(0.0, 100.0)
    clean["calm_ratio"] = clean["calm_ratio"].clip(0.0, 1.0)

    # 描述统计只用有效观测。缩尾阈值在回归训练窗口内计算。
    q1, q3 = observed.quantile([0.25, 0.75])
    iqr = q3 - q1
    iqr_upper = q3 + 1.5 * iqr
    p995 = observed.quantile(.995)
    outlier_summary = {
        "Q1": round(float(q1), 2),
        "Median": round(float(observed.median()), 2),
        "Q3": round(float(q3), 2),
        "IQR": round(float(iqr), 2),
        "IQR_upper_fence": round(float(iqr_upper), 2),
        "count_above_IQR_fence": int((observed.dropna() > iqr_upper).sum()),
        "pct_above_IQR_fence": round(float((observed.dropna() > iqr_upper).mean() * 100), 2),
        "P99_5": round(float(p995), 2),
        "max_PM25": round(float(observed.max()), 2),
        "skewness_raw_PM25": round(float(observed.skew()), 3),
        "skewness_log1p_PM25": round(float(np.log1p(observed).skew()), 3),
    }

    # =========================
    # 时空特征工程（严防未来泄漏）
    # =========================
    clean["year"] = clean["date"].dt.year
    clean["day"] = clean["date"].dt.day
    clean["dayofyear"] = clean["date"].dt.day_of_year
    clean["dayofweek"] = clean["date"].dt.day_of_week
    clean["is_weekend"] = (clean["dayofweek"] >= 5).astype(int)
    # 季节：春(3-5), 夏(6-8), 秋(9-11), 冬(12-2)
    season_map = {3: "Spring", 4: "Spring", 5: "Spring",
                  6: "Summer", 7: "Summer", 8: "Summer",
                  9: "Autumn", 10: "Autumn", 11: "Autumn",
                  12: "Winter", 1: "Winter", 2: "Winter"}
    clean["season"] = clean["month"].map(season_map)
    # 北京市法定集中供暖季：每年 11 月 15 日至次年 3 月 15 日
    md = clean["month"] * 100 + clean["day"]
    clean["heating_season"] = ((md >= 1115) | (md <= 315)).astype(int)

    # 连续时间趋势项（单位：年，起点 2013-03-01）
    start_date = pd.Timestamp("2013-03-01")
    clean["days_since_start"] = (clean["date"] - start_date).dt.days
    clean["time_year"] = clean["days_since_start"] / 365.25

    # 年内傅里叶季节谐波
    clean["sin_doy"] = np.sin(2.0 * np.pi * clean["dayofyear"] / 365.25)
    clean["cos_doy"] = np.cos(2.0 * np.pi * clean["dayofyear"] / 365.25)
    clean["sin_2doy"] = np.sin(4.0 * np.pi * clean["dayofyear"] / 365.25)
    clean["cos_2doy"] = np.cos(4.0 * np.pi * clean["dayofyear"] / 365.25)

    # 气象衍生特征
    clean["DEWP_DEP"] = (clean["TEMP"] - clean["DEWP"]).clip(lower=0.0)
    clean["log_rain"] = np.log1p(clean["RAIN"])
    clean["is_rain"] = (clean["RAIN"] > 0.0).astype(int)
    clean["log_PM25"] = np.log1p(clean["PM25"])

    # 组内严格过去滞后特征与气象变化率
    clean = clean.sort_values(["station", "date"]).reset_index(drop=True)
    grp = clean.groupby("station", group_keys=False)

    clean["PRES_change_1d"] = grp["PRES"].diff(1)
    clean["TEMP_change_1d"] = grp["TEMP"].diff(1)
    clean["RH_change_1d"] = grp["RH"].diff(1)

    clean["PM25_lag1"] = grp["PM25"].shift(1)
    clean["PM25_lag2"] = grp["PM25"].shift(2)
    clean["PM25_lag3"] = grp["PM25"].shift(3)
    clean["log_PM25_lag1"] = grp["log_PM25"].shift(1)
    clean["PM25_roll3_mean"] = grp["PM25"].transform(lambda s: s.shift(1).rolling(3, min_periods=1).mean())
    clean["PM25_roll7_mean"] = grp["PM25"].transform(lambda s: s.shift(1).rolling(7, min_periods=1).mean())
    clean["PM25_diff_1d"] = clean["PM25"] - clean["PM25_lag1"]

    # 标签永不取输入插补值，先检验站点日历完整性。
    if not grp.date.diff().dropna().eq(pd.Timedelta(days=1)).all():
        raise ValueError("请先核对缺日或重复日期")
    clean["target_date"] = grp.date.shift(-1)
    clean["target_hours"] = grp.PM25_valid_hrs.shift(-1).astype("Int64")
    clean["PM25_next"] = observed.groupby(clean.station).shift(-1)
    clean["log_PM25_next"] = np.log1p(clean.PM25_next)
    clean["grade"] = classify_pm_grade(observed)
    clean["grade_next"] = classify_pm_grade(clean.PM25_next)
    clean["heavy_poll"] = (observed > 150).where(observed.notna()).astype("Int64")
    clean["heavy_poll_next"] = (clean.PM25_next > 150).where(clean.PM25_next.notna()).astype("Int64")
    clean["split"] = np.where(clean.date < CUT, "train", "test")

    # 滚动时间窗折编号（4个完整观测年度：Y1:2013-03~2014-02, Y2:2014-03~2015-02, Y3:2015-03~2016-02, Y4:2016-03~2017-02）
    conditions = [
        clean["date"] < pd.Timestamp("2014-03-01"),
        (clean["date"] >= pd.Timestamp("2014-03-01")) & (clean["date"] < pd.Timestamp("2015-03-01")),
        (clean["date"] >= pd.Timestamp("2015-03-01")) & (clean["date"] < pd.Timestamp("2016-03-01")),
        clean["date"] >= pd.Timestamp("2016-03-01"),
    ]
    clean["obs_year"] = np.select(conditions, ["2013-2014", "2014-2015", "2015-2016", "2016-2017"], default="2016-2017")

    # 导出精简而完整的建模表（控制整个 data/ 目录严格 < 10 MB；站点经纬度与中文名存于 stations_metadata.csv）
    export_cols = [
        "date", "obs_year", "split", "station", "zone",
        "year", "month", "day", "dayofyear", "dayofweek", "is_weekend", "season", "heating_season", "time_year",
        "sin_doy", "cos_doy", "sin_2doy", "cos_2doy",
        "PM25", "PM25_valid_hrs", "PM25_imputed", "target_date", "target_hours", "log_PM25", "PM25_max", "PM10", "SO2", "NO2", "CO", "O3",
        "TEMP", "TEMP_range", "PRES", "DEWP", "DEWP_DEP", "RH", "RAIN", "log_rain", "is_rain",
        "WSPM", "wind_u", "wind_v", "wind_vec_speed", "wind_angle_deg", "calm_ratio", "wd_dominant",
        "PRES_change_1d", "TEMP_change_1d", "RH_change_1d",
        "PM25_lag1", "PM25_lag2", "PM25_lag3", "log_PM25_lag1", "PM25_roll3_mean", "PM25_roll7_mean", "PM25_diff_1d",
        "grade", "heavy_poll", "PM25_next", "log_PM25_next", "grade_next", "heavy_poll_next",
    ]
    clean_export = clean[export_cols].copy()
    clean_export["date"] = clean_export["date"].dt.strftime("%Y-%m-%d")
    # 统一舍入导出，原始小时数和插补标志随表保留。
    round3_cols = ["time_year", "sin_doy", "cos_doy", "sin_2doy", "cos_2doy", "log_PM25", "log_rain", "calm_ratio", "log_PM25_lag1", "log_PM25_next"]
    for c in clean_export.select_dtypes(include=[np.floating]).columns:
        clean_export[c] = clean_export[c].round(3 if c in round3_cols else 2)
    clean_export.to_csv(DATA_DIR / "beijing_daily_modeling.csv.xz", index=False)

    # 保存完整预处理摘要 JSON
    grade_counts = clean["grade"].value_counts().sort_index().to_dict()
    prep_summary = {
        "source": "UCI Beijing Multi-Site Air-Quality Dataset (CC BY 4.0)",
        "date_range": ["2013-03-01", "2017-02-28"],
        "n_stations": 12,
        "total_hourly_rows": int(total_hourly_rows),
        "total_daily_rows": int(len(clean_export)),
        "train_rows": int((clean_export["split"] == "train").sum()),
        "test_rows": int((clean_export["split"] == "test").sum()),
        "low_valid_hours_replaced": low_valid_days,
        "min_target_hours": MIN_HOURS,
        "invalid_target_days": int(observed.isna().sum()),
        "valid_target_days": int(observed.count()),
        "daily_missing_before": daily_missing_before,
        "daily_missing_after_core": int(clean_export[["PM25", "TEMP", "PRES", "DEWP", "RH", "WSPM", "wind_u", "wind_v"]].isna().sum().sum()),
        "outlier_summary": outlier_summary,
        "grade_distribution": {str(k): int(v) for k, v in grade_counts.items()},
        "heavy_pollution_rate_pct": round(float(clean["heavy_poll"].mean() * 100), 2),
        "hourly_missing_by_station": hourly_missing_records,
        "data_files_size_mb": {
            p.name: round(p.stat().st_size / (1024 * 1024), 3)
            for p in sorted(DATA_DIR.iterdir()) if p.is_file()
        },
    }
    prep_summary["total_data_size_mb"] = round(sum(prep_summary["data_files_size_mb"].values()), 3)

    with open(METRICS_DIR / "01_data_prep_summary.json", "w", encoding="utf-8") as f:
        json.dump(prep_summary, f, ensure_ascii=False, indent=2, allow_nan=False)

    print("Data prep completed successfully!")
    print(f"Total hourly rows processed: {total_hourly_rows:,}")
    print(f"Total daily station-days: {len(clean_export):,} (train={prep_summary['train_rows']:,}, test={prep_summary['test_rows']:,})")
    print(f"Data files sizes (MB): {prep_summary['data_files_size_mb']}, Total = {prep_summary['total_data_size_mb']} MB")


if __name__ == "__main__":
    build_daily_panel()
