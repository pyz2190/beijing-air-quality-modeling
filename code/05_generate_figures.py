# -*- coding: utf-8 -*-
"""
05_generate_figures.py
生成 10 张 300 DPI 学术出版级中文可视化图表（同时供项目报告 Word/PDF 与答辩 PPT 使用）
"""

import json
import warnings
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.gridspec as gridspec
import seaborn as sns
from statsmodels.tsa.stattools import acf

warnings.filterwarnings("ignore")

# 全局中文与学术风格配置
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 300
plt.rcParams["savefig.dpi"] = 300
plt.rcParams["axes.edgecolor"] = "#CBD5E1"
plt.rcParams["axes.linewidth"] = 0.8
plt.rcParams["grid.color"] = "#E2E8F0"
plt.rcParams["grid.linestyle"] = "--"
plt.rcParams["grid.alpha"] = 0.7

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
METRICS_DIR = BASE_DIR / "outputs" / "metrics"
FIG_DIR = BASE_DIR / "outputs" / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

# 统一现代学术色板
PALETTE = {
    "navy": "#1E3A5F",
    "teal": "#0D9488",
    "coral": "#E05A47",
    "amber": "#D97706",
    "slate": "#64748B",
    "sky": "#0284C7",
    "purple": "#7C3AED",
    "green": "#15803D",
    "bg_light": "#F8FAFC",
}

ZONE_COLORS = {
    "城区": "#E05A47",
    "城郊过渡": "#D97706",
    "远郊城镇": "#0284C7",
    "北部对照": "#0D9488",
}

FEAT_CN = {
    "log_PM25": "当日 ln(PM2.5)",
    "PM25_diff_1d": "日环比浓度变化",
    "NO2": "二氧化氮 (NO₂)",
    "CO": "一氧化碳 (CO)",
    "SO2": "二氧化硫 (SO₂)",
    "O3": "臭氧 (O₃)",
    "RH": "相对湿度 (RH)",
    "WSPM": "平均风速 (WSPM)",
    "wind_v": "南北风分量 (v)",
    "wind_u": "东西风分量 (u)",
    "calm_ratio": "静风小时占比",
    "TEMP": "日均气温 (TEMP)",
    "TEMP_range": "气温日较差",
    "PRES": "海平面气压 (PRES)",
    "PRES_change_1d": "24h 气压变化",
    "log_rain": "对数降水量",
    "heating_season": "集中供暖季",
    "time_year": "长期时间趋势(年)",
    "DEWP": "露点温度 (DEWP)",
    "sin_doy": "季节正弦项",
    "cos_doy": "季节余弦项",
    "sin_2doy": "半年正弦项",
    "cos_2doy": "半年余弦项",
    "is_weekend": "周末效应",
}


def load_all_data():
    df = pd.read_csv(DATA_DIR / "beijing_daily_modeling.csv", parse_dates=["date"])
    meta = pd.read_csv(DATA_DIR / "stations_metadata.csv")
    df = df.merge(meta[["station", "station_cn", "zone_cn", "lat", "lon", "ring_dist_km"]], on="station", how="left")
    with open(METRICS_DIR / "01_data_prep_summary.json", encoding="utf-8") as f:
        s1 = json.load(f)
    with open(METRICS_DIR / "02_eda_summary.json", encoding="utf-8") as f:
        s2 = json.load(f)
    with open(METRICS_DIR / "03_regression_summary.json", encoding="utf-8") as f:
        s3 = json.load(f)
    with open(METRICS_DIR / "04_classification_summary.json", encoding="utf-8") as f:
        s4 = json.load(f)
    return df, meta, s1, s2, s3, s4


def fig01_spatial_temporal_eda(df, s2):
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.2), gridspec_kw={"width_ratios": [1.25, 1.0]})

    # (a) 12 站点空间异质性箱线与均值图
    st_stats = pd.read_csv(METRICS_DIR / "station_descriptive_stats.csv")
    order_cn = st_stats["station_cn"].tolist()
    zone_map = dict(zip(st_stats["station_cn"], st_stats["zone_cn"]))
    box_colors = [ZONE_COLORS[zone_map[s]] for s in order_cn]

    ax = axes[0]
    data_list = [df.loc[df["station_cn"] == s, "PM25"].values for s in order_cn]
    bp = ax.boxplot(
        data_list, vert=False, patch_artist=True, showfliers=False,
        widths=0.58, medianprops=dict(color="white", linewidth=1.6),
        whiskerprops=dict(color="#64748B", linewidth=1.0),
        capprops=dict(color="#64748B", linewidth=1.0),
    )
    for patch, color in zip(bp["boxes"], box_colors):
        patch.set_facecolor(color)
        patch.set_alpha(0.78)
        patch.set_edgecolor("#1E293B")
    means = st_stats["pm25_mean"].values
    ax.scatter(means, np.arange(1, len(order_cn) + 1), color="#0F172A", s=26, zorder=5, label="站点均值")
    ax.axvline(df["PM25"].mean(), color=PALETTE["navy"], linestyle="--", linewidth=1.2, label=f"全市均值 ({df['PM25'].mean():.1f})")
    ax.set_yticks(np.arange(1, len(order_cn) + 1))
    ax.set_yticklabels(order_cn, fontsize=9.5)
    ax.invert_yaxis()
    ax.set_xlabel("日均 PM2.5 浓度 (μg/m³)", fontsize=10.5, fontweight="bold")
    ax.set_title(
        f"(a) 北京 12 个国控站空间异质性分布\nANOVA F = {s2['spatial_heterogeneity']['anova_log_pm25_F']:.2f}, p < 1e-45（呈现南高北低梯度）",
        fontsize=11, fontweight="bold", color=PALETTE["navy"], pad=10,
    )
    # 功能区图例
    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=c, alpha=0.8, edgecolor="#1E293B", label=z) for z, c in ZONE_COLORS.items()]
    handles.append(plt.Line2D([0], [0], marker="o", color="w", markerfacecolor="#0F172A", markersize=6, label="站点均值"))
    ax.legend(handles=handles, loc="lower right", fontsize=8.5, frameon=True, facecolor="white")
    ax.grid(axis="x")

    # (b) 月度季节循环 + 采暖季阴影
    ax2 = axes[1]
    mon = df.groupby("month", as_index=False).agg(
        mean=("PM25", "mean"),
        p25=("PM25", lambda s: np.percentile(s, 25)),
        p75=("PM25", lambda s: np.percentile(s, 75)),
        heavy=("heavy_poll", lambda s: s.mean() * 100),
    )
    ax2.axvspan(11, 12.4, color="#FEE2E2", alpha=0.55, label="集中供暖季 (11/15–3/15)")
    ax2.axvspan(0.6, 3.5, color="#FEE2E2", alpha=0.55)
    ax2.fill_between(mon["month"], mon["p25"], mon["p75"], color=PALETTE["sky"], alpha=0.22, label="四分位区间 (IQR)")
    ax2.plot(mon["month"], mon["mean"], marker="o", color=PALETTE["navy"], linewidth=2.2, label="月均 PM2.5")
    ax2_r = ax2.twinx()
    ax2_r.bar(mon["month"], mon["heavy"], width=0.42, color=PALETTE["coral"], alpha=0.35, label="重污染天数占比 (%)")
    ax2_r.set_ylabel("重污染日占比 (PM2.5 > 150, %)", fontsize=10, color=PALETTE["coral"], fontweight="bold")
    ax2_r.set_ylim(0, 38)
    ax2.set_xticks(range(1, 13))
    ax2.set_xticklabels([f"{m}月" for m in range(1, 13)], fontsize=9)
    ax2.set_ylabel("日均 PM2.5 浓度 (μg/m³)", fontsize=10.5, fontweight="bold", color=PALETTE["navy"])
    ax2.set_title(
        f"(b) 月度污染周期与集中供暖效应\n采暖季均值 {s2['regime_tests']['heating_mean']} vs 非采暖季 {s2['regime_tests']['non_heating_mean']} (+{s2['regime_tests']['heating_diff_pct']}%)",
        fontsize=11, fontweight="bold", color=PALETTE["navy"], pad=10,
    )
    l1, lb1 = ax2.get_legend_handles_labels()
    l2, lb2 = ax2_r.get_legend_handles_labels()
    ax2.legend(l1 + l2, lb1 + lb2, loc="upper center", fontsize=8.3, frameon=True, facecolor="white", ncol=2)
    ax2.grid(axis="y")

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig01_spatial_temporal_eda.png", bbox_inches="tight")
    plt.close()


