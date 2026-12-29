# -*- coding: utf-8 -*-
"""
05_generate_figures.py
生成 10 张 300 DPI 学术出版级中文可视化图表（同时供项目报告 Word/PDF 与答辩 PPT 使用）
"""

import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import seaborn as sns
from protocol import read_panel, valid_days


# 全局中文与学术风格配置
plt.rcParams["font.sans-serif"] = ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Source Han Sans SC", "PingFang SC", "DejaVu Sans"]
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
    "NO2": "二氧化氮 (NO2)",
    "CO": "一氧化碳 (CO)",
    "SO2": "二氧化硫 (SO2)",
    "O3": "臭氧 (O3)",
    "RH": "相对湿度 (RH)",
    "WSPM": "平均风速 (WSPM)",
    "wind_v": "南北风分量 (v)",
    "wind_u": "东西风分量 (u)",
    "calm_ratio": "静风小时占比",
    "TEMP": "日均气温 (TEMP)",
    "TEMP_range": "气温日较差",
    "PRES": "气压 (PRES)",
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
    df = valid_days(read_panel(DATA_DIR))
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
        data_list, orientation="horizontal", patch_artist=True, showfliers=False,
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
        f"(a) 各站 PM2.5 分布与均值\n有效站点日 {s2['overall']['n_obs']:,} 个",
        fontsize=11, fontweight="bold", color=PALETTE["navy"], pad=10,
    )
    # 功能区图例
    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=c, alpha=0.8, edgecolor="#1E293B", label=z) for z, c in ZONE_COLORS.items()]
    handles.append(plt.Line2D([0], [0], color=PALETTE["navy"],linestyle="--",label="全站均值"))
    handles.append(plt.Line2D([0], [0], marker="o", color="w", markerfacecolor="#0F172A", markersize=6, label="站点均值"))
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(.5,-.29), ncol=3, fontsize=8.5, frameon=False)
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
    ax2.axvspan(0.6, 3.0, color="#FEE2E2", alpha=0.55)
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
        f"(b) 月度污染周期与采暖季均值比较\n采暖季均值 {s2['regime_tests']['heating_mean']} vs 非采暖季 {s2['regime_tests']['non_heating_mean']} (+{s2['regime_tests']['heating_diff_pct']}%)",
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
    keys = sorted(vif_before, key=vif_before.get, reverse=True)[:12]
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
    ax.set_title(f"(a) 训练集设计矩阵中 VIF 较高的变量\n剔除露点后最大 VIF 由 {max(vif_before.values()):.1f} 降至 {max(vif_after.values()):.2f}", fontsize=11, fontweight="bold", color=PALETTE["navy"])
    ax.legend(loc="lower right", fontsize=8.5, frameon=True, facecolor="white")
    ax.grid(axis="x")

    # (b) Spearman 相关系数热力图
    ax2 = axes[1]
    corr = pd.read_csv(METRICS_DIR / "spearman_corr_matrix.csv", index_col=0)
    sub_cols = ["PM25", "PM10", "NO2", "SO2", "CO", "O3", "RH", "WSPM", "calm_ratio", "wind_v", "wind_u", "TEMP", "PRES"]
    sub = corr.loc[sub_cols, sub_cols]
    cn_map = {
        "PM25": "PM2.5", "PM10": "PM10", "NO2": "NO2", "SO2": "SO2", "CO": "CO", "O3": "O3",
        "RH": "湿度RH", "WSPM": "风速", "calm_ratio": "静风比", "wind_v": "南风v", "wind_u": "西风u", "TEMP": "气温", "PRES": "气压",
    }
    sub.index = [cn_map[c] for c in sub_cols]
    sub.columns = [cn_map[c] for c in sub_cols]
    mask = np.triu(np.ones_like(sub, dtype=bool), k=1)
    sns.heatmap(
        sub, mask=mask, annot=True, fmt=".2f", cmap="RdBu_r", center=0, vmin=-1, vmax=1,
        annot_kws={"size": 7.5}, linewidths=0.4, cbar_kws={"shrink": 0.85, "label": "Spearman ρ"}, ax=ax2
    )
    ax2.set_title("(b) 污染物与气象因子 Spearman 秩相关矩阵\n基于有效站点日的同期关联", fontsize=11, fontweight="bold", color=PALETTE["navy"])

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
    ax.set_title(f"(a) 有效站点日 PM2.5 分布\n对数变换后偏度为 {s1['outlier_summary']['skewness_log1p_PM25']:.2f}", fontsize=10.5, fontweight="bold", color=PALETTE["navy"])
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
    ols_acf_vals = s3["ols_diagnostics"]["station_acf"]
    ar1_acf_vals = s3["lmm_diagnostics"]["station_acf"]
    w = 0.34
    ax2.bar(lags - w / 2, ols_acf_vals, width=w, color=PALETTE["coral"], alpha=0.85, label=f"OLS 残差 (DW={s3['ols_diagnostics']['Durbin_Watson_mean_station']:.2f})")
    ax2.bar(lags + w / 2, ar1_acf_vals, width=w, color=PALETTE["teal"], alpha=0.88, label=f"LMM+AR(1) 残差 (DW={s3['lmm_diagnostics']['AR1_post_DW']:.2f})")
    ax2.axhline(0, color="#1E293B", linewidth=0.7)
    ax2.set_xticks(lags)
    ax2.set_xlabel("滞后阶数 (天)", fontsize=9.5, fontweight="bold")
    ax2.set_ylabel("残差自相关系数 ACF", fontsize=9.5, fontweight="bold")
    ax2.set_title("(b) 按日历滞后计算的站内残差自相关\n各站等权平均，跳过缺失日", fontsize=10.5, fontweight="bold", color=PALETTE["navy"])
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
        f"(c) AR(1) 校正前后模型标准误比较\nAR(1) 校正后平均 SE 扩大 {s3['lmm_diagnostics']['mean_SE_inflation_ratio']:.2f} 倍",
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
    ax.set_xlim(0, reg_df["R2_log"].max() + 0.32)
    ax.set_xlabel("测试集对数空间判定系数 R² (2016.03–2017.02)", fontsize=10, fontweight="bold")
    ax.set_title("(a) 同日估计的对数 R² 与浓度尺度 MAE\n按相同有效观测评估同日条件估计", fontsize=11, fontweight="bold", color=PALETTE["navy"], pad=10)
    handles = [plt.Rectangle((0, 0), 1, 1, facecolor=c, edgecolor="#1E293B", label=k) for k, c in tier_color.items()]
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(.5,-.29), ncol=3, fontsize=8.5, frameon=False)
    ax.grid(axis="x")

    # (b) 2 折滚动时间窗 CV 稳定性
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
    ax2.set_xticklabels(cv_df["fold"],fontsize=9.2)
    ax2.set_ylim(0, max(cv_df["HGBR_R2_log"].max(), cv_df["GAM_R2_log"].max()) + 0.12)
    ax2.set_ylabel("验证集对数空间 R²", fontsize=10, fontweight="bold")
    ax2.set_title("(b) 严格滚动时间窗交叉验证稳定性\n只在前三年内做两折扩展窗验证", fontsize=11, fontweight="bold", color=PALETTE["navy"], pad=10)
    ax2.legend(loc="lower center", bbox_to_anchor=(.5,-.29), ncol=3, fontsize=8, frameon=False)
    ax2.grid(axis="y")

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig04_regression_benchmark.png", bbox_inches="tight")
    plt.close()


