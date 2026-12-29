"""面板观察、标签与日期切分的统一约定。"""
import numpy as np
import pandas as pd

CUT = pd.Timestamp("2016-03-01")
MIN_HOURS = 20
MET_NUM_FEATURES = [
    "time_year", "sin_doy", "cos_doy", "sin_2doy", "cos_2doy",
    "heating_season", "is_weekend", "TEMP", "TEMP_range", "PRES", "RH",
    "WSPM", "wind_u", "wind_v", "calm_ratio", "log_rain", "PRES_change_1d",
]
OLS_FORMULA = "log_PM25 ~ " + " + ".join(MET_NUM_FEATURES) + " + C(station)"


def valid_days(df):
    return df.loc[df.PM25_valid_hrs.ge(MIN_HOURS) & df.PM25_imputed.eq(0)].copy()


def read_panel(directory):
    d = pd.read_csv(directory / "beijing_daily_modeling.csv.xz", parse_dates=["date", "target_date"])
    if d.duplicated(["station", "date"]).any():
        raise ValueError("站点日期重复")
    return d.sort_values(["station", "date"]).reset_index(drop=True)


def next_day(df, features):
    d = df.dropna(subset=features + ["PM25_next", "target_date", "grade_next", "heavy_poll_next"]).copy()
    if not (d.target_date - d.date).eq(pd.Timedelta(days=1)).all() or not d.target_hours.ge(MIN_HOURS).all():
        raise ValueError("次日标签存在时间错位或有效小时不足")
    return [x.reset_index(drop=True) for x in (d[d.target_date < CUT], d[d.target_date >= CUT])]


def annual_folds(frame, date="date"):
    """扩展窗，按整日分组，末年不参与任何调参。"""
    if frame[date].max() >= CUT:
        raise ValueError("调参数据包含留出年")
    for year in (2014, 2015):
        start, end = pd.Timestamp(year, 3, 1), pd.Timestamp(year + 1, 3, 1)
        a = np.flatnonzero(frame[date] < start)
        b = np.flatnonzero((frame[date] >= start) & (frame[date] < end))
        if a.size and b.size:
            yield a, b


def station_acf(df, col, lags=7):
    """以日历天为滞后单位，跳过缺口，不把跨天缺失两端当成相邻观测。"""
    ts = df.pivot(index="date", columns="station", values=col).asfreq("D")
    return [float(ts.corrwith(ts.shift(i)).mean()) for i in range(1, lags+1)]