def fig02_missing_vif_corr(s2):
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.2), gridspec_kw={"width_ratios": [1.0, 1.15]})

    # (a) VIF 共线性诊断对比
    ax = axes[0]
    vif_before = s2["vif_with_dewp"]
    vif_after = s2["vif_selected"]
    keys = ["DEWP", "TEMP", "RH", "WSPM", "PRES", "calm_ratio", "wind_u", "wind_v", "TEMP_range", "log_rain", "time_year"]
    labels = [FEAT_CN.get(k, k) for k in keys]
    y_pos = np.arange(len(keys))
    v_b = [vif_before.get(k, 0) for k in keys]
    v_a = [vif_after.get(k, 0) for k in keys]

    ax.barh(y_pos - 0.18, v_b, height=0.35, color=PALETTE["coral"], alpha=0.82, label="原始气象变量集 (含 DEWP)")
    ax.barh(y_pos + 0.18, v_a, height=0.35, color=PALETTE["teal"], alpha=0.88, label="剔除露点 DEWP 后")
    ax.axvline(10.0, color="#DC2626", linestyle="--", linewidth=1.3, label="共线性警戒线 (VIF = 10)")
    ax.set_xscale("log")
    ax.set_xlim(0.8, 260)
    for i, (vb, va) in enumerate(zip(v_b, v_a)):
        if vb > 0:
            ax.text(vb * 1.08, i - 0.18, f"{vb:.1f}", va="center", fontsize=8, color=PALETTE["coral"])
        if va > 0:
            ax.text(va * 1.08, i + 0.18, f"{va:.1f}", va="center", fontsize=8, color=PALETTE["teal"], fontweight="bold")
        else:
            ax.text(1.0, i + 0.18, "已剔除", va="center", fontsize=8, color="#64748B", style="italic")
    ax.set_yticks(y_pos)
    ax.set_yticklabels(labels, fontsize=9.2)
    ax.invert_yaxis()
    ax.set_xlabel("方差膨胀因子 VIF（对数坐标）", fontsize=10, fontweight="bold")
    ax.set_title("(a) 多重共线性 VIF 诊断与特征治理\n剔除露点 DEWP 后最大 VIF 由 127.1 降至 7.15", fontsize=11, fontweight="bold", color=PALETTE["navy"], pad=10)
    ax.legend(loc="lower right", fontsize=8.5, frameon=True, facecolor="white")
    ax.grid(axis="x")

    # (b) Spearman 相关系数热力图
    ax2 = axes[1]
    corr = pd.read_csv(METRICS_DIR / "spearman_corr_matrix.csv", index_col=0)
    sub_cols = ["PM25", "PM10", "NO2", "SO2", "CO", "O3", "RH", "WSPM", "calm_ratio", "wind_v", "wind_u", "TEMP", "PRES"]
    sub = corr.loc[sub_cols, sub_cols]
    cn_map = {
        "PM25": "PM2.5", "PM10": "PM10", "NO2": "NO₂", "SO2": "SO₂", "CO": "CO", "O3": "O₃",
        "RH": "湿度RH", "WSPM": "风速", "calm_ratio": "静风比", "wind_v": "南风v", "wind_u": "西风u", "TEMP": "气温", "PRES": "气压",
    }
    sub.index = [cn_map[c] for c in sub_cols]
    sub.columns = [cn_map[c] for c in sub_cols]
    mask = np.triu(np.ones_like(sub, dtype=bool), k=1)
    sns.heatmap(
        sub, mask=mask, annot=True, fmt=".2f", cmap="RdBu_r", center=0, vmin=-1, vmax=1,
        annot_kws={"size": 7.5}, linewidths=0.4, cbar_kws={"shrink": 0.85, "label": "Spearman ρ"}, ax=ax2
    )
    ax2.set_title("(b) 污染物与气象因子 Spearman 秩相关矩阵\n高湿 (+0.47)、静风 (+0.41)、南风 (+0.35) 显著推高 PM2.5", fontsize=11, fontweight="bold", color=PALETTE["navy"], pad=10)

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig02_missing_vif_corr.png", bbox_inches="tight")
    plt.close()