def fig05_gam_nonlinear_wind(s3):
    curves = s3["gam_smooth_curves"]
    surf = s3["wind_tensor_surface"]

    fig, axes = plt.subplots(2, 2, figsize=(13.2, 9.2))
    panels = [
        ("RH", "相对湿度 RH (%)", "(a) 相对湿度与拟合浓度的关联", PALETTE["coral"]),
        ("WSPM", "日均风速 WSPM (m/s)", "(b) 风速与风场协同变化的拟合剖面", PALETTE["teal"]),
        ("TEMP", "日均气温 TEMP (°C)", "(c) 温度与拟合浓度的关联", PALETTE["sky"]),
    ]
    for ax, (key, xlabel, title, col) in zip([axes[0, 0], axes[0, 1], axes[1, 0]], panels):
        c = curves[key]
        x = np.array(c["x"])
        eff = np.array(c["effect_log"])
        lo = np.array(c["ci_low_log"])
        hi = np.array(c["ci_high_log"])
        ax.fill_between(x, lo, hi, color=col, alpha=0.22, label="模型点态 95% 区间")
        ax.plot(x, eff, color=col, linewidth=2.4, label="GAM 条件剖面")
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
    cs = ax4.contour(u, v, z, levels=5, colors="#1E293B", linewidths=0.9, linestyles="--")
    ax4.clabel(cs, inline=True, fontsize=8, fmt="%.0f")
    ax4.axhline(0, color="white", linewidth=0.9, linestyle=":")
    ax4.axvline(0, color="white", linewidth=0.9, linestyle=":")
    cb = plt.colorbar(cf, ax=ax4, shrink=0.92)
    cb.set_label("平均预测 PM2.5 (μg/m³)", fontsize=9.5, fontweight="bold")
    ax4.set_xlabel("东西风矢量 u (m/s, 正=西风)", fontsize=10, fontweight="bold")
    ax4.set_ylabel("南北风矢量 v (m/s, 正=南风 / 负=北风)", fontsize=10, fontweight="bold")
    ax4.set_title("(d) 其他变量按训练集平均的风场预测曲面", fontsize=10.5, fontweight="bold", color=PALETTE["navy"])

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
        offset = (np.exp(r["ci_high"])-1)*100+0.8 if r["pct_effect_vs_avg"] >= 0 else (np.exp(r["ci_low"])-1)*100-0.8
        ha = "left" if r["pct_effect_vs_avg"] >= 0 else "right"
        ax.text(offset, i, f"{r['pct_effect_vs_avg']:+.1f}%", va="center", ha=ha, fontsize=8.5, fontweight="bold", color=c)
    ax.axvline(0, color="#1E293B", linestyle="--", linewidth=1.2)
    ax.set_yticks(y_p)
    ax.set_yticklabels([f"{r['station_cn']} ({r['zone_cn']})" for _, r in re_df.iterrows()], fontsize=9.2)
    ax.invert_yaxis()
    ax.set_xlim(re_df["pct_effect_vs_avg"].min() - 10, re_df["pct_effect_vs_avg"].max() + 10)
    ax.set_xlabel("站点随机截距折算的相对偏离 (%)", fontsize=10, fontweight="bold")
    ax.set_title(
        f"(a) LMM 站点随机截距及模型条件区间\n条件 ICC = {s3['lmm_diagnostics']['conditional_ICC']*100:.2f}%",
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
    # 用点数标注偏移，避免城区标签与点位相互遮挡。
    offsets = {"Guanyuan":(-34,1), "Wanshouxigong":(-34,-19), "Tiantan":(25,-18),
               "Dongsi":(43,16), "Nongzhanguan":(50,-5), "Wanliu":(-29,20),
               "Aotizhongxin":(3,36), "Gucheng":(0,21), "Changping":(-26,3)}
    for _, r in re_df.iterrows():
        ax2.annotate(
            f"{r['station_cn']}\n({r['pct_effect_vs_avg']:+.1f}%)",
            xy=(r.lon,r.lat), xytext=offsets.get(r.station,(24,15)), textcoords="offset points",
            ha="center",va="center", fontsize=8.2, fontweight="bold", color="#0F172A",
            arrowprops=dict(arrowstyle="-", color="#64748B", lw=0.7,shrinkB=8),zorder=6,
        )
    cb = plt.colorbar(sc, ax=ax2, shrink=0.9)
    cb.set_label("空间随机效应偏离 (%)", fontsize=9.5, fontweight="bold")
    ax2.set_xlim(116.10, 116.78)
    ax2.set_ylim(39.79, 40.40)
    ax2.set_xlabel("经度 (°E)", fontsize=10, fontweight="bold")
    ax2.set_ylabel("纬度 (°N)", fontsize=10, fontweight="bold")
    ax2.set_title("(b) 站点随机效应的空间分布\n在相同协变量下比较站点差异",fontsize=10.8,fontweight="bold",color=PALETTE["navy"])
    ax2.grid(True)

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig06_lmm_random_effects.png", bbox_inches="tight")
    plt.close()


def fig07_meteorological_normalisation(s3):
    mon = pd.read_csv(METRICS_DIR / "meteorological_normalisation_monthly.csv")
    ann = pd.read_csv(METRICS_DIR / "annual_weather_emission_decomposition.csv")

    fig, axes = plt.subplots(1, 2, figsize=(14.2, 5.4), gridspec_kw={"width_ratios": [1.38, 1.0]})

    # (a) 月度原始观测 vs 气象归一化趋势
    ax = axes[0]
    x = np.arange(len(mon))
    ax.plot(x, mon["pm25_obs"], color="#94A3B8", linewidth=1.4, marker="o", markersize=3.2, alpha=0.85, label="原始观测月均 PM2.5")
    ax.plot(x, mon["pm25_gam_norm"], color=PALETTE["navy"], linewidth=2.6, label="GAM 气象归一化趋势（固定全年气候基准）")
    ax.plot(x, mon["rf_norm_pm25"], color=PALETTE["teal"], linewidth=2.0, linestyle="--", label="RF 气象归一化趋势（Grange 2018 对照）")

    tr = s3["meteorological_normalisation_trends"]
    slopes = [tr[k]["theil_sen_slope_ug_per_yr"] for k in ("observed","gam_normalised","rf_normalised")]
    tick_idx = np.arange(0, len(mon), 6)
    ax.set_xticks(tick_idx)
    ax.set_xticklabels(mon.loc[tick_idx, "ym"], rotation=25, fontsize=8.8)
    ax.set_ylabel("全市平均 PM2.5 浓度 (μg/m³)", fontsize=10.5, fontweight="bold")
    ax.set_title("(a) 月均浓度与全年气候基准下的归一化趋势\n年斜率（μg/m³）  观测 %+.2f    GAM %+.2f    RF %+.2f" % tuple(slopes),fontsize=10.8,fontweight="bold",color=PALETTE["navy"])
    ax.legend(loc="lower left", fontsize=8.4, frameon=True, facecolor="white")
    ax.grid(True)

    ax2 = axes[1]
    sub_a = ann.iloc[1:]
    xa = np.arange(len(sub_a))
    for j,(col,label,color) in enumerate([("pm25_obs","观测总变化","navy"),
        ("pm25_gam_seasonal_norm","同月标准天气预测","teal"),
        ("weather","天气项","coral"),("unexplained","残差项","slate")]):
        bars = ax2.bar(xa + (j-1.5)*.23, sub_a[col+"_yoy"], width=.21, color=PALETTE[color], label=label)
        ax2.bar_label(bars, fmt="%+.1f",fontsize=8,padding=3)
    ax2.axhline(0,color="#0F172A",lw=.8)
    ax2.set_xticks(xa,sub_a.obs_year)
    ax2.margins(y=.26)
    ax2.set_ylabel("与上一观测年度相比的变化量 (μg/m³)")
    ax2.set_title("(b) 年均浓度同比变化\n标准天气预测、天气项与未解释残差之和",fontsize=10.8,fontweight="bold",color=PALETTE["navy"])
    ax2.legend(loc="lower right",fontsize=8)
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
    ax2.set_title("(b) 精确率–召回率曲线 (AP)", fontsize=10.8, fontweight="bold", color=PALETTE["navy"])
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
    ax3.set_title("(c) 预测概率校准曲线 (10 分位)\n各点表示分组均值和实际发生率", fontsize=10.8, fontweight="bold", color=PALETTE["navy"])
    ax3.legend(loc="upper left", fontsize=8.0, frameon=True, facecolor="white")
    ax3.grid(True)

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig08_binary_classification_eval.png", bbox_inches="tight")
    plt.close()


def fig09_ordinal_wald_and_or(s4):
    or_df = pd.read_csv(METRICS_DIR / "ordinal_logit_params.csv")
    wald = s4["parallel_wald"]
    wald_df = pd.DataFrame(wald["per_feature"])
    cm4 = np.array(s4["confusion_matrices"]["multinomial_4class"])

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
    ax.set_xticks([0.5,1,2,3,4],["0.5","1","2","3","4"])
    ax.minorticks_off()
    ax.set_yticks(y_p)
    ax.set_yticklabels([FEAT_CN.get(f, f) for f in top_or["feature"]], fontsize=8.8)
    ax.set_xlabel("每升高 1 SD 的累积优势比 OR (对数轴)", fontsize=9.2, fontweight="bold")
    ax.set_title("(a) 有序逻辑回归核心特征 OR (95% CI)\n共同斜率假设下的描述性估计", fontsize=10.5, fontweight="bold", color=PALETTE["navy"])
    ax.grid(axis="x")

    # (b) 联合 Wald 平行线假设检验斜率漂移图
    ax2 = axes[1]
    show_feats = ["log_PM25", "RH", "WSPM", "wind_v", "heating_season", "TEMP", "PRES_change_1d", "CO"]
    sub_b = wald_df[wald_df["feature"].isin(show_feats)].copy()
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
        f"(b) 平行线联合 Wald 检验，W={wald['wald']:.1f}\nBonferroni 校正后 {wald['n_adjusted']}/{wald['features']} 项存在斜率差异",
        fontsize=10.2, fontweight="bold", color=PALETTE["navy"],
    )
    ax2.legend(loc="lower right", fontsize=7.8, frameon=True, facecolor="white")
    ax2.grid(axis="x")

    # (c) 4 级序次混淆矩阵（16 项多项 Logistic）
    ax3 = axes[2]
    cm_pct = cm4 / cm4.sum(axis=1, keepdims=True) * 100.0
    labels4 = ["优\n(≤35)", "良\n(35–75)", "轻中度\n(75–150)", "重度+\n(>150)"]
    annot = np.array([[f"{cm4[i, j]}\n({cm_pct[i, j]:.1f}%)" for j in range(4)] for i in range(4)])
    sns.heatmap(cm_pct, annot=annot, fmt="", cmap="Blues", cbar=False, linewidths=0.8,
                xticklabels=labels4, yticklabels=labels4, annot_kws={"size": 8.0}, ax=ax3)
    ax3.set_xlabel("预测 PM2.5 浓度档位", fontsize=9.5, fontweight="bold")
    ax3.set_ylabel("实际观测等级", fontsize=9.5, fontweight="bold")
    ord_df = pd.read_csv(METRICS_DIR / "ordinal_classification_comparison.csv")
    selected = ord_df[ord_df.model.str.startswith("多项 Logistic")].iloc[0]
    ax3.set_title(f"(c) 16 项多项 Logistic 的四档混淆矩阵\n准确率 {selected.Accuracy:.1%}，QWK={selected.QWK:.3f}", fontsize=10.2,fontweight="bold",color=PALETTE["navy"])

    plt.tight_layout()
    plt.savefig(FIG_DIR / "fig09_ordinal_wald_and_or.png", bbox_inches="tight")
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
    ax.plot(th, dca["treat_all"], color="#94A3B8", linewidth=1.4, linestyle=":", label="全部预警 (Treat All)")
    ax.plot(th, dca["treat_none"], color="#1E293B", linewidth=1.2, label="均不预警 (Treat None)")
    ax.axvline(1.0 / 6.0, color=PALETTE["amber"], linestyle="--", linewidth=1.3, label="r=5 理论阈值 (p*=0.167)")
    ax.set_ylim(-0.02, 0.13)
    ax.set_xlim(0.02, 0.62)
    ax.set_xlabel("预警触发概率阈值 pt", fontsize=10, fontweight="bold")
    ax.set_ylabel("站点日净获益 (Net Benefit)", fontsize=10, fontweight="bold")
    ax.set_title("(a) 重污染预警决策曲线分析 (DCA)\n与全部预警和均不预警进行比较", fontsize=11, fontweight="bold", color=PALETTE["navy"], pad=10)
    ax.legend(loc="upper right", fontsize=8.3, frameon=True, facecolor="white")
    ax.grid(True)

    # (b) 非对称代价敏感阈值优化
    ax2 = axes[1]
    r_vals = cost_df["cost_ratio_FN_to_FP"].values
    x = np.arange(len(r_vals))
    w = 0.36
    ax2.bar(x - w / 2, cost_df["default_05_cost"], width=w, color=PALETTE["slate"], alpha=0.82, label="默认阈值 (p=0.50) 站点日加权代价")
    ax2.bar(x + w / 2, cost_df["opt_cost"], width=w, color=PALETTE["teal"], alpha=0.92, label="贝叶斯理论阈值 p*=1/(1+r) 成本")
    ax2_r = ax2.twinx()
    ax2_r.plot(x, cost_df["opt_recall"] * 100, color=PALETTE["coral"], marker="o", linewidth=2.2, label="优化后重污染召回率 (%)")
    ax2_r.axhline(cost_df.loc[0, "default_05_recall"] * 100, color=PALETTE["coral"], linestyle=":", linewidth=1.2, label=f"默认阈值召回率 ({cost_df.loc[0, 'default_05_recall']*100:.1f}%)")
    ax2_r.set_ylabel("重污染预警召回率 (%)", fontsize=10, fontweight="bold", color=PALETTE["coral"])
    ax2_r.set_ylim(25, 105)

    ax2.set_xticks(x)
    ax2.set_xticklabels([f"r={r}\n(p*={1/(1+r):.2f})" for r in r_vals], fontsize=8.8)
    ax2.set_xlabel("站点日漏报与误报代价比 r = C_FN / C_FP", fontsize=10, fontweight="bold")
    ax2.set_ylabel("平均站点日加权代价", fontsize=10, fontweight="bold", color=PALETTE["navy"])
    r5_row = cost_df[cost_df["cost_ratio_FN_to_FP"] == 5].iloc[0]
    ax2.set_title(
        f"(b) 非对称代价敏感阈值优化效果\nr=5 时站点日加权代价降低 {r5_row['cost_reduction_pct']:.1f}%，召回率由 {r5_row['default_05_recall']*100:.1f}% 升至 {r5_row['opt_recall']*100:.1f}%",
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
    fig09_ordinal_wald_and_or(s4)
    fig10_cost_sensitive_dca(s4)
    figs = sorted(FIG_DIR.glob("fig*.png"))
    print(f"Successfully generated {len(figs)} figures in {FIG_DIR}:")
    for p in figs:
        print(f"  - {p.name} ({p.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