def fig03_ols_assumption_diagnostics(df, s1, s2, s3):
    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.6))

    # (a) 偏度对比：原始 PM2.5 vs log1p(PM2.5)
    ax = axes[0]
    ax.hist(df["PM25"], bins=45, density=True, color=PALETTE["coral"], alpha=0.55, edgecolor="white", label=f"原始 PM2.5 (偏度={s1['outlier_summary']['skewness_raw_PM25']:.2f})")
    ax.axvline(150, color="#DC2626", linestyle="--", linewidth=1.2, label="重污染阈值 (150)")
    ax.set_xlabel("日均 PM2.5 (μg/m³)", fontsize=9.5, fontweight="bold")
    ax.set_ylabel("概率密度", fontsize=9.5, fontweight="bold")
    ax.set_title("(a) 原始 PM2.5 强右偏厚尾分布\n对数变换后偏度降至 -0.26", fontsize=10.5, fontweight="bold", color=PALETTE["navy"])
    ax.legend(fontsize=8.2, loc="upper right")
    ax.grid(alpha=0.5)
    # 嵌入小图展示 log_PM25 近似正态
    inset = ax.inset_axes([0.45, 0.36, 0.50, 0.38])
    inset.hist(df["log_PM25"], bins=30, density=True, color=PALETTE["teal"], alpha=0.75, edgecolor="white")
    inset.set_title("ln(1+PM2.5)", fontsize=8, color=PALETTE["navy"])
    inset.tick_params(labelsize=7)

    # (b) 时间自相关 ACF 诊断（OLS 残差 vs AR(1) 校正后）
    ax2 = axes[1]
    lags = np.arange(1, 8)
    raw_acf = s2["temporal_autocorrelation"]["city_log_pm25_acf_lag1_to_7"]
    ols_acf1 = s3["ols_diagnostics"]["Residual_ACF1_mean_station"]
    ar1_acf1 = s3["lmm_diagnostics"]["AR1_post_ACF1"]
    # 构造 OLS 残差理论衰减曲线与 AR(1) 校正后的残差对照
    # 直接现场重算一次训练集全市 OLS 残差 ACF 以便精确绘制 1~7 阶
    import statsmodels.formula.api as smf
    tr = df[df["split"] == "train"].dropna(subset=["PRES_change_1d"]).copy()
    m = smf.ols("log_PM25 ~ time_year + sin_doy + cos_doy + heating_season + TEMP + PRES + RH + WSPM + wind_u + wind_v + calm_ratio + log_rain + C(station)", data=tr).fit()
    tr["r"] = m.resid.values
    city_r = tr.groupby("date")["r"].mean().sort_index().values
    ols_acf_vals = acf(city_r, nlags=7, fft=True)[1:8]
    rho = s3["lmm_diagnostics"]["AR1_rho_hat"]
    ar1_r = city_r[1:] - rho * city_r[:-1]
    ar1_acf_vals = acf(ar1_r, nlags=7, fft=True)[1:8]

    w = 0.34
    ax2.bar(lags - w / 2, ols_acf_vals, width=w, color=PALETTE["coral"], alpha=0.85, label=f"OLS 残差 (DW={s3['ols_diagnostics']['Durbin_Watson_mean_station']:.2f})")
    ax2.bar(lags + w / 2, ar1_acf_vals, width=w, color=PALETTE["teal"], alpha=0.88, label=f"LMM+AR(1) 残差 (DW={s3['lmm_diagnostics']['AR1_post_DW']:.2f})")
    ci_bound = 1.96 / np.sqrt(len(city_r))
    ax2.axhline(ci_bound, color="#64748B", linestyle="--", linewidth=1.0, label="95% 白噪声边界")
    ax2.axhline(-ci_bound, color="#64748B", linestyle="--", linewidth=1.0)
    ax2.axhline(0, color="#1E293B", linewidth=0.7)
    ax2.set_xticks(lags)
    ax2.set_xlabel("滞后阶数 (天)", fontsize=9.5, fontweight="bold")
    ax2.set_ylabel("残差自相关系数 ACF", fontsize=9.5, fontweight="bold")
    ax2.set_title("(b) 残差时间自相关检验与 AR(1) 纠偏\nOLS 残差存在显著正自相关，AR(1) 后回归白噪声", fontsize=10.5, fontweight="bold", color=PALETTE["navy"])
    ax2.legend(fontsize=8.0, loc="upper right")
    ax2.grid(axis="y")

    # (c) 忽略自相关导致的标准误低估对比
    ax3 = axes[2]
    coef_df = pd.read_csv(METRICS_DIR / "lmm_ar1_coef_comparison.csv")
    focus_feats = ["time_year", "heating_season", "RH", "WSPM", "wind_v", "PRES", "TEMP", "calm_ratio"]
    sub_c = coef_df[coef_df["feature"].isin(focus_feats)].copy()
    sub_c["cn"] = sub_c["feature"].map(FEAT_CN)
    sub_c = sub_c.sort_values("se_inflation_ratio", ascending=True)
    y_p = np.arange(len(sub_c))
    ax3.barh(y_p, sub_c["se_inflation_ratio"], color=PALETTE["navy"], alpha=0.85, height=0.58)
    ax3.axvline(1.0, color="#DC2626", linestyle="--", linewidth=1.2)
    for i, val in enumerate(sub_c["se_inflation_ratio"].values):
        ax3.text(val + 0.03, i, f"{val:.2f}×", va="center", fontsize=8.5, fontweight="bold", color=PALETTE["navy"])
    ax3.set_yticks(y_p)
    ax3.set_yticklabels(sub_c["cn"], fontsize=8.8)
    ax3.set_xlim(0.7, max(sub_c["se_inflation_ratio"]) + 0.35)
    ax3.set_xlabel("AR(1) 校正后标准误 / 普通 LMM 标准误", fontsize=9.2, fontweight="bold")
    ax3.set_title(
        f"(c) 忽略时序自相关导致的参数标准误低估\nAR(1) 校正后平均 SE 扩大 {s3['lmm_diagnostics']['mean_SE_inflation_ratio']:.2f} 倍",
        fontsize=10.5, fontweight="bold", color=PALETTE["navy"],
    )
    ax3.grid(axis="x")

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig03_ols_assumption_diagnostics.png", bbox_inches="tight")
    plt.close()


def fig04_regression_benchmark(s3):
    reg_df = pd.read_csv(METRICS_DIR / "regression_model_comparison.csv")
    cv_df = pd.read_csv(METRICS_DIR / "regression_rolling_cv.csv")

    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.0), gridspec_kw={"width_ratios": [1.3, 1.0]})

    tier_color = {"课程基准": PALETTE["slate"], "进阶统计模型": PALETTE["teal"], "非参数黑盒对照": PALETTE["amber"]}
    ax = axes[0]
    y_p = np.arange(len(reg_df))
    colors = [tier_color[t] for t in reg_df["tier"]]
    bars = ax.barh(y_p, reg_df["R2_log"], color=colors, height=0.6, alpha=0.9, edgecolor="#1E293B", linewidth=0.6)
    for i, r in reg_df.iterrows():
        ax.text(r["R2_log"] + 0.008, i, f"R²={r['R2_log']:.3f} | MAE={r['MAE_orig']:.1f} μg/m³", va="center", fontsize=8.5, fontweight="bold", color="#0F172A")
    ax.set_yticks(y_p)
    ax.set_yticklabels(reg_df["model"], fontsize=9.5)
    ax.invert_yaxis()
    ax.set_xlim(0, reg_df["R2_log"].max() + 0.22)
    ax.set_xlabel("测试集对数空间判定系数 R² (2016.03–2017.02)", fontsize=10, fontweight="bold")
    ax.set_title("(a) 三层回归模型基准对照（气象归因任务）\nGAM 非线性样条+风场张量积显著超越线性基准", fontsize=11, fontweight="bold", color=PALETTE["navy"], pad=10)
    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=c, edgecolor="#1E293B", label=k) for k, c in tier_color.items()]
    ax.legend(handles=handles, loc="lower right", fontsize=8.5, frameon=True, facecolor="white")
    ax.grid(axis="x")

    # (b) 3 折滚动时间窗 CV 稳定性
    ax2 = axes[1]
    x = np.arange(len(cv_df))
    w = 0.25
    ax2.bar(x - w, cv_df["OLS_R2_log"], width=w, color=PALETTE["slate"], alpha=0.85, label="OLS (线性基准)")
    ax2.bar(x, cv_df["GAM_R2_log"], width=w, color=PALETTE["teal"], alpha=0.9, label="GAM (进阶统计)")
    ax2.bar(x + w, cv_df["HGBR_R2_log"], width=w, color=PALETTE["amber"], alpha=0.85, label="HistGB (黑盒对照)")
    for i in range(len(cv_df)):
        ax2.text(i - w, cv_df.loc[i, "OLS_R2_log"] + 0.01, f"{cv_df.loc[i, 'OLS_R2_log']:.3f}", ha="center", fontsize=8)
        ax2.text(i, cv_df.loc[i, "GAM_R2_log"] + 0.01, f"{cv_df.loc[i, 'GAM_R2_log']:.3f}", ha="center", fontsize=8, fontweight="bold", color=PALETTE["teal"])
        ax2.text(i + w, cv_df.loc[i, "HGBR_R2_log"] + 0.01, f"{cv_df.loc[i, 'HGBR_R2_log']:.3f}", ha="center", fontsize=8)
    ax2.set_xticks(x)
    ax2.set_xticklabels(["Fold 1\n(验证 14–15)", "Fold 2\n(验证 15–16)", "Fold 3\n(验证 16–17)"], fontsize=9.2)
    ax2.set_ylim(0, max(cv_df["HGBR_R2_log"].max(), cv_df["GAM_R2_log"].max()) + 0.12)
    ax2.set_ylabel("验证集对数空间 R²", fontsize=10, fontweight="bold")
    ax2.set_title("(b) 严格滚动时间窗交叉验证稳定性\nGAM 在全部 3 个独立年度均稳定优于 OLS", fontsize=11, fontweight="bold", color=PALETTE["navy"], pad=10)
    ax2.legend(loc="upper right", fontsize=8.5, frameon=True, facecolor="white")
    ax2.grid(axis="y")

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig04_regression_benchmark.png", bbox_inches="tight")
    plt.close()


def fig05_gam_nonlinear_wind(s3):
    curves = s3["gam_smooth_curves"]
    surf = s3["wind_tensor_surface"]

    fig, axes = plt.subplots(2, 2, figsize=(13.2, 9.2))
    panels = [
        ("RH", "相对湿度 RH (%)", "(a) 相对湿度非线性吸湿增长效应（>60% 急剧抬升）", PALETTE["coral"]),
        ("WSPM", "日均风速 WSPM (m/s)", "(b) 风速非线性扩散稀释效应（<1.5 m/s 静稳高危）", PALETTE["teal"]),
        ("TEMP", "日均气温 TEMP (°C)", "(c) 气温非线性效应（冬季逆温与夏季二次生成双峰）", PALETTE["sky"]),
    ]
    for ax, (key, xlabel, title, col) in zip([axes[0, 0], axes[0, 1], axes[1, 0]], panels):
        c = curves[key]
        x = np.array(c["x"])
        eff = np.array(c["effect_log"])
        lo = np.array(c["ci_low_log"])
        hi = np.array(c["ci_high_log"])
        ax.fill_between(x, lo, hi, color=col, alpha=0.22, label="95% 置信带")
        ax.plot(x, eff, color=col, linewidth=2.4, label="GAM 偏依赖样条 s(x)")
        ax.axhline(0, color="#64748B", linestyle="--", linewidth=1.0)
        ax.set_xlabel(xlabel, fontsize=10, fontweight="bold")
        ax.set_ylabel("对 ln(1+PM2.5) 的偏效应", fontsize=10, fontweight="bold")
        ax.set_title(title, fontsize=10.5, fontweight="bold", color=PALETTE["navy"])
        ax.legend(fontsize=8.5, loc="best")
        ax.grid(True)

    # (d) 2D 风场张量积曲面 (wind_u × wind_v)
    ax4 = axes[1, 1]
    u = np.array(surf["u_grid"])
    v = np.array(surf["v_grid"])
    z = np.array(surf["pm25_grid"])
    cf = ax4.contourf(u, v, z, levels=16, cmap="YlOrRd")
    cs = ax4.contour(u, v, z, levels=[40, 75, 115, 150], colors="#1E293B", linewidths=0.9, linestyles="--")
    ax4.clabel(cs, inline=True, fontsize=8, fmt="%.0f")
    ax4.axhline(0, color="white", linewidth=0.9, linestyle=":")
    ax4.axvline(0, color="white", linewidth=0.9, linestyle=":")
    cb = plt.colorbar(cf, ax=ax4, shrink=0.92)
    cb.set_label("条件期望 PM2.5 (μg/m³)", fontsize=9.5, fontweight="bold")
    ax4.annotate("西北强风区\n(清洁清除)", xy=(u.max() * 0.55, v.min() * 0.65), color="#0F172A", fontsize=9, fontweight="bold",
                 bbox=dict(boxstyle="round,pad=0.25", fc="white", alpha=0.82))
    ax4.annotate("弱风/偏南风输送区\n(华北平原汇聚高污染)", xy=(u.min() * 0.55, v.max() * 0.55), color="#7F1D1D", fontsize=9, fontweight="bold",
                 bbox=dict(boxstyle="round,pad=0.25", fc="white", alpha=0.85))
    ax4.set_xlabel("东西风矢量 u (m/s, 正=西风)", fontsize=10, fontweight="bold")
    ax4.set_ylabel("南北风矢量 v (m/s, 正=南风输送 / 负=北风清除)", fontsize=10, fontweight="bold")
    ax4.set_title("(d) “风向 × 风速”二维张量积平滑曲面 te(u, v)", fontsize=10.5, fontweight="bold", color=PALETTE["navy"])

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig05_gam_nonlinear_wind.png", bbox_inches="tight")
    plt.close()


def fig06_lmm_random_effects(s3):
    re_df = pd.read_csv(METRICS_DIR / "lmm_station_random_effects.csv").sort_values("random_intercept", ascending=False).reset_index(drop=True)

    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.2), gridspec_kw={"width_ratios": [1.15, 1.0]})

    # (a) 站点 BLUP 随机截距森林图
    ax = axes[0]
    y_p = np.arange(len(re_df))
    for i, r in re_df.iterrows():
        c = ZONE_COLORS[r["zone_cn"]]
        ax.errorbar(
            r["pct_effect_vs_avg"], i,
            xerr=[[(np.exp(r["random_intercept"]) - np.exp(r["ci_low"])) * 100], [(np.exp(r["ci_high"]) - np.exp(r["random_intercept"])) * 100]],
            fmt="o", color=c, ecolor=c, elinewidth=2.0, capsize=3.5, markersize=7,
        )
        offset = 1.6 if r["pct_effect_vs_avg"] >= 0 else -1.6
        ha = "left" if r["pct_effect_vs_avg"] >= 0 else "right"
        ax.text(r["pct_effect_vs_avg"] + offset, i, f"{r['pct_effect_vs_avg']:+.1f}%", va="center", ha=ha, fontsize=8.5, fontweight="bold", color=c)
    ax.axvline(0, color="#1E293B", linestyle="--", linewidth=1.2)
    ax.set_yticks(y_p)
    ax.set_yticklabels([f"{r['station_cn']} ({r['zone_cn']})" for _, r in re_df.iterrows()], fontsize=9.2)
    ax.invert_yaxis()
    ax.set_xlim(re_df["pct_effect_vs_avg"].min() - 10, re_df["pct_effect_vs_avg"].max() + 10)
    ax.set_xlabel("控制气象后相对全市均值的本底浓度偏离 (%)", fontsize=10, fontweight="bold")
    ax.set_title(
        f"(a) LMM 12 站点 BLUP 随机截距及 95% 置信区间\nLRT χ² = {s3['lmm_diagnostics']['LRT_random_intercept_stat']:.1f} (p < 1e-10), 条件 ICC = {s3['lmm_diagnostics']['conditional_ICC']*100:.2f}%",
        fontsize=10.8, fontweight="bold", color=PALETTE["navy"], pad=10,
    )
    ax.grid(axis="x")

    # (b) 北京市 12 站点空间地理分布散点图（按随机截距着色）
    ax2 = axes[1]
    sc = ax2.scatter(
        re_df["lon"], re_df["lat"],
        c=re_df["pct_effect_vs_avg"], cmap="RdYlBu_r",
        s=220, edgecolor="#0F172A", linewidth=1.1, zorder=5,
        vmin=-25, vmax=20,
    )
    for _, r in re_df.iterrows():
        dx, dy = 0.012, 0.008
        if r["station"] in ["Guanyuan", "Wanshouxigong"]:
            dx, dy = -0.055, -0.022
        elif r["station"] == "Tiantan":
            dx, dy = 0.012, -0.022
        elif r["station"] == "Dongsi":
            dx, dy = 0.015, 0.002
        elif r["station"] == "Changping":
            dx, dy = -0.052, -0.018
        ax2.annotate(
            f"{r['station_cn']}\n({r['pct_effect_vs_avg']:+.1f}%)",
            xy=(r["lon"], r["lat"]), xytext=(r["lon"] + dx, r["lat"] + dy),
            fontsize=8.2, fontweight="bold", color="#0F172A",
            arrowprops=dict(arrowstyle="-", color="#94A3B8", lw=0.7),
        )
    cb = plt.colorbar(sc, ax=ax2, shrink=0.9)
    cb.set_label("空间随机效应偏离 (%)", fontsize=9.5, fontweight="bold")
    ax2.set_xlim(116.10, 116.78)
    ax2.set_ylim(39.81, 40.40)
    ax2.set_xlabel("经度 (°E)", fontsize=10, fontweight="bold")
    ax2.set_ylabel("纬度 (°N)", fontsize=10, fontweight="bold")
    ax2.set_title("(b) 北京 12 国控站地理空间效应分布\n北部山区清洁背景 (-20%) vs 南部中心城区 (+10%)", fontsize=10.8, fontweight="bold", color=PALETTE["navy"], pad=10)
    ax2.grid(True)

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig06_lmm_random_effects.png", bbox_inches="tight")
    plt.close()


def fig07_meteorological_normalisation(s3):
    mon = pd.read_csv(METRICS_DIR / "meteorological_normalisation_monthly.csv")
    ann = pd.read_csv(METRICS_DIR / "annual_weather_emission_decomposition.csv")

    fig, axes = plt.subplots(1, 2, figsize=(14.2, 5.4), gridspec_kw={"width_ratios": [1.38, 1.0]})

    # (a) 月度原始观测 vs 气象归一化真实减排趋势
    ax = axes[0]
    x = np.arange(len(mon))
    ax.plot(x, mon["pm25_obs"], color="#94A3B8", linewidth=1.4, marker="o", markersize=3.2, alpha=0.85, label="原始观测月均 PM2.5")
    ax.plot(x, mon["pm25_gam_norm"], color=PALETTE["navy"], linewidth=2.6, label="GAM 气象归一化趋势（剥离天气与季节）")
    ax.plot(x, mon["rf_norm_pm25"], color=PALETTE["teal"], linewidth=2.0, linestyle="--", label="RF 气象归一化趋势（Grange 2018 对照）")

    # 标注 Theil-Sen 斜率与 Mann-Kendall 检验结果
    tr_obs = s3["meteorological_normalisation_trends"]["observed"]
    tr_gam = s3["meteorological_normalisation_trends"]["gam_normalised"]
    tr_rf = s3["meteorological_normalisation_trends"]["rf_normalised"]
    info_txt = (
        f"Theil-Sen 稳健年均斜率 (Mann-Kendall 检验):\n"
        f"• 原始观测: {tr_obs['theil_sen_slope_ug_per_yr']:+.2f} μg/m³/年 (p={tr_obs['mann_kendall']['p_value']:.3f})\n"
        f"• GAM 归一化: {tr_gam['theil_sen_slope_ug_per_yr']:+.2f} μg/m³/年 (p={tr_gam['mann_kendall']['p_value']:.2e})\n"
        f"• RF  归一化: {tr_rf['theil_sen_slope_ug_per_yr']:+.2f} μg/m³/年 (p={tr_rf['mann_kendall']['p_value']:.2e})"
    )
    ax.text(
        0.02, 0.97, info_txt, transform=ax.transAxes, va="top", ha="left",
        fontsize=8.4, bbox=dict(boxstyle="round,pad=0.45", fc="white", ec=PALETTE["navy"], alpha=0.92),
    )
    tick_idx = np.arange(0, len(mon), 6)
    ax.set_xticks(tick_idx)
    ax.set_xticklabels(mon.loc[tick_idx, "ym"], rotation=25, fontsize=8.8)
    ax.set_ylabel("全市平均 PM2.5 浓度 (μg/m³)", fontsize=10.5, fontweight="bold")
    ax.set_title("(a) “气象归一化”剥离天气噪声后的真实人为减排轨迹 (2013.03–2017.02)", fontsize=11, fontweight="bold", color=PALETTE["navy"], pad=10)
    ax.legend(loc="lower left", fontsize=8.4, frameon=True, facecolor="white")
    ax.grid(True)

    # (b) 相对 2013-2014 基准年的年度变化归因分解
    ax2 = axes[1]
    sub_a = ann.iloc[1:].reset_index(drop=True)
    xa = np.arange(len(sub_a))
    w = 0.26
    ax2.bar(xa - w, sub_a["total_change_vs_Y1"], width=w, color=PALETTE["navy"], alpha=0.88, label="观测总变化 (相对 13–14)")
    ax2.bar(xa, sub_a["emission_change_vs_Y1"], width=w, color=PALETTE["teal"], alpha=0.9, label="真实人为减排贡献")
    ax2.bar(xa + w, sub_a["weather_change_vs_Y1"], width=w, color=PALETTE["coral"], alpha=0.85, label="气象异常扰动贡献")
    ax2.axhline(0, color="#0F172A", linewidth=1.0)
    for i, r in sub_a.iterrows():
        for dx, col_name, txt_c in [(-w, "total_change_vs_Y1", PALETTE["navy"]), (0, "emission_change_vs_Y1", PALETTE["teal"]), (w, "weather_change_vs_Y1", PALETTE["coral"])]:
            val = r[col_name]
            va = "bottom" if val >= 0 else "top"
            off = 0.5 if val >= 0 else -0.6
            ax2.text(i + dx, val + off, f"{val:+.1f}", ha="center", va=va, fontsize=8.2, fontweight="bold", color=txt_c)
    ax2.set_xticks(xa)
    ax2.set_xticklabels([f"{y}\n(观测 {o:.1f})" for y, o in zip(sub_a["obs_year"], sub_a["pm25_obs"])], fontsize=9)
    ax2.set_ylabel("相对 2013–2014 基准年的变化量 (μg/m³)", fontsize=10, fontweight="bold")
    ax2.set_title("(b) 空气质量改善归因分解：人为减排 vs 气象扰动\n揭示 2016–2017 不利静稳气象掩盖了部分真实减排", fontsize=11, fontweight="bold", color=PALETTE["navy"], pad=10)
    ax2.legend(loc="lower left", fontsize=8.4, frameon=True, facecolor="white")
    ax2.grid(axis="y")

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig07_meteorological_normalisation.png", bbox_inches="tight")
    plt.close()


def fig08_binary_classification_eval(s4):
    curves = s4["curves"]
    bin_df = pd.read_csv(METRICS_DIR / "binary_classification_comparison.csv")
    auc_map = {
        "Logistic": bin_df.loc[bin_df["model"].str.contains("二元 Logistic"), "ROC_AUC"].iloc[0],
        "LDA": bin_df.loc[bin_df["model"].str.contains("LDA"), "ROC_AUC"].iloc[0],
        "QDA": bin_df.loc[bin_df["model"].str.contains("QDA"), "ROC_AUC"].iloc[0],
        "GAM-Logit": bin_df.loc[bin_df["model"].str.contains("GAM-Logit"), "ROC_AUC"].iloc[0],
        "RandomForest": bin_df.loc[bin_df["model"].str.contains("Random Forest"), "ROC_AUC"].iloc[0],
        "HistGB": bin_df.loc[bin_df["model"].str.contains("HistGradient"), "ROC_AUC"].iloc[0],
    }
    pr_map = {
        "Logistic": bin_df.loc[bin_df["model"].str.contains("二元 Logistic"), "PR_AUC"].iloc[0],
        "LDA": bin_df.loc[bin_df["model"].str.contains("LDA"), "PR_AUC"].iloc[0],
        "QDA": bin_df.loc[bin_df["model"].str.contains("QDA"), "PR_AUC"].iloc[0],
        "GAM-Logit": bin_df.loc[bin_df["model"].str.contains("GAM-Logit"), "PR_AUC"].iloc[0],
        "RandomForest": bin_df.loc[bin_df["model"].str.contains("Random Forest"), "PR_AUC"].iloc[0],
        "HistGB": bin_df.loc[bin_df["model"].str.contains("HistGradient"), "PR_AUC"].iloc[0],
    }
    brier_map = {
        "Logistic": bin_df.loc[bin_df["model"].str.contains("二元 Logistic"), "Brier"].iloc[0],
        "LDA": bin_df.loc[bin_df["model"].str.contains("LDA"), "Brier"].iloc[0],
        "GAM-Logit": bin_df.loc[bin_df["model"].str.contains("GAM-Logit"), "Brier"].iloc[0],
        "HistGB": bin_df.loc[bin_df["model"].str.contains("HistGradient"), "Brier"].iloc[0],
    }

    styles = {
        "Logistic": (PALETTE["slate"], "--", 1.7),
        "LDA": (PALETTE["sky"], ":", 1.7),
        "QDA": (PALETTE["purple"], "-.", 1.5),
        "GAM-Logit": (PALETTE["coral"], "-", 2.6),
        "RandomForest": (PALETTE["teal"], "--", 1.8),
        "HistGB": (PALETTE["navy"], "-", 2.1),
    }

    fig, axes = plt.subplots(1, 3, figsize=(14.5, 4.6))

    # (a) ROC 曲线
    ax = axes[0]
    for k in ["GAM-Logit", "HistGB", "RandomForest", "Logistic", "LDA", "QDA"]:
        c, ls, lw = styles[k]
        ax.plot(curves["roc"][k]["fpr"], curves["roc"][k]["tpr"], color=c, linestyle=ls, linewidth=lw, label=f"{k} (AUC={auc_map[k]:.3f})")
    ax.plot([0, 1], [0, 1], color="#CBD5E1", linestyle="--", linewidth=1.0)
    ax.set_xlabel("假阳性率 (FPR)", fontsize=9.8, fontweight="bold")
    ax.set_ylabel("真阳性率 / 召回率 (TPR)", fontsize=9.8, fontweight="bold")
    ax.set_title("(a) 次日重污染预警 ROC 曲线", fontsize=10.8, fontweight="bold", color=PALETTE["navy"])
    ax.legend(loc="lower right", fontsize=8.0, frameon=True, facecolor="white")
    ax.grid(True)

    # (b) PR 曲线
    ax2 = axes[1]
    for k in ["GAM-Logit", "HistGB", "RandomForest", "Logistic", "LDA"]:
        c, ls, lw = styles[k]
        ax2.plot(curves["pr"][k]["recall"], curves["pr"][k]["precision"], color=c, linestyle=ls, linewidth=lw, label=f"{k} (AP={pr_map[k]:.3f})")
    ax2.axhline(s4["test_heavy_rate_pct"] / 100.0, color="#94A3B8", linestyle=":", linewidth=1.1, label=f"基线重污染率 ({s4['test_heavy_rate_pct']:.1f}%)")
    ax2.set_xlabel("召回率 (Recall)", fontsize=9.8, fontweight="bold")
    ax2.set_ylabel("精确率 (Precision)", fontsize=9.8, fontweight="bold")
    ax2.set_title("(b) 精确率–召回率曲线 (PR-AUC)", fontsize=10.8, fontweight="bold", color=PALETTE["navy"])
    ax2.legend(loc="upper right", fontsize=8.0, frameon=True, facecolor="white")
    ax2.grid(True)

    # (c) 概率校准曲线
    ax3 = axes[2]
    ax3.plot([0, 1], [0, 1], color="#1E293B", linestyle="--", linewidth=1.1, label="完美校准对角线")
    for k in ["GAM-Logit", "Logistic", "HistGB", "LDA"]:
        c, ls, lw = styles[k]
        ax3.plot(
            curves["calibration"][k]["prob_pred"], curves["calibration"][k]["prob_true"],
            marker="o", markersize=4.5, color=c, linestyle=ls, linewidth=lw,
            label=f"{k} (Brier={brier_map[k]:.4f})",
        )
    ax3.set_xlabel("预测重污染概率", fontsize=9.8, fontweight="bold")
    ax3.set_ylabel("实际观测重污染频率", fontsize=9.8, fontweight="bold")
    ax3.set_title("(c) 预测概率校准曲线 (10 分位)\nGAM-Logit 与黑盒精度相当且校准更稳健", fontsize=10.8, fontweight="bold", color=PALETTE["navy"])
    ax3.legend(loc="upper left", fontsize=8.0, frameon=True, facecolor="white")
    ax3.grid(True)

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig08_binary_classification_eval.png", bbox_inches="tight")
    plt.close()


def fig09_ordinal_brant_and_or(s4):
    or_df = pd.read_csv(METRICS_DIR / "ordinal_logit_params.csv")
    brant = s4["brant_parallel_lines_test"]
    brant_df = pd.DataFrame(brant["per_feature"])
    cm4 = np.array(s4["confusion_matrices"]["gam_multinomial_4class"])

    fig, axes = plt.subplots(1, 3, figsize=(14.8, 4.9), gridspec_kw={"width_ratios": [1.15, 1.15, 1.0]})

    # (a) 有序逻辑回归标准化比值比 OR 森林图
    ax = axes[0]
    top_or = or_df.reindex(or_df["beta"].abs().sort_values(ascending=False).index).head(10).sort_values("OR_per_SD")
    y_p = np.arange(len(top_or))
    colors = [PALETTE["coral"] if v > 1 else PALETTE["teal"] for v in top_or["OR_per_SD"]]
    for i, (_, r) in enumerate(top_or.iterrows()):
        ax.errorbar(
            r["OR_per_SD"], i,
            xerr=[[r["OR_per_SD"] - r["OR_ci_low"]], [r["OR_ci_high"] - r["OR_per_SD"]]],
            fmt="o", color=colors[i], ecolor=colors[i], elinewidth=2.0, capsize=3, markersize=6,
        )
        ax.text(r["OR_ci_high"] * 1.06, i, f"{r['OR_per_SD']:.2f}", va="center", fontsize=8.2, fontweight="bold", color=colors[i])
    ax.axvline(1.0, color="#1E293B", linestyle="--", linewidth=1.2)
    ax.set_xscale("log")
    ax.set_xlim(0.45, top_or["OR_ci_high"].max() * 1.45)
    ax.set_yticks(y_p)
    ax.set_yticklabels([FEAT_CN.get(f, f) for f in top_or["feature"]], fontsize=8.8)
    ax.set_xlabel("每升高 1 SD 的污染等级跃升比值比 OR (对数轴)", fontsize=9.2, fontweight="bold")
    ax.set_title("(a) 有序逻辑回归核心特征 OR (95% CI)\n当日浓度、高湿与南风是次日升级主驱动", fontsize=10.5, fontweight="bold", color=PALETTE["navy"])
    ax.grid(axis="x")

    # (b) Brant 平行线假设检验斜率漂移图
    ax2 = axes[1]
    show_feats = ["log_PM25", "RH", "WSPM", "wind_v", "heating_season", "TEMP", "PRES_change_1d", "CO"]
    sub_b = brant_df[brant_df["feature"].isin(show_feats)].copy()
    sub_b["cn"] = sub_b["feature"].map(FEAT_CN)
    y_b = np.arange(len(sub_b))
    ax2.scatter(sub_b["beta_ge1"], y_b, color=PALETTE["teal"], s=52, zorder=4, label="阈值≥1 (良及以上)")
    ax2.scatter(sub_b["beta_ge2"], y_b, color=PALETTE["amber"], s=52, marker="s", zorder=4, label="阈值≥2 (轻中度及以上)")
    ax2.scatter(sub_b["beta_ge3"], y_b, color=PALETTE["coral"], s=60, marker="^", zorder=4, label="阈值≥3 (重度及以上)")
    for i, (_, r) in enumerate(sub_b.iterrows()):
        mn_v, mx_v = min(r["beta_ge1"], r["beta_ge2"], r["beta_ge3"]), max(r["beta_ge1"], r["beta_ge2"], r["beta_ge3"])
        ax2.plot([mn_v, mx_v], [i, i], color="#94A3B8", linewidth=1.6, zorder=2)
    ax2.axvline(0, color="#64748B", linestyle="--", linewidth=1.0)
    ax2.set_yticks(y_b)
    ax2.set_yticklabels(sub_b["cn"], fontsize=8.8)
    ax2.invert_yaxis()
    ax2.set_xlabel("累积二元 Logit 回归斜率 β", fontsize=9.5, fontweight="bold")
    ax2.set_title(
        f"(b) Brant 平行线检验（全局 LRT={brant['global_lrt_stat']:.1f}, p<1e-30）\n{brant['n_features_violated_005']}/16 特征违背平行假设 → 升级多项 Logit",
        fontsize=10.2, fontweight="bold", color=PALETTE["navy"],
    )
    ax2.legend(loc="lower right", fontsize=7.8, frameon=True, facecolor="white")
    ax2.grid(axis="x")

    # (c) 4 级序次混淆矩阵（GAM-Multinomial）
    ax3 = axes[2]
    cm_pct = cm4 / cm4.sum(axis=1, keepdims=True) * 100.0
    labels4 = ["优\n(≤35)", "良\n(35–75)", "轻中度\n(75–150)", "重度+\n(>150)"]
    annot = np.array([[f"{cm4[i, j]}\n({cm_pct[i, j]:.1f}%)" for j in range(4)] for i in range(4)])
    sns.heatmap(cm_pct, annot=annot, fmt="", cmap="Blues", cbar=False, linewidths=0.8,
                xticklabels=labels4, yticklabels=labels4, annot_kws={"size": 8.0}, ax=ax3)
    ax3.set_xlabel("预测空气质量等级", fontsize=9.5, fontweight="bold")
    ax3.set_ylabel("实际观测等级", fontsize=9.5, fontweight="bold")
    ord_df = pd.read_csv(METRICS_DIR / "ordinal_classification_comparison.csv")
    qwk = ord_df.loc[ord_df["model"].str.contains("GAM-Multinomial"), "QWK"].iloc[0]
    acc = ord_df.loc[ord_df["model"].str.contains("GAM-Multinomial"), "Accuracy"].iloc[0]
    ax3.set_title(f"(c) GAM-Multinomial 4 级混淆矩阵\nAcc={acc*100:.1f}%, QWK={qwk:.3f} (误判集中于相邻级)", fontsize=10.2, fontweight="bold", color=PALETTE["navy"])

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig09_ordinal_brant_and_or.png", bbox_inches="tight")
    plt.close()


def fig10_cost_sensitive_dca(s4):
    dca = s4["curves"]["dca"]
    cost_df = pd.read_csv(METRICS_DIR / "cost_sensitive_thresholds.csv")

    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.0))

    # (a) DCA 决策曲线分析
    ax = axes[0]
    th = np.array(dca["thresholds"])
    ax.plot(th, dca["GAM-Logit"], color=PALETTE["coral"], linewidth=2.5, label="GAM-Logit (进阶统计)")
    ax.plot(th, dca["HistGB"], color=PALETTE["navy"], linewidth=2.0, linestyle="--", label="HistGB (黑盒对照)")
    ax.plot(th, dca["Logistic"], color=PALETTE["teal"], linewidth=1.8, linestyle="-.", label="二元 Logistic (基准)")
    ax.plot(th, dca["treat_all"], color="#94A3B8", linewidth=1.4, linestyle=":", label="全部启动应急 (Treat All)")
    ax.plot(th, dca["treat_none"], color="#1E293B", linewidth=1.2, label="均不启动应急 (Treat None)")
    ax.axvline(1.0 / 6.0, color=PALETTE["amber"], linestyle="--", linewidth=1.3, label="r=5 最优阈值 (p*=0.167)")
    ax.set_ylim(-0.02, 0.13)
    ax.set_xlim(0.02, 0.62)
    ax.set_xlabel("预警触发概率阈值 pt", fontsize=10, fontweight="bold")
    ax.set_ylabel("临床/环境决策净获益 (Net Benefit)", fontsize=10, fontweight="bold")
    ax.set_title("(a) 重污染预警决策曲线分析 (DCA)\n在 5%–55% 宽阈值区间均显著优于盲目停产或不预警", fontsize=11, fontweight="bold", color=PALETTE["navy"], pad=10)
    ax.legend(loc="upper right", fontsize=8.3, frameon=True, facecolor="white")
    ax.grid(True)

    # (b) 非对称代价敏感阈值优化
    ax2 = axes[1]
    r_vals = cost_df["cost_ratio_FN_to_FP"].values
    x = np.arange(len(r_vals))
    w = 0.36
    ax2.bar(x - w / 2, cost_df["default_05_cost"], width=w, color=PALETTE["slate"], alpha=0.82, label="默认阈值 (p=0.50) 期望社会成本")
    ax2.bar(x + w / 2, cost_df["opt_cost"], width=w, color=PALETTE["teal"], alpha=0.92, label="贝叶斯最优阈值 p*=1/(1+r) 成本")
    for i, row in cost_df.iterrows():
        ax2.text(i + w / 2, row["opt_cost"] + 0.012, f"-{row['cost_reduction_pct']:.1f}%", ha="center", fontsize=8.2, fontweight="bold", color=PALETTE["teal"])
    ax2_r = ax2.twinx()
    ax2_r.plot(x, cost_df["opt_recall"] * 100, color=PALETTE["coral"], marker="o", linewidth=2.2, label="优化后重污染召回率 (%)")
    ax2_r.axhline(cost_df.loc[0, "default_05_recall"] * 100, color=PALETTE["coral"], linestyle=":", linewidth=1.2, label=f"默认阈值召回率 ({cost_df.loc[0, 'default_05_recall']*100:.1f}%)")
    ax2_r.set_ylabel("重污染预警召回率 (%)", fontsize=10, fontweight="bold", color=PALETTE["coral"])
    ax2_r.set_ylim(25, 105)

    ax2.set_xticks(x)
    ax2.set_xticklabels([f"r={r}\n(p*={1/(1+r):.2f})" for r in r_vals], fontsize=8.8)
    ax2.set_xlabel("漏报重污染 / 误报停产 成本比 r = C_FN / C_FP", fontsize=10, fontweight="bold")
    ax2.set_ylabel("单日单位期望社会损失", fontsize=10, fontweight="bold", color=PALETTE["navy"])
    r5_row = cost_df[cost_df["cost_ratio_FN_to_FP"] == 5].iloc[0]
    ax2.set_title(
        f"(b) 非对称代价敏感阈值优化效果\nr=5 时期望社会成本降低 {r5_row['cost_reduction_pct']:.1f}%，召回率由 {r5_row['default_05_recall']*100:.1f}% 升至 {r5_row['opt_recall']*100:.1f}%",
        fontsize=10.5, fontweight="bold", color=PALETTE["navy"], pad=10,
    )
    l1, lb1 = ax2.get_legend_handles_labels()
    l2, lb2 = ax2_r.get_legend_handles_labels()
    ax2.legend(l1 + l2, lb1 + lb2, loc="upper left", fontsize=8.0, frameon=True, facecolor="white")
    ax2.grid(axis="y")

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig10_cost_sensitive_dca.png", bbox_inches="tight")
    plt.close()


def main():
    df, meta, s1, s2, s3, s4 = load_all_data()
    print("Generating 10 publication-grade figures (300 DPI)...")
    fig01_spatial_temporal_eda(df, s2)
    fig02_missing_vif_corr(s2)
    fig03_ols_assumption_diagnostics(df, s1, s2, s3)
    fig04_regression_benchmark(s3)
    fig05_gam_nonlinear_wind(s3)
    fig06_lmm_random_effects(s3)
    fig07_meteorological_normalisation(s3)
    fig08_binary_classification_eval(s4)
    fig09_ordinal_brant_and_or(s4)
    fig10_cost_sensitive_dca(s4)
    figs = sorted(FIG_DIR.glob("fig*.png"))
    print(f"Successfully generated {len(figs)} figures in {FIG_DIR}:")
    for p in figs:
        print(f"  - {p.name} ({p.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
