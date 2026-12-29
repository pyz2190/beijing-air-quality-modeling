# -*- coding: utf-8 -*-
"""
app.py
《北京空气质量分析与次日预警》交互式原型系统（Streamlit）
运行方式：streamlit run code/app.py
"""

import json
from pathlib import Path
import joblib
import numpy as np
import pandas as pd
import patsy
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from protocol import MET_NUM_FEATURES, valid_days, read_panel
from forecast import distribution, scenario_pool

st.set_page_config(
    page_title="北京空气质量分析与次日预警",
    page_icon="data:image/svg+xml,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%230F766E' stroke-width='2'><path d='M3 15a4 4 0 0 1 4-4h9a3 3 0 1 1 0 6H7a4 4 0 0 1-4-2z'/><path d='M8 19h8M6 8h6'/></svg>",
    layout="wide",
    initial_sidebar_state="expanded",
)

# 兼容从项目根目录或 code/ 目录启动
CODE_DIR = Path(__file__).resolve().parent
BASE_DIR = CODE_DIR.parent
DATA_DIR = BASE_DIR / "data"
METRICS_DIR = BASE_DIR / "outputs" / "metrics"
MODELS_DIR = BASE_DIR / "outputs" / "models"
if not METRICS_DIR.exists():
    METRICS_DIR = CODE_DIR / "outputs" / "metrics"
    MODELS_DIR = CODE_DIR / "outputs" / "models"

WD_TO_DEG = {
    "N · 北风": 0.0, "NNE · 北东北": 22.5, "NE · 东北风": 45.0, "ENE · 东东北": 67.5,
    "E · 东风": 90.0, "ESE · 东东南": 112.5, "SE · 东南风": 135.0, "SSE · 南东南": 157.5,
    "S · 南风": 180.0, "SSW · 南西南": 202.5, "SW · 西南风": 225.0, "WSW · 西西南": 247.5,
    "W · 西风": 270.0, "WNW · 西西北": 292.5, "NW · 西北风": 315.0, "NNW · 北西北": 337.5,
}

# 仅对日均 PM2.5 分档，不表示综合 AQI。
PM_LEVELS = [
    {"grade": 0, "name": "优", "range": "≤ 35", "color": "#15803D", "bg": "#ECFDF5", "border": "#A7F3D0"},
    {"grade": 1, "name": "良", "range": "35–75", "color": "#B45309", "bg": "#FFFBEB", "border": "#FDE68A"},
    {"grade": 2, "name": "轻中度污染", "range": "75–150", "color": "#C2410C", "bg": "#FFF7ED", "border": "#FDBA74"},
    {"grade": 3, "name": "重度及以上", "range": "> 150", "color": "#B91C1C", "bg": "#FEF2F2", "border": "#FCA5A5"},
]

# 页面线性 SVG 图标定义
ICONS = {
    "brand": '<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="#0F766E" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="9"/><path d="M8 14.5c1.5-2 3.5-2 5 0s3.5 2 5 0"/><path d="M6 10.5c1.5-2 3.5-2 5 0s3.5 2 5 0"/></svg>',
    "map": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polygon points="1 6 1 22 8 18 16 22 23 18 23 2 16 6 8 2 1 6"/><line x1="8" y1="2" x2="8" y2="18"/><line x1="16" y1="6" x2="16" y2="22"/></svg>',
    "wind": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M17.7 7.7a2.5 2.5 0 1 1 1.8 4.3H2"/><path d="M9.6 4.6A2 2 0 1 1 11 8H2"/><path d="M12.6 19.4A2 2 0 1 0 14 16H2"/></svg>',
    "activity": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>',
    "shield": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>',
    "sliders": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><line x1="4" y1="21" x2="4" y2="14"/><line x1="4" y1="10" x2="4" y2="3"/><line x1="12" y1="21" x2="12" y2="12"/><line x1="12" y1="8" x2="12" y2="3"/><line x1="20" y1="21" x2="20" y2="16"/><line x1="20" y1="12" x2="20" y2="3"/><line x1="1" y1="14" x2="7" y2="14"/><line x1="9" y1="8" x2="15" y2="8"/><line x1="17" y1="16" x2="23" y2="16"/></svg>',
    "alert": '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>',
    "check": '<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>',
    "info": '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="16" x2="12" y2="12"/><line x1="12" y1="8" x2="12.01" y2="8"/></svg>',
}

FEAT_CN = {
    "log_PM25": "当日 ln(PM2.5)",
    "PM25_diff_1d": "日环比变化",
    "NO2": "二氧化氮 NO₂",
    "CO": "一氧化碳 CO",
    "SO2": "二氧化硫 SO₂",
    "O3": "臭氧 O₃",
    "RH": "相对湿度 RH",
    "WSPM": "平均风速 WSPM",
    "wind_v": "南北风分量 v",
    "wind_u": "东西风分量 u",
    "calm_ratio": "静风小时占比",
    "TEMP": "日均气温 TEMP",
    "TEMP_range": "气温日较差",
    "PRES": "气压 PRES",
    "PRES_change_1d": "24h 气压变化",
    "log_rain": "对数降水量",
    "heating_season": "集中供暖季",
    "time_year": "长期趋势(年)",
    "DEWP": "露点温度 DEWP",
}


def aqi_meta(pm25: float):
    if pm25 <= 35:
        return PM_LEVELS[0]
    if pm25 <= 75:
        return PM_LEVELS[1]
    if pm25 <= 150:
        return PM_LEVELS[2]
    return PM_LEVELS[3]


def inject_design_system():
    st.markdown(
        """
        <style>
        :root {
            --bg-canvas: #F5F7FA;
            --bg-rail: #EDF1F7;
            --bg-surface: #FFFFFF;
            --border-subtle: #E2E8F0;
            --border-strong: #CBD5E1;
            --ink-primary: #0F172A;
            --ink-secondary: #475569;
            --ink-muted: #64748B;
            --accent-teal: #0F766E;
            --accent-teal-tint: #F0FDFA;
            --accent-navy: #1E3A5F;
            --accent-coral: #DC2626;
        }

        html, body, [class*="css"] {
            font-family: "Inter", "PingFang SC", "Microsoft YaHei", -apple-system, BlinkMacSystemFont, sans-serif;
            color: var(--ink-primary);
            -webkit-font-smoothing: antialiased;
        }

        ::selection {
            background: rgba(15, 118, 110, 0.16);
            color: #0F172A;
        }

        .stApp {
            background-color: var(--bg-canvas);
        }

        .block-container {
            padding-top: 1.35rem !important;
            padding-bottom: 2.2rem !important;
            max-width: 1420px;
        }

        /* 侧边栏观测台导航轨 */
        [data-testid="stSidebar"] {
            background-color: var(--bg-rail);
            border-right: 1px solid var(--border-subtle);
        }
        [data-testid="stSidebar"] .block-container {
            padding-top: 1.2rem !important;
        }

        /* 侧边栏单选导航精致化 */
        [data-testid="stSidebar"] div[role="radiogroup"] {
            gap: 0.3rem;
        }
        [data-testid="stSidebar"] div[role="radiogroup"] label {
            background: transparent;
            border: 1px solid transparent;
            border-radius: 10px;
            padding: 0.52rem 0.72rem !important;
            transition: background-color 180ms ease, border-color 180ms ease;
            margin-bottom: 0 !important;
        }
        [data-testid="stSidebar"] div[role="radiogroup"] label:hover {
            background: rgba(255, 255, 255, 0.72);
            border-color: var(--border-subtle);
        }
        [data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) {
            background: #FFFFFF;
            border-color: #CBD5E1;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.05);
        }
        [data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked) p {
            color: var(--accent-teal) !important;
            font-weight: 600 !important;
        }

        /* 顶部页眉容器 */
        .obs-topbar {
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle);
            border-radius: 14px;
            padding: 1.05rem 1.35rem;
            margin-bottom: 1.15rem;
            display: flex;
            align-items: center;
            justify-content: space-between;
            flex-wrap: wrap;
            gap: 0.85rem;
        }
        .obs-brand {
            display: flex;
            align-items: center;
            gap: 0.85rem;
        }
        .obs-logo-box {
            width: 42px;
            height: 42px;
            border-radius: 10px;
            background: var(--accent-teal-tint);
            border: 1px solid #CCFBF1;
            display: flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
        }
        .obs-title {
            font-size: 1.28rem !important;
            font-weight: 700 !important;
            letter-spacing: -0.02em;
            color: var(--ink-primary);
            margin: 0 !important;
            padding: 0 !important;
            line-height: 1.25 !important;
        }
        .obs-sub {
            font-size: 0.83rem;
            color: var(--ink-secondary);
            margin: 0.22rem 0 0 0;
            line-height: 1.35;
        }
        .aqi-scale-strip {
            display: flex;
            align-items: center;
            gap: 0.45rem;
            flex-wrap: wrap;
        }
        .aqi-chip {
            display: inline-flex;
            align-items: center;
            gap: 0.32rem;
            padding: 0.24rem 0.56rem;
            border-radius: 999px;
            font-size: 0.74rem;
            font-weight: 600;
            font-variant-numeric: tabular-nums;
            border: 1px solid;
        }
        .aqi-dot {
            width: 7px;
            height: 7px;
            border-radius: 999px;
            display: inline-block;
        }

        /* 核心指标卡片网格 */
        .metric-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 0.9rem;
            margin-bottom: 1.15rem;
        }
        @media (max-width: 960px) {
            .metric-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
        }
        .metric-card {
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle);
            border-radius: 12px;
            padding: 1rem 1.1rem;
            transition: border-color 180ms ease;
        }
        .metric-card:hover {
            border-color: var(--border-strong);
        }
        .metric-head {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 0.4rem;
            margin-bottom: 0.45rem;
        }
        .metric-label {
            font-size: 0.79rem;
            font-weight: 500;
            color: var(--ink-secondary);
            white-space: nowrap;
        }
        .metric-tag {
            font-size: 0.70rem;
            font-weight: 600;
            padding: 0.14rem 0.50rem;
            border-radius: 999px;
            font-variant-numeric: tabular-nums;
            white-space: nowrap;
            flex-shrink: 0;
        }
        .metric-val {
            font-size: 1.52rem;
            font-weight: 700;
            letter-spacing: -0.025em;
            color: var(--ink-primary);
            font-variant-numeric: tabular-nums;
            line-height: 1.2;
        }
        .metric-foot {
            font-size: 0.77rem;
            color: var(--ink-muted);
            margin-top: 0.35rem;
            font-variant-numeric: tabular-nums;
        }

        /* 章节标题行 */
        .section-heading {
            display: flex;
            align-items: center;
            gap: 0.5rem;
            margin: 1.15rem 0 0.55rem 0;
            color: var(--ink-primary);
            font-size: 1.05rem;
            font-weight: 700;
            letter-spacing: -0.015em;
        }
        .section-caption {
            font-size: 0.83rem;
            color: var(--ink-secondary);
            margin: -0.25rem 0 0.75rem 0;
            line-height: 1.5;
        }

        .rank-card {
            background: var(--bg-surface);
            border: 1px solid var(--border-subtle);
            border-radius: 12px;
            padding: 0.85rem 1rem;
        }
        .rank-header {
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 0.5rem;
            padding-bottom: 0.55rem;
            margin-bottom: 0.45rem;
            border-bottom: 1px solid var(--border-subtle);
            font-size: 0.84rem;
            font-weight: 600;
            color: var(--ink-primary);
            white-space: nowrap;
        }
        .rank-row {
            display: grid;
            grid-template-columns: 24px 76px 1fr 56px 56px;
            align-items: center;
            gap: 0.45rem;
            padding: 0.36rem 0.25rem;
            border-bottom: 1px solid #F1F5F9;
            font-size: 0.80rem;
            font-variant-numeric: tabular-nums;
        }
        .rank-row:last-child { border-bottom: none; }
        .rank-idx { color: var(--ink-muted); font-weight: 600; text-align: center; }
        .rank-name { font-weight: 600; color: var(--ink-primary); white-space: nowrap; }
        .rank-zone { font-size: 0.70rem; color: var(--ink-muted); font-weight: 400; display: block; }
        .rank-bar-bg {
            height: 7px;
            background: #F1F5F9;
            border-radius: 999px;
            overflow: hidden;
        }
        .rank-bar-fill {
            height: 100%;
            border-radius: 999px;
        }
        .rank-val { text-align: right; font-weight: 700; color: var(--ink-primary); }
        .rank-re {
            text-align: right;
            font-weight: 600;
            font-size: 0.74rem;
        }

        /* 科学诊断提示框（全边框柔和底色 + 线性图标） */
        .science-note {
            background: #F0FDFA;
            border: 1px solid #99F6E4;
            border-radius: 12px;
            padding: 0.85rem 1.05rem;
            margin: 0.65rem 0 0.9rem 0;
            display: flex;
            align-items: flex-start;
            gap: 0.65rem;
            color: #134E4A;
            font-size: 0.84rem;
            line-height: 1.55;
        }
        .science-note.warn {
            background: #FFFBEB;
            border-color: #FDE68A;
            color: #78350F;
        }
        .science-note-icon {
            margin-top: 2px;
            flex-shrink: 0;
        }

        .forecast-hero {
            border-radius: 14px;
            border: 1px solid;
            overflow: hidden;
            margin-bottom: 0.9rem;
            background: #FFFFFF;
        }
        .forecast-hero-top {
            padding: 1.05rem 1.25rem;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 1rem;
            flex-wrap: wrap;
        }
        .forecast-big-num {
            font-size: 2.35rem;
            font-weight: 800;
            letter-spacing: -0.03em;
            font-variant-numeric: tabular-nums;
            line-height: 1.05;
        }
        .forecast-unit {
            font-size: 0.85rem;
            font-weight: 500;
            margin-left: 0.25rem;
            opacity: 0.85;
        }
        .forecast-badge {
            display: inline-flex;
            align-items: center;
            gap: 0.35rem;
            padding: 0.32rem 0.72rem;
            border-radius: 999px;
            font-size: 0.82rem;
            font-weight: 700;
        }
        .forecast-hero-body {
            padding: 0.85rem 1.25rem 1rem 1.25rem;
            background: #FFFFFF;
            border-top: 1px solid #F1F5F9;
        }
        .advisory-grid {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 0.65rem;
            margin-top: 0.55rem;
        }
        .advisory-item {
            background: #F8FAFC;
            border: 1px solid #E2E8F0;
            border-radius: 9px;
            padding: 0.58rem 0.72rem;
            font-size: 0.78rem;
            line-height: 1.4;
        }
        .advisory-item strong {
            display: block;
            color: var(--ink-primary);
            margin-bottom: 0.16rem;
        }

        /* 侧边栏元数据卡 */
        .rail-card {
            background: #FFFFFF;
            border: 1px solid var(--border-subtle);
            border-radius: 12px;
            padding: 0.8rem 0.9rem;
            margin-top: 0.75rem;
            font-size: 0.78rem;
            color: var(--ink-secondary);
            line-height: 1.65;
            font-variant-numeric: tabular-nums;
        }
        .rail-card-title {
            font-size: 0.80rem;
            font-weight: 700;
            color: var(--ink-primary);
            margin-bottom: 0.4rem;
        }

        /* Streamlit Tabs 与 Dataframe 精致化 */
        button[data-baseweb="tab"] {
            font-size: 0.88rem !important;
            font-weight: 600 !important;
            padding: 0.5rem 0.9rem !important;
        }
        [data-testid="stDataFrame"] {
            border: 1px solid var(--border-subtle);
            border-radius: 10px;
            overflow: hidden;
            background: #FFFFFF;
        }
        [data-testid="stPlotlyChart"] {
            background: #FFFFFF;
            border: 1px solid var(--border-subtle);
            border-radius: 12px;
            padding: 0.35rem 0.45rem;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def style_plotly(fig, height=390, title=None):
    fig.update_layout(
        template="plotly_white",
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
        height=height,
        font=dict(family="Inter, PingFang SC, Microsoft YaHei, sans-serif", size=12, color="#1E293B"),
        margin=dict(l=46, r=24, t=44 if title else 22, b=42),
        hoverlabel=dict(bgcolor="#0F172A", font_size=12, font_color="#FFFFFF", bordercolor="#0F172A"),
    )
    if title:
        fig.update_layout(title=dict(text=title, font=dict(size=14, color="#0F172A"), x=0.01, xanchor="left"))
    fig.update_xaxes(gridcolor="#EEF2F6", zerolinecolor="#CBD5E1", linecolor="#CBD5E1", tickfont=dict(size=11, color="#475569"))
    fig.update_yaxes(gridcolor="#EEF2F6", zerolinecolor="#CBD5E1", linecolor="#CBD5E1", tickfont=dict(size=11, color="#475569"))
    return fig


def render_metric_strip(cards):
    """渲染四栏遥测指标条。cards: list of (label, value, foot, tag_text, tag_bg, tag_color)"""
    html_cards = []
    for label, val, foot, tag_txt, tag_bg, tag_col in cards:
        html_cards.append(
            f'<div class="metric-card">'
            f'<div class="metric-head"><span class="metric-label">{label}</span>'
            f'<span class="metric-tag" style="background:{tag_bg};color:{tag_col};">{tag_txt}</span></div>'
            f'<div class="metric-val">{val}</div>'
            f'<div class="metric-foot">{foot}</div>'
            f'</div>'
        )
    st.markdown(f'<div class="metric-grid">{"".join(html_cards)}</div>', unsafe_allow_html=True)


def render_section_heading(icon_key, title, caption=None):
    st.markdown(
        f'<div class="section-heading">{ICONS[icon_key]}<span>{title}</span></div>',
        unsafe_allow_html=True,
    )
    if caption:
        st.markdown(f'<div class="section-caption">{caption}</div>', unsafe_allow_html=True)


def render_science_note(text, warn=False):
    cls = "science-note warn" if warn else "science-note"
    icon = ICONS["alert"] if warn else ICONS["info"]
    st.markdown(
        f'<div class="{cls}"><div class="science-note-icon">{icon}</div><div>{text}</div></div>',
        unsafe_allow_html=True,
    )


@st.cache_data
def load_data_and_metrics():
    df = read_panel(DATA_DIR)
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

    tables = {
        "raw": pd.read_csv(DATA_DIR/"beijing_daily_panel_raw.csv.xz", parse_dates=["date"],
                           usecols=["date","station","PM25"]).rename(columns={"PM25":"raw_pm25"}),
        "decisions": pd.read_csv(METRICS_DIR / "decision_comparison.csv"),
        "paired": pd.read_csv(METRICS_DIR / "paired_holdout.csv"),
        "intervals": pd.read_csv(METRICS_DIR / "interval_comparison.csv"),
        "folds": pd.read_csv(METRICS_DIR/"forecast_rolling_cv.csv"),
        "binary_or": pd.read_csv(METRICS_DIR/"binary_logit_odds_ratios.csv"),
        "station_stats": pd.read_csv(METRICS_DIR / "station_descriptive_stats.csv"),
        "reg_comp": pd.read_csv(METRICS_DIR / "regression_model_comparison.csv"),
        "rolling_cv": pd.read_csv(METRICS_DIR / "regression_rolling_cv.csv"),
        "lmm_re": pd.read_csv(METRICS_DIR / "lmm_station_random_effects.csv"),
        "lmm_ar1": pd.read_csv(METRICS_DIR / "lmm_ar1_coef_comparison.csv"),
        "norm_monthly": pd.read_csv(METRICS_DIR / "meteorological_normalisation_monthly.csv"),
        "annual_decomp": pd.read_csv(METRICS_DIR / "annual_weather_emission_decomposition.csv"),
        "bin_comp": pd.read_csv(METRICS_DIR / "binary_classification_comparison.csv"),
        "ord_comp": pd.read_csv(METRICS_DIR / "ordinal_classification_comparison.csv"),
        "cost_tbl": pd.read_csv(METRICS_DIR / "cost_sensitive_thresholds.csv"),
        "ord_or": pd.read_csv(METRICS_DIR / "ordinal_logit_params.csv"),
    }
    return df, meta, s1, s2, s3, s4, tables


@st.cache_resource
def load_inference_engines():
    df_all = read_panel(DATA_DIR)
    reg_art = joblib.load(MODELS_DIR / "regression_artifacts.joblib")
    tr_reg = valid_days(df_all[df_all.split == "train"]).dropna(subset=MET_NUM_FEATURES+["log_PM25"])
    design = patsy.dmatrix(reg_art["gam_formula"], tr_reg, return_type="dataframe").design_info
    return reg_art, design


def render_topbar():
    chips = "".join(
        f'<span class="aqi-chip" style="background:{lv["bg"]};color:{lv["color"]};border-color:{lv["border"]};">'
        f'<span class="aqi-dot" style="background:{lv["color"]};"></span>{lv["name"]} {lv["range"]}</span>'
        for lv in PM_LEVELS
    )
    st.markdown(
        f"""
        <div class="obs-topbar">
            <div class="obs-brand">
                <div class="obs-logo-box">{ICONS["brand"]}</div>
                <div>
                    <div class="obs-title">北京空气质量分析与次日预警</div>
                    <p class="obs-sub">第 15 组　·　北京 12 个监测站　·　2013 年 3 月至 2017 年 2 月　·　数据来自 UCI</p>
                </div>
            </div>
            <div class="aqi-scale-strip">{chips}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_station_leaderboard(map_df):
    df_sorted = map_df.sort_values("pm25_mean", ascending=False).reset_index(drop=True)
    max_pm = float(df_sorted["pm25_mean"].max())
    rows_html = []
    for idx, r in df_sorted.iterrows():
        lv = aqi_meta(float(r["pm25_mean"]))
        pct_w = min(100.0, float(r["pm25_mean"]) / max_pm * 100.0)
        re_val = float(r["pct_effect_vs_avg"])
        re_color = "#B91C1C" if re_val > 2 else ("#0F766E" if re_val < -2 else "#475569")
        rows_html.append(
            f'<div class="rank-row">'
            f'<span class="rank-idx">{idx + 1:02d}</span>'
            f'<span class="rank-name">{r["station_cn"]}<span class="rank-zone">{r["zone_cn"]}</span></span>'
            f'<div class="rank-bar-bg"><div class="rank-bar-fill" style="width:{pct_w:.1f}%;background:{lv["color"]};"></div></div>'
            f'<span class="rank-val">{r["pm25_mean"]:.1f}</span>'
            f'<span class="rank-re" style="color:{re_color};">{re_val:+.1f}%</span>'
            f'</div>'
        )
    st.markdown(
        f'<div class="rank-card">'
        f'<div class="rank-header"><span>12 监测站浓度与站点偏离</span>'
        f'<span style="font-size:0.72rem;color:#64748B;font-weight:500;">PM2.5 · LMM</span></div>'
        f'{"".join(rows_html)}'
        f'</div>',
        unsafe_allow_html=True,
    )


def render_cleaning(df, raw, prep, reg):
    """按站点和日期配对日表，分开显示模型输入与评分标签。"""
    counts = prep["outlier_summary"]
    win = reg["winsor995_sensitivity"]
    bands = ["不足 6 小时", "6 至 19 小时", "至少 20 小时"]
    frame = df.merge(raw, on=["station","date"], validate="one_to_one")
    frame["观测时长"] = pd.cut(frame.PM25_valid_hrs, [-1,5,19,24], labels=bands)
    sizes = frame["观测时长"].value_counts()
    left,right = st.columns([.92,1.4],gap="large")
    with left:
        st.markdown("**日均浓度的使用规则**")
        st.dataframe(pd.DataFrame({"观测时长":bands, "站点日":[int(sizes[k]) for k in bands],
                      "输入":["插补","实测","实测"], "作标签":["否","否","是"]}),
                      hide_index=True, width="stretch")
        st.caption("不足 6 小时先取同日同区中位数，再取同日全市中位数，最后沿用本站此前最多 5 日的记录。")
    with right:
        picked = st.segmented_control("按有效小时查看原始记录与模型输入",bands,
                                      default=bands[0],key="hours_band") or bands[0]
        subset = frame.loc[frame["观测时长"] == picked]
        shown = subset[["date","station_cn","PM25_valid_hrs","raw_pm25","PM25"]].copy()
        shown["date"] = shown.date.dt.strftime("%Y-%m-%d")
        shown["raw_pm25"] = shown.raw_pm25.map(lambda x: "缺测" if pd.isna(x) else f"{x:.2f}")
        shown.columns = ["日期","站点","小时数","原始均值","模型输入"]
        st.dataframe(shown, hide_index=True, height=210,width="stretch")
        st.caption("浓度单位为 μg/m³。原始均值标为缺测，表示当天没有有效小时值。")
    st.markdown(f"**高值处理**　四分位距法的上界为 {counts['IQR_upper_fence']:.2f} μg/m³，"
                f"共有 {counts['count_above_IQR_fence']} 个有效站点日超过上界。保留这些观测，"
                f"另用训练期 99.5% 分位数 {win['training_cutoff']:.2f} μg/m³ 缩尾，"
                f"同日 GAM 的时间系数相对变化 {win['diff_pct']:.2f}%。")


def show_forecast_selection(folds, reg):
    models = pd.DataFrame(reg["task_r2_nextday_forecast"])
    winner = models[models.selected].iloc[0]
    baseline = models[models.model == "OLS"].iloc[0]
    naive = reg["forecast_interval"]["persistence_mae"]
    st.markdown(f"**次日浓度预报**　第二年逐季扩窗，按各季样本数加权的 MAE 选择 {winner.model}。"
                f"第三年校准预测误差，第四年统一评分。误差单位均为 μg/m³。")
    col_a,col_b = st.columns([1.05,1])
    with col_a:
        table = folds.pivot(index="model",columns="valid_from",values="MAE")
        table.columns = [date[:7] for date in table.columns]
        st.caption("四个验证季度的 MAE，列名为季度起始月")
        st.dataframe(table.rename_axis("候选模型").round(2),width="stretch")
    with col_b:
        st.caption("各类模型在留出年的表现")
        models = models.drop(columns="selected")
        models.columns = ["模型","验证 MAE","R²","RMSE","MAE"]
        st.dataframe(models,hide_index=True,width="stretch")
        st.markdown(f"直接沿用当天浓度的 MAE 为 **{naive:.2f}**。普通最小二乘为 **{baseline.MAE_orig:.2f}**，"
                    f"岭回归为 **{reg['task_r2_nextday_forecast'][1]['MAE_orig']:.2f}**。"
                    "两种线性模型在留出年的误差接近。")


def render_comparison(tables, ratio, meta):
    decisions = tables["decisions"].query("ratio == @ratio").copy()
    sample = tables["paired"]
    p = 1.0 / (1.0 + ratio)
    st.markdown(
        f"**三种模型同样本预警对照**　与第一标签页共用代价比 r = {ratio}（贝叶斯最优阈值 p* = {p:.2%}）。"
        f"在同一批 {len(sample):,} 个独立留出站点日上，统一按 `r × 漏报数 + 误报数` 核算加权损失："
    )
    shown = decisions[["model", "FN", "FP", "TP", "alert_days", "loss", "disagree_gam"]].copy()
    shown.columns = ["模型", "漏报", "误报", "命中", "预警天数", "加权损失", "与 GAM-Logit 判定差异"]
    st.dataframe(shown, hide_index=True, width="stretch")
    st.caption("二元 Logistic 与 GAM-Logit 直接对次日超标概率建模；岭回归（历史回放页分布引擎）先预测对数浓度再由第三年经验残差折算超标概率。")

    stats_iv = tables["intervals"].set_index(["method", "subset"])
    left, right = st.columns([1.22, 1.0], gap="large")
    with left:
        st.markdown("**第 10–90 分位（80%）预测区间：全局残差 vs 12 组分层校准**")
        rows = []
        for name, label in zip(
            ["all", "heavy", "spring", "summer", "autumn", "winter"],
            ["全部留出日", "实际重污染日 (>150)", "春季", "夏季", "秋季", "冬季"],
        ):
            a, b = stats_iv.loc[("pooled", name)], stats_iv.loc[("stratified", name)]
            rows.append([label, int(a.n), f"{a.coverage:.2%}", f"{b.coverage:.2%}", f"{b.width - a.width:+.1f}"])
        st.dataframe(
            pd.DataFrame(rows, columns=["目标日分组", "样本数", "全局区间覆盖率", "12组分层覆盖率", "宽度变化 (μg/m³)"]),
            hide_index=True,
            width="stretch",
        )
    with right:
        st.markdown("**分层误差校准的效果与样本权衡**")
        a, b = stats_iv.loc[("pooled", "all")], stats_iv.loc[("stratified", "all")]
        st.write(
            "严格基于第三年（2015.03–2016.02）样本外残差，按目标季节（4 季）× 岭回归预测水平三分位（3 档）划分为 12 组分别估计分位数，零未来信息泄漏。"
        )
        st.write(
            f"分层校准将实际重污染日覆盖率显著提升（38.93% → 53.32%）、冬季覆盖率提升至 82.47%，"
            f"全样本平均宽度由 {a.width:.2f} 缩窄至 {b.width:.2f} μg/m³，Winkler 区间评分由 {a.score:.2f} 优化至 {b.score:.2f}（越小越优）；"
            "受单一年份分组样本量限制，春季覆盖率有所回落，故历史回放页并行给出两套口径供参考。"
        )
    with st.expander("查看当前阈值下岭回归分布与 GAM-Logit 预警判定不一致的站点日明细"):
        mismatch = sample.loc[sample.p_heavy.ge(p) != sample.probability.ge(p)].copy()
        mismatch["station"] = mismatch.station.map(meta.set_index("station").station_cn)
        tbl = mismatch[["station", "target_date", "logistic", "probability", "p_heavy", "PM25_next"]].copy()
        for key in ["logistic", "probability", "p_heavy"]:
            tbl[key] = tbl[key].map("{:.2%}".format)
        tbl.columns = ["站点", "目标日", "Logistic 概率", "GAM-Logit 概率", "岭回归分布概率", "次日实测 (μg/m³)"]
        st.dataframe(tbl, hide_index=True, width="stretch")


def main():
    inject_design_system()
    df, meta, s1, s2, s3, s4, tables = load_data_and_metrics()
    render_topbar()

    NAV_ITEMS = [
        "空间总览与 GIS 监测网",
        "数据清洗与模型诊断",
        "气象归一化与年度变化",
        "次日预警与代价决策",
        "历史回放与情景模拟",
    ]

    with st.sidebar:
        st.markdown(
            f'<div style="display:flex;align-items:center;gap:0.5rem;margin-bottom:0.65rem;">'
            f'{ICONS["brand"]}<span style="font-weight:700;font-size:0.95rem;color:#0F172A;">大气统计观测台</span></div>',
            unsafe_allow_html=True,
        )
        page = st.radio("分析视图", NAV_ITEMS, label_visibility="collapsed")

        st.markdown(
            f"""
            <div class="rail-card">
                <div class="rail-card-title">观测网与建模基准</div>
                <div>数据来源为 UCI PRSA 的 12 个监测站</div>
                <div>有效站点日 {s1['valid_target_days']:,} / {s1['total_daily_rows']:,}</div>
                <div>目标日需至少 {s1['min_target_hours']} 小时有效观测</div>
                <div>标签留出期为 2016.03 至 2017.02</div>
                <div>次日浓度模型用 2015.03 至 2016.02 校准</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            """
            <div class="rail-card">
                <div class="rail-card-title">PM2.5 日均四档（非综合 AQI）</div>
                <div><span style="color:#15803D;font-weight:700;">●</span> 优：PM2.5 ≤ 35 μg/m³</div>
                <div><span style="color:#B45309;font-weight:700;">●</span> 良：35 – 75 μg/m³</div>
                <div><span style="color:#C2410C;font-weight:700;">●</span> 轻中度：75 – 150 μg/m³</div>
                <div><span style="color:#B91C1C;font-weight:700;">●</span> 重度及以上：&gt; 150 μg/m³</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ==========================================================
    # ==========================================================
    if page == NAV_ITEMS[0]:
        tr_gam = s3["meteorological_normalisation_trends"]["gam_normalised"]
        r5_row = tables["cost_tbl"][tables["cost_tbl"]["cost_ratio_FN_to_FP"] == 5].iloc[0]
        gam_r2 = tables["reg_comp"].loc[tables["reg_comp"]["model"].str.contains("GAM"), "R2_orig"].iloc[0]
        gam_auc = tables["bin_comp"].loc[tables["bin_comp"]["model"].str.contains("GAM-Logit"), "ROC_AUC"].iloc[0]

        render_metric_strip([
            ("有效站点日均值", f"{s2['overall']['pm25_mean']} μg/m³", f"超过 150 的比例 {s2['overall']['heavy_poll_pct']}%", "四年", "#FFF7ED", "#C2410C"),
            ("GAM 归一化趋势", f"{tr_gam['theil_sen_slope_ug_per_yr']:+.2f} μg/m³/年", "标准天气下的浓度变化", "回顾估计", "#ECFDF5", "#15803D"),
            ("同日 GAM 测试 R²", f"{gam_r2:.4f}", "输入含当天气象观测", "原尺度", "#F0FDFA", "#0F766E"),
            ("次日重污染 ROC-AUC", f"{gam_auc:.4f}", f"r=5 加权代价降幅 {r5_row['cost_reduction_pct']:.1f}%", "GAM-Logit", "#EFF6FF", "#1D4ED8"),
        ])

        render_section_heading(
            "map",
            "北京 12 国控监测站空间异质性交互地图",
            "切换指标查看站点均值、重污染占比及控制气象后的模型偏离。距离圈仅为地理示意。",
        )

        map_df = tables["station_stats"].merge(
            tables["lmm_re"][["station", "random_intercept", "pct_effect_vs_avg", "random_time_slope"]],
            on="station",
            how="left",
        )
        metric_options = {
            "LMM 空间随机效应偏离 (%)": ("pct_effect_vs_avg", "RdYlBu_r", "空间偏离(%)"),
            "4 年日均 PM2.5 (μg/m³)": ("pm25_mean", [[0, "#15803D"], [0.45, "#D97706"], [1, "#B91C1C"]], "PM2.5"),
            "重污染天数占比 (%)": ("heavy_pct", "YlOrRd", "重污染%"),
            "站址平均风速 (m/s)": ("wspm_mean", "Teal", "风速(m/s)"),
        }
        ctrl_l, ctrl_r = st.columns([3.0, 1.05], gap="small")
        with ctrl_l:
            sel_metric = st.segmented_control(
                "地图着色维度",
                options=list(metric_options.keys()),
                default="LMM 空间随机效应偏离 (%)",
                label_visibility="collapsed",
            ) or "LMM 空间随机效应偏离 (%)"
        with ctrl_r:
            map_mode = st.segmented_control(
                "底图模式",
                options=["离线矢量化底图", "在线街道底图"],
                default="离线矢量化底图",
                label_visibility="collapsed",
            ) or "离线矢量化底图"
        m_col, m_scale, m_cb = metric_options[sel_metric]

        col_map, col_rank = st.columns([1.48, 1.0], gap="medium")
        with col_map:
            if map_mode == "离线矢量化底图":
                # 离线站点图。圈层和区域标注仅作地理示意。
                fig_map = go.Figure()
                # 北部山区/清洁生态带背景区（纬度 > 40.18）
                fig_map.add_hrect(y0=40.18, y1=40.42, fillcolor="rgba(15, 118, 110, 0.055)", line_width=0)

                # 绘制天安门中心与 10 km / 25 km / 45 km 环路距离等值圈（经纬度近似换算：1°lat≈111km, 1°lon≈85km）
                theta = np.linspace(0, 2 * np.pi, 120)
                c_lon, c_lat = 116.397, 39.908
                for r_km, lbl in [(10, "10 km"), (25, "25 km"), (45, "45 km")]:
                    rlon = c_lon + (r_km / 85.0) * np.cos(theta)
                    rlat = c_lat + (r_km / 111.0) * np.sin(theta)
                    fig_map.add_trace(go.Scatter(
                        x=rlon, y=rlat, mode="lines",
                        line=dict(color="#CBD5E1", width=1.0, dash="dot"),
                        hoverinfo="skip", showlegend=False,
                    ))
                    fig_map.add_annotation(
                        x=c_lon + (r_km / 85.0) * 0.72, y=c_lat - (r_km / 111.0) * 0.69,
                        text=lbl, showarrow=False, font=dict(size=9.5, color="#94A3B8"),
                    )

                # 绘制 12 国控监测站气泡（按指标着色、按 PM2.5 均值缩放）
                hover_txt = [
                    f"<b>{r['station_cn']}</b> ({r['zone_cn']})<br>"
                    f"日均 PM2.5: {r['pm25_mean']:.1f} μg/m³<br>"
                    f"重污染占比: {r['heavy_pct']:.1f}%<br>"
                    f"LMM 空间偏离: {r['pct_effect_vs_avg']:+.1f}%<br>"
                    f"平均风速: {r['wspm_mean']:.2f} m/s"
                    for _, r in map_df.iterrows()
                ]
                # 微调中心密集站点标签位置避免重叠
                text_pos = []
                for st_code in map_df["station"]:
                    if st_code in ["Wanshouxigong", "Tiantan"]:
                        text_pos.append("bottom center")
                    elif st_code == "Guanyuan":
                        text_pos.append("middle left")
                    elif st_code == "Nongzhanguan":
                        text_pos.append("middle right")
                    elif st_code == "Dongsi":
                        text_pos.append("top right")
                    else:
                        text_pos.append("top center")

                fig_map.add_trace(go.Scatter(
                    x=map_df["lon"],
                    y=map_df["lat"],
                    mode="markers+text",
                    text=map_df["station_cn"],
                    textposition=text_pos,
                    textfont=dict(size=11, color="#0F172A", family="Microsoft YaHei, PingFang SC, sans-serif"),
                    hovertext=hover_txt,
                    hoverinfo="text",
                    marker=dict(
                        size=(map_df["pm25_mean"] / map_df["pm25_mean"].max()) * 24 + 10,
                        color=map_df[m_col],
                        colorscale=m_scale,
                        showscale=True,
                        colorbar=dict(title=m_cb, thickness=12, len=0.78),
                        line=dict(color="#0F172A", width=1.2),
                        opacity=0.92,
                    ),
                    showlegend=False,
                ))
                style_plotly(fig_map, height=520)
                fig_map.update_layout(
                    margin=dict(l=48, r=18, t=14, b=42),
                    plot_bgcolor="#F8FAFC",
                )
                fig_map.update_xaxes(title_text="东经 (°E)", range=[116.08, 116.78], dtick=0.1)
                fig_map.update_yaxes(title_text="北纬 (°N)", range=[39.78, 40.43], dtick=0.1)
                st.plotly_chart(fig_map, width="stretch")
            else:
                map_kwargs = dict(
                    data_frame=map_df,
                    lat="lat",
                    lon="lon",
                    color=m_col,
                    size="pm25_mean",
                    size_max=24,
                    text="station_cn",
                    hover_name="station_cn",
                    hover_data={
                        "zone_cn": True,
                        "pm25_mean": ":.2f",
                        "heavy_pct": ":.2f",
                        "pct_effect_vs_avg": ":+.2f",
                        "wspm_mean": ":.2f",
                        "lat": False,
                        "lon": False,
                    },
                    color_continuous_scale=m_scale,
                    zoom=9.05,
                    center={"lat": 40.07, "lon": 116.40},
                    height=520,
                    labels={
                        "zone_cn": "功能区",
                        "pm25_mean": "日均PM2.5",
                        "heavy_pct": "重污染%",
                        "pct_effect_vs_avg": "LMM偏离%",
                        "wspm_mean": "平均风速",
                    },
                )
                if hasattr(px, "scatter_map"):
                    fig_map = px.scatter_map(**map_kwargs, map_style="open-street-map")
                else:
                    fig_map = px.scatter_mapbox(**map_kwargs, mapbox_style="open-street-map")
                fig_map.update_traces(textposition="top center", textfont=dict(size=11, color="#0F172A"))
                fig_map.update_layout(
                    margin=dict(l=0, r=0, t=6, b=0),
                    paper_bgcolor="#FFFFFF",
                    coloraxis_colorbar=dict(title=m_cb, thickness=12, len=0.72),
                )
                st.plotly_chart(fig_map, width="stretch")

        with col_rank:
            render_station_leaderboard(map_df)

    # ==========================================================
    # ==========================================================
    elif page == NAV_ITEMS[1]:
        render_metric_strip([
            ("对数变换前后偏度", f"{s1['outlier_summary']['skewness_raw_PM25']:.2f} → {s1['outlier_summary']['skewness_log1p_PM25']:.2f}", "保留高浓度观测，取 ln(1+浓度)", "分布", "#FFF7ED", "#C2410C"),
            ("OLS 残差 Durbin-Watson", f"{s3['ols_diagnostics']['Durbin_Watson_mean_station']:.3f}", f"LMM + AR(1) 变换后为 {s3['lmm_diagnostics']['AR1_post_DW']:.3f}", "站内均值", "#FEF2F2", "#B91C1C"),
            ("站内残差 Lag-1 ACF", f"{s3['ols_diagnostics']['Residual_ACF1_mean_station']:.3f}", "仅对相邻日配对计算", "OLS", "#FEF2F2", "#B91C1C"),
            ("主回归最大 VIF", f"{max(s2['vif_with_dewp'].values()):.1f} → {max(s2['vif_selected'].values()):.2f}", "剔除与温湿共线的露点 DEWP", "仍有共线性", "#ECFDF5", "#15803D"),
        ])

        render_section_heading(
            "activity",
            "数据质量与模型诊断",
            "从原始日均值到次日预报，比较观测时长、异常高值和变量选择对结果的影响。",
        )

        clean_tab, tab1, tab2, tab3, model_tab = st.tabs([
            "清洗前后", "站点时序与季节波动", "VIF 共线性与相关矩阵", "AR(1) 校正", "次日选模"])
        with clean_tab:
            render_cleaning(df, tables["raw"], s1, s3)
        with model_tab:
            show_forecast_selection(tables["folds"], s3)
        with tab1:
            sel_st = st.multiselect(
                "选择对比监测站点",
                options=meta["station_cn"].tolist(),
                default=["东四", "定陵", "古城"],
            )
            if not sel_st:
                render_science_note("请至少选择一个监测站以绘制月均 PM2.5 时序演变曲线。", warn=True)
            else:
                sub_df = valid_days(df[df.station_cn.isin(sel_st)])
                sub_df["ym"] = sub_df["date"].dt.to_period("M").astype(str)
                m_df = sub_df.groupby(["ym", "station_cn"], as_index=False)["PM25"].mean()
                fig_ts = px.line(
                    m_df, x="ym", y="PM25", color="station_cn", markers=True,
                    color_discrete_sequence=["#0F766E", "#DC2626", "#1E3A5F", "#D97706", "#2563EB"],
                    labels={"ym": "观测月份", "PM25": "月均 PM2.5 (μg/m³)", "station_cn": "监测站"},
                )
                style_plotly(fig_ts, height=420, title="选定国控监测站月均 PM2.5 长期演变（2013.03–2017.02）")
                st.plotly_chart(fig_ts, width="stretch")

        with tab2:
            c_l, c_r = st.columns([0.95, 1.15], gap="medium")
            with c_l:
                vif_keys = sorted(s2["vif_with_dewp"],key=s2["vif_with_dewp"].get,reverse=True)
                vif_plot_df = pd.DataFrame({
                    "特征": [FEAT_CN.get(k, k) for k in vif_keys],
                    "原始含DEWP": [s2["vif_with_dewp"].get(k, 0) for k in vif_keys],
                    "剔除DEWP后": [s2["vif_selected"].get(k, 0) for k in vif_keys],
                })
                fig_vif = go.Figure()
                fig_vif.add_trace(go.Bar(y=vif_plot_df["特征"], x=vif_plot_df["原始含DEWP"], name="含露点 DEWP", orientation="h", marker_color="#F87171"))
                fig_vif.add_trace(go.Bar(y=vif_plot_df["特征"], x=vif_plot_df["剔除DEWP后"], name="移除露点后", orientation="h", marker_color="#0F766E"))
                fig_vif.add_vline(x=10, line_dash="dash", line_color="#B91C1C")
                fig_vif.update_xaxes(type="log", range=[-.04, 2.3], tickvals=[1,2,5,10,20,50,100,200])
                fig_vif.update_yaxes(autorange="reversed")
                fig_vif.update_layout(barmode="group", legend=dict(x=.99, y=.04, xanchor="right", yanchor="bottom"))
                style_plotly(fig_vif, height=420, title="移除露点前后的 VIF（对数轴，虚线为 10）")
                st.plotly_chart(fig_vif, width="stretch")
            with c_r:
                corr = pd.read_csv(METRICS_DIR / "spearman_corr_matrix.csv", index_col=0)
                sub_c = ["PM25", "PM10", "NO2", "CO", "O3", "RH", "WSPM", "calm_ratio", "wind_v", "TEMP", "PRES"]
                cn_lbl = ["PM2.5", "PM10", "NO₂", "CO", "O₃", "湿度", "风速", "静风比", "南风v", "气温", "气压"]
                sub_m = corr.loc[sub_c, sub_c].copy()
                sub_m.index = cn_lbl
                sub_m.columns = cn_lbl
                fig_hm = px.imshow(sub_m, text_auto=".2f", color_continuous_scale="RdBu_r", zmin=-1, zmax=1)
                style_plotly(fig_hm, height=420, title="污染物与气象因子 Spearman 秩相关矩阵")
                st.plotly_chart(fig_hm, width="stretch")

        with tab3:
            render_science_note(
                f"OLS 站内一阶残差相关为 {s3['ols_diagnostics']['Residual_ACF1_mean_station']:.3f}。"
                f"AR(1) 变换后的混合模型残差相关为 {s3['lmm_diagnostics']['AR1_post_ACF1']:.3f}。"
                "表中标准误依赖模型假设，未显式建模同日跨站相关。"
            )
            ar1_disp = tables["lmm_ar1"].copy()
            ar1_disp["feature"] = ar1_disp["feature"].map(lambda k: FEAT_CN.get(k, k))
            ar1_disp.columns = ["协变量", "Pooled OLS β", "OLS SE", "LMM β", "LMM SE", "LMM+AR(1) β", "AR(1) SE", "模型内 p 值", "SE 放大倍数"]
            st.dataframe(ar1_disp, width="stretch", height=390)

    # ==========================================================
    # ==========================================================
    elif page == NAV_ITEMS[2]:
        norm_df = tables["norm_monthly"]
        ann_df = tables["annual_decomp"]
        tr_obs = s3["meteorological_normalisation_trends"]["observed"]
        tr_gam = s3["meteorological_normalisation_trends"]["gam_normalised"]
        tr_rf = s3["meteorological_normalisation_trends"]["rf_normalised"]
        last = ann_df.iloc[-1]
        bounds=tr_gam["sensitivity"][1]["percentile_95"]
        render_metric_strip([
            ("原始月均年斜率", f"{tr_obs['theil_sen_slope_ug_per_yr']:+.2f}", "单位 μg/m³/年", "观测", "#F1F5F9", "#475569"),
            ("GAM 归一化年斜率", f"{tr_gam['theil_sen_slope_ug_per_yr']:+.2f}", f"30 日分块 95% 条件区间 [{bounds[0]:.2f}, {bounds[1]:.2f}]", "μg/m³/年", "#ECFDF5", "#15803D"),
            ("RF 归一化年斜率", f"{tr_rf['theil_sen_slope_ug_per_yr']:+.2f}", "按全年气象与季节联合抽样", "μg/m³/年", "#F0FDFA", "#0F766E"),
            ("末年同比变化", f"{last.pm25_obs_yoy:+.2f}", f"天气项 {last.weather_yoy:+.2f}，残差 {last.unexplained_yoy:+.2f}", "μg/m³", "#FFF7ED", "#C2410C"),
        ])
        render_section_heading("wind","历史天气条件与 PM2.5 变化",
            "月度趋势按全年气候分布平均以剥离气象波动，年度分解采用同月气候基准以保留季节结构。")

        show_series = st.multiselect(
            "切换叠加曲线",
            ["原始观测月均 PM2.5", "GAM 气象归一化（全年气候基准）", "RF 气象归一化（Grange 2018 对照）"],
            default=["原始观测月均 PM2.5", "GAM 气象归一化（全年气候基准）", "RF 气象归一化（Grange 2018 对照）"],
            label_visibility="collapsed",
        )
        fig_norm = go.Figure()
        if "原始观测月均 PM2.5" in show_series:
            fig_norm.add_trace(go.Scatter(
                x=norm_df["ym"], y=norm_df["pm25_obs"], mode="lines+markers",
                name=f"原始观测 ({tr_obs['theil_sen_slope_ug_per_yr']:+.2f}/年)",
                line=dict(color="#94A3B8", width=1.6), marker=dict(size=4.5),
            ))
        if "GAM 气象归一化（全年气候基准）" in show_series:
            fig_norm.add_trace(go.Scatter(
                x=norm_df["ym"], y=norm_df["pm25_gam_norm"], mode="lines",
                name=f"GAM 气象归一化 ({tr_gam['theil_sen_slope_ug_per_yr']:+.2f}/年)",
                line=dict(color="#1E3A5F", width=3.2),
            ))
        if "RF 气象归一化（Grange 2018 对照）" in show_series:
            fig_norm.add_trace(go.Scatter(
                x=norm_df["ym"], y=norm_df["rf_norm_pm25"], mode="lines",
                name=f"RF 气象归一化 ({tr_rf['theil_sen_slope_ug_per_yr']:+.2f}/年)",
                line=dict(color="#0F766E", width=2.4, dash="dash"),
            ))
        fig_norm.update_layout(legend=dict(orientation="h", y=1.12, x=0))
        style_plotly(fig_norm, height=390)
        fig_norm.update_xaxes(title_text="观测月份")
        fig_norm.update_yaxes(title_text="全市平均 PM2.5 (μg/m³)")
        st.plotly_chart(fig_norm, width="stretch")

        c1, c2 = st.columns([1.02, 1.08], gap="medium")
        with c1:
            sub_a = ann_df.iloc[1:]
            fig_dec = go.Figure()
            for col,label,color in [("pm25_obs","观测","#1E3A5F"),("pm25_gam_seasonal_norm","标准天气","#0F766E"),
                                    ("weather","天气项","#DC2626"),("unexplained","残差","#64748B")]:
                fig_dec.add_trace(go.Bar(x=sub_a.obs_year,y=sub_a[col+"_yoy"],name=label,marker_color=color))
            fig_dec.add_hline(y=0, line_color="#334155", line_width=1)
            fig_dec.update_layout(barmode="group", legend=dict(orientation="h", y=-.18))
            style_plotly(fig_dec, height=360, title="与上一观测年度相比")
            fig_dec.update_yaxes(title_text="变化量 (μg/m³)")
            st.plotly_chart(fig_dec, width="stretch")

        with c2:
            reg_disp = tables["reg_comp"].copy()
            reg_disp.columns = ["模型", "层级", "R²(log)", "RMSE(log)", "MAE(log)", "R²(原空间)", "RMSE", "MAE", "AIC"]
            st.markdown('<div style="font-size:0.92rem;font-weight:700;color:#0F172A;margin-bottom:0.45rem;">同日回归模型对比（2016.03–2017.02）</div>', unsafe_allow_html=True)
            st.dataframe(reg_disp[["模型", "层级", "R²(原空间)", "RMSE", "MAE", "AIC"]], width="stretch", height=245)
            cv_disp = tables["rolling_cv"][["fold", "OLS_R2_log", "GAM_R2_log", "HGBR_R2_log"]].copy()
            cv_disp.columns = ["训练期扩窗验证折", "OLS 对数 R²", "GAM 对数 R²", "HistGB 对数 R²"]
            st.caption(f"前三年两折滚动验证：GAM 对数 R² 分别为 {cv_disp.iloc[0,2]:.4f} 与 {cv_disp.iloc[1,2]:.4f}，均稳定优于 OLS 基准。")

        render_section_heading(
            "activity",
            "GAM 气象关联与二维风场张量积曲面 te(u, v)",
            "曲线以东四站为参照，阴影为模型内点态 95% 区间。风速变化时同时调整风矢量与静风占比。",
        )
        g1, g2 = st.columns([1.0, 1.05], gap="medium")
        with g1:
            var_map = {"RH": "相对湿度 RH (%)", "WSPM": "平均风速 WSPM (m/s)", "TEMP": "日均气温 TEMP (°C)", "PRES": "气压 PRES (hPa)", "dayofyear": "年内季节周期 (天)"}
            var_pick = st.segmented_control("平滑协变量", options=list(var_map.keys()), format_func=lambda k: var_map[k].split(" ")[0], default="RH", label_visibility="collapsed") or "RH"
            c_obj = s3["gam_smooth_curves"][var_pick]
            fig_sp = go.Figure()
            fig_sp.add_trace(go.Scatter(
                x=c_obj["x"] + c_obj["x"][::-1],
                y=c_obj["ci_high_log"] + c_obj["ci_low_log"][::-1],
                fill="toself", fillcolor="rgba(15, 118, 110, 0.14)",
                line=dict(color="rgba(255,255,255,0)"), name="模型点态 95% 区间",
            ))
            fig_sp.add_trace(go.Scatter(x=c_obj["x"], y=c_obj["effect_log"], mode="lines", line=dict(color="#0F766E", width=2.8), name="GAM 平滑效应 s(x)"))
            fig_sp.add_hline(y=0, line_dash="dash", line_color="#94A3B8")
            style_plotly(fig_sp, height=370, title=f"{var_map[var_pick]} 对 ln(1+PM2.5) 的条件剖面")
            fig_sp.update_xaxes(title_text=var_map[var_pick])
            fig_sp.update_yaxes(title_text="对数浓度偏效应")
            st.plotly_chart(fig_sp, width="stretch")

        with g2:
            surf = s3["wind_tensor_surface"]
            fig_w = go.Figure(data=go.Contour(
                x=surf["u_grid"], y=surf["v_grid"], z=surf["pm25_grid"],
                colorscale="YlOrRd", contours=dict(coloring="heatmap", showlabels=True),
                colorbar=dict(title="PM2.5", thickness=12),
            ))
            fig_w.add_hline(y=0, line_dash="dot", line_color="rgba(255,255,255,0.8)")
            fig_w.add_vline(x=0, line_dash="dot", line_color="rgba(255,255,255,0.8)")
            style_plotly(fig_w, height=412, title="风场预测曲面（其他变量按训练集平均）")
            fig_w.update_xaxes(title_text="东西风分量 u (m/s, 正=西风)")
            fig_w.update_yaxes(title_text="南北风分量 v (m/s, 正=南风 / 负=北风)")
            st.plotly_chart(fig_w, width="stretch")

    # ==========================================================
    # 视图 4：次日预警与代价决策
    # ==========================================================
    elif page == NAV_ITEMS[3]:
        render_section_heading(
            "shield",
            "漏报和误报如何取舍？",
            "用 GAM-Logit 估计次日 PM2.5 超过 150 μg/m³ 的概率。代价按站点日计，复核量按日期汇总。",
        )

        t1, t2, t3 = st.tabs(["重污染二分类预警与代价决策", "四档浓度与联合 Wald 检验", "预警对照与区间校准"])
        with t1:
            r_slider = st.slider(
                "漏报相对误报的假设代价比 r",
                min_value=1.0, max_value=10.0, value=5.0, step=1.0,
            )
            p_star = 1.0 / (1.0 + r_slider)
            cost_tbl = tables["cost_tbl"]
            cost_row = cost_tbl.set_index("cost_ratio_FN_to_FP").loc[int(r_slider)]
            auc = tables["bin_comp"].loc[tables["bin_comp"].model.str.startswith("GAM-Logit"),"ROC_AUC"].iloc[0]

            render_metric_strip([
                ("理论阈值", f"{p_star:.3f}", "按 1/(1+r) 计算", f"r = {r_slider:.0f}", "#F0FDFA", "#0F766E"),
                ("重污染召回率", f"{cost_row.opt_recall:.1%}", f"默认阈值下为 {cost_row.default_05_recall:.1%}", f"漏报 {cost_row.FN:.0f}", "#ECFDF5", "#15803D"),
                ("预警精确率", f"{cost_row.opt_precision:.1%}", "每次发出预警后的命中比例", f"误报 {cost_row.FP:.0f}", "#EFF6FF", "#1D4ED8"),
                ("加权代价降幅", f"{cost_row.cost_reduction_pct:.1f}%", f"平均损失 {cost_row.default_05_cost:.3f} → {cost_row.opt_cost:.3f}", "站点日", "#FFF7ED", "#C2410C"),
            ])

            reference = cost_tbl.iloc[0]
            st.markdown(f"**值班复核量**　{cost_row.target_days:.0f} 个有记录的目标日中，至少一站报警的天数从阈值 0.5 时的 "
                        f"{reference.alert_days:.0f} 天变为 **{cost_row.alert_days:.0f} 天**，其中至少六站同时报警 "
                        f"{cost_row.six_station_days:.0f} 天。需复核 {cost_row.TP+cost_row.FP:.0f} 条站点预警。")
            cc1, cc2 = st.columns(2, gap="medium")
            with cc1:
                fig_roc = go.Figure()
                for mk, col, w in [("GAM-Logit", "#DC2626", 2.8), ("Logistic", "#0F766E", 2.0), ("HistGB", "#1E3A5F", 2.0), ("LDA", "#2563EB", 1.8)]:
                    fig_roc.add_trace(go.Scatter(x=s4["curves"]["roc"][mk]["fpr"], y=s4["curves"]["roc"][mk]["tpr"], mode="lines", name=mk, line=dict(color=col, width=w)))
                fig_roc.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", name="随机基准", line=dict(color="#CBD5E1", dash="dash")))
                fig_roc.update_layout(legend=dict(x=0.58, y=0.06, bgcolor="rgba(255,255,255,0.85)"))
                style_plotly(fig_roc, height=370, title=f"ROC 曲线对比（GAM-Logit AUC = {auc:.4f}）")
                fig_roc.update_xaxes(title_text="假阳性率 FPR")
                fig_roc.update_yaxes(title_text="真阳性率 / 召回率 TPR")
                st.plotly_chart(fig_roc, width="stretch")

            with cc2:
                dca = s4["curves"]["dca"]
                fig_dca = go.Figure()
                fig_dca.add_trace(go.Scatter(x=dca["thresholds"], y=dca["GAM-Logit"], mode="lines", name="GAM-Logit", line=dict(color="#DC2626", width=2.8)))
                fig_dca.add_trace(go.Scatter(x=dca["thresholds"], y=dca["HistGB"], mode="lines", name="HistGB", line=dict(color="#1E3A5F", width=2.0, dash="dash")))
                fig_dca.add_trace(go.Scatter(x=dca["thresholds"], y=dca["treat_all"], mode="lines", name="全部预警", line=dict(color="#94A3B8", dash="dot")))
                fig_dca.add_hline(y=0, line_color="#334155", line_width=1)
                fig_dca.add_vline(x=p_star, line_dash="dash", line_color="#B45309", annotation_text=f"当前阈值 p*={p_star:.2f}")
                fig_dca.update_layout(legend=dict(x=0.55, y=0.95, bgcolor="rgba(255,255,255,0.85)"))
                style_plotly(fig_dca, height=370, title="决策曲线分析 DCA（站点日净获益）")
                fig_dca.update_xaxes(title_text="预警概率阈值 pt")
                fig_dca.update_yaxes(title_text="净获益 Net Benefit", range=[-0.02, 0.13])
                st.plotly_chart(fig_dca, width="stretch")

            st.caption(f"重污染占比 {s4['test_heavy_rate_pct']:.2f}%。普通 Logistic 的平均精确率更高，Brier 更低。两者的 AUC 差值区间跨零。")
            st.dataframe(tables["bin_comp"].rename(columns={"PR_AUC":"AP"}), width="stretch")
            item = tables["binary_or"].set_index("feature").loc["log_PM25"]
            st.markdown(f"**浓度与风险**　另用 16 项变量拟合二元 Logistic。在其余变量固定时，当天 ln(1+PM2.5) "
                        f"升高一个训练标准差，次日重污染的优势比为 {item.OR_per_SD:.2f}，"
                        f"95% 区间为 [{item.OR_ci_low:.2f}, {item.OR_ci_high:.2f}]。优势指 p/(1−p)。")

        with t2:
            wald = s4["parallel_wald"]
            render_science_note(
                f"平行线联合 Wald 统计量为 {wald['wald']:.2f}，自由度 {wald['df']}，p = {wald['p_value']:.2e}。"
                f"按日期汇总得分并使用 {wald['lag_days']} 日 HAC 协方差。Bonferroni 校正后，"
                f"{wald['n_adjusted']}/{wald['features']} 项在 5% 水平上存在斜率差异。",
                warn=True,
            )
            wald_df = pd.DataFrame(wald["per_feature"])
            show_f = ["log_PM25", "WSPM", "wind_v", "RH", "heating_season", "TEMP", "PRES_change_1d", "CO"]
            sub_b = wald_df[wald_df["feature"].isin(show_f)].copy()
            sub_b["cn"] = sub_b["feature"].map(lambda k: FEAT_CN.get(k, k))

            b_col1, b_col2 = st.columns([1.15, 1.0], gap="medium")
            with b_col1:
                fig_br = go.Figure()
                for _, row in sub_b.iterrows():
                    fig_br.add_trace(go.Scatter(
                        x=[min(row["beta_ge1"], row["beta_ge2"], row["beta_ge3"]), max(row["beta_ge1"], row["beta_ge2"], row["beta_ge3"])],
                        y=[row["cn"], row["cn"]], mode="lines", line=dict(color="#CBD5E1", width=2.2), showlegend=False,
                    ))
                fig_br.add_trace(go.Scatter(x=sub_b["beta_ge1"], y=sub_b["cn"], mode="markers", name="阈值≥1 (良+)", marker=dict(color="#15803D", size=9)))
                fig_br.add_trace(go.Scatter(x=sub_b["beta_ge2"], y=sub_b["cn"], mode="markers", name="阈值≥2 (轻中度+)", marker=dict(color="#D97706", size=9, symbol="square")))
                fig_br.add_trace(go.Scatter(x=sub_b["beta_ge3"], y=sub_b["cn"], mode="markers", name="阈值≥3 (重度+)", marker=dict(color="#DC2626", size=10, symbol="triangle-up")))
                fig_br.add_vline(x=0, line_dash="dash", line_color="#94A3B8")
                fig_br.update_layout(legend=dict(orientation="h", y=-0.25))
                style_plotly(fig_br, height=370, title="联合 Wald 检验 · 各阈值累积 Logit 斜率漂移")
                fig_br.update_xaxes(title_text="标准化回归斜率 β")
                st.plotly_chart(fig_br, width="stretch")

            with b_col2:
                st.markdown('<div style="font-size:0.92rem;font-weight:700;color:#0F172A;margin-bottom:0.45rem;">4 级序次预警模型综合对照</div>', unsafe_allow_html=True)
                st.dataframe(tables["ord_comp"], width="stretch", height=307)
                st.caption("表末两行将判别分析同样限制在 16 项核心输入：放宽平行线约束后多项 Logistic 显著优于有序 Logit 且宏 AUC 最高，同特征 LDA 则取得最优准确率、宏 F1 与 RPS。")
        with t3:
            render_comparison(tables, int(r_slider), meta)

    # ==========================================================
    # ==========================================================
    else:
        render_section_heading("sliders","历史观测回放与气象情景模拟",
            "选择真实站点日作基准。可调整当天的风速、湿度和污染物浓度。四档概率、浓度和分位数来自同一预报分布。")
        reg_art, X_reg_design = load_inference_engines()
        ranges = s3["forecast_interval"]["coverage_by_group"]
        render_science_note(f"次日浓度模型为 {reg_art['forecast_name']}。第 10–90 分位区间在留出年覆盖 {ranges['all']['coverage']:.1%}，"
            f"实际重污染日仅覆盖 {ranges['above150']['coverage']:.1%}。此处回放 2016 至 2017 年的站点记录。",warn=True)
        available,options = scenario_pool(df,reg_art["forecast_features"])
        preset_name = st.segmented_control("历史情景",list(options),default=list(options)[0]) or list(options)[0]
        base = available[options[preset_name]]
        col_in,col_out = st.columns([.95,1.32],gap="large")
        with col_in:
            stations = dict(zip(meta.station,meta.station_cn))
            station = st.selectbox("监测站点",sorted(base.station.unique()),format_func=stations.get)
            choose = base[base.station==station].set_index("date").sort_index()
            day = st.selectbox("输入日期",choose.index.tolist(),format_func=lambda t:t.strftime("%Y-%m-%d"))
            original = choose.loc[day]
            row = {k:v for k,v in original.items() if not k.startswith("target_") and not k.endswith("_next")}
            st.caption("只调整所选当日输入。过去浓度和其他污染物沿用历史记录。")
            with st.expander("数据来源和历史输入"):
                st.write(f"该站当日有效 {int(original.PM25_valid_hrs)} 小时。昨日浓度 {original.PM25_lag1:.2f}，"
                         f"此前 3 日、7 日均值分别为 {original.PM25_roll3_mean:.2f} 和 {original.PM25_roll7_mean:.2f} μg/m³。")
                st.write("预设按输入日条件筛选，同时要求次日实测有效。按站点代码和日期排序，默认取第一条。"
                         "次日实测只用于核对，模型不读取未来浓度。更改风速或风向时会同步更新风分量。")
            custom = st.checkbox("调整情景输入",key="custom_inputs")
            if custom:
                key = f"{station}-{day.date()}"
                for field,label,lim in [("PM25","PM2.5",650.),("TEMP","气温 °C",45.),("RH","湿度 %",100.),
                                        ("PRES","气压 hPa",1060.),("WSPM","风速 m/s",12.),("RAIN","降雨 mm",300.),
                                        ("calm_ratio","静风比例",1.),("TEMP_range","日温差 °C",50.)]:
                    low = {"TEMP":-40.,"PRES":900.}.get(field,0.)
                    row[field] = st.number_input(label,low,max(lim,float(original[field])),float(original[field]),
                                                  step=.01 if field=="calm_ratio" else .1,key=key+field)
                wd = st.selectbox("风向",["保留观测风向"]+list(WD_TO_DEG),key=key+"wd")
                if wd in WD_TO_DEG:
                    rad=np.deg2rad(WD_TO_DEG[wd])
                    row["wind_u"],row["wind_v"]=-row["WSPM"]*np.sin(rad),-row["WSPM"]*np.cos(rad)
                elif row["WSPM"]!=original.WSPM:
                    scale=row["WSPM"]/max(original.WSPM,1e-6)
                    row["wind_u"]*=scale
                    row["wind_v"]*=scale
                for var,logvar in [("PM25","log_PM25"),("RAIN","log_rain")]:
                    if row[var]!=original[var]:
                        row[logvar]=np.log1p(row[var])
                for var,delta in [("PM25","PM25_diff_1d"),("TEMP","TEMP_change_1d"),("PRES","PRES_change_1d")]:
                    row[delta]+=row[var]-original[var]
            st.caption(f"当日 PM2.5 {row['PM25']:.1f} μg/m³，湿度 {row['RH']:.1f}%，风速 {row['WSPM']:.1f} m/s")
            policy_r=st.slider("假设代价比 r",1,10,5)
        wind_u,wind_v=row["wind_u"],row["wind_v"]
        sim_df=pd.DataFrame([row])

        sim_reg = sim_df.copy()
        for col, (lo, hi) in reg_art["train_clip_bounds"].items():
            sim_reg[col] = sim_reg[col].clip(lo, hi)
        Xg_reg = patsy.build_design_matrices([X_reg_design], sim_reg, return_type="dataframe")[0]
        eta_reg = float((Xg_reg.values @ reg_art["gam_params"]).ravel()[0])
        gam_met_pm25 = float(np.clip(np.exp(eta_reg) * reg_art["gam_smear"] - 1.0, 0.0, None))

        point, low, high, probs=distribution(reg_art,sim_df)
        fc_pm25, fc_low, fc_high, p4=point[0],low[0],high[0],probs[0]
        p_heavy=p4[-1]
        p_star=1/(1+policy_r)
        lv=PM_LEVELS[int(np.argmax(p4))]
        status_label,status_icon=("触发模拟预警",ICONS["alert"]) if p_heavy>=p_star else ("未触发预警",ICONS["check"])
        adv=[("预测日期",str((day+pd.Timedelta(days=1)).date())),
             ("输入来源","修改后的假设条件" if custom else "历史观测与滞后特征"),
             ("判定口径","次日 PM2.5 日均浓度超过 150 μg/m³")]


        with col_out:
            adv_html = "".join(f'<div class="advisory-item"><strong>{t}</strong>{d}</div>' for t, d in adv)
            st.markdown(
                f"""
                <div class="forecast-hero" style="border-color:{lv['border']};">
                    <div class="forecast-hero-top" style="background:{lv['bg']};color:{lv['color']};">
                        <div>
                            <div style="font-size:0.78rem;font-weight:600;opacity:0.9;">次日预期日均 PM2.5（第 10–90 分位 {fc_low:.0f}–{fc_high:.0f} μg/m³）</div>
                            <div class="forecast-big-num">{fc_pm25:.1f}<span class="forecast-unit">μg/m³</span></div>
                        </div>
                        <div style="text-align:right;">
                            <div class="forecast-badge" style="background:{lv['color']};color:#FFFFFF;">{status_icon}<span>{status_label}</span></div>
                            <div style="font-size:0.80rem;font-weight:600;margin-top:0.35rem;font-variant-numeric:tabular-nums;">
                                概率最高的档位 {lv['name']} · 重污染概率 {p_heavy*100:.1f}% (阈值 {p_star*100:.1f}%)
                            </div>
                        </div>
                    </div>
                    <div class="forecast-hero-body">
                        <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.82rem;color:#475569;margin-bottom:0.3rem;font-variant-numeric:tabular-nums;">
                            <span><strong>同日 GAM 条件估计 </strong><span style="color:#0F172A;font-weight:700;">{gam_met_pm25:.1f} μg/m³</span></span>
                            <span>风矢量 (u, v) = ({wind_u:+.2f}, {wind_v:+.2f}) m/s</span>
                        </div>
                        <div class="advisory-grid">{adv_html}</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            if custom:
                st.caption("已进入假设情景。修改后的条件没有对应的真实次日结果，不评分。")
                st.caption("情景模拟同步更新岭回归次日预测分布与同日 GAM 气象条件估计。")
            else:
                observed = original.PM25_next
                verdict = ("命中" if observed>150 else "误报") if p_heavy>=p_star else ("漏报" if observed>150 else "正确排除")
                render_science_note(f"次日实测 {observed:.2f} μg/m³，绝对误差 {abs(observed-fc_pm25):.2f} μg/m³。"
                                    f"按 r={policy_r} 回放为{verdict}。",warn=verdict in ("误报","漏报"))
                paired = tables["paired"]
                other = paired.loc[(paired.station == station) & (paired.date == day.strftime("%Y-%m-%d"))].iloc[0]
                decision = "触发预警" if other.probability >= p_star else "不触发预警"
                st.caption(
                    f"上方分布由岭回归经验残差生成（12 组分层校准区间为 {other.group_lower:.0f}–{other.group_upper:.0f} μg/m³）。"
                    f"同一站点日按当前 r={policy_r}（阈值 {p_star:.1%}）对照：预警页 GAM-Logit 概率为 {other.probability:.1%}（{decision}），二元 Logistic 为 {other.logistic:.1%}。"
                )
            grade_names = ["优 (≤35)", "良 (35–75)", "轻中度 (75–150)", "重度+ (>150)"]
            grade_cols = [x["color"] for x in PM_LEVELS]
            fig_p4 = go.Figure(go.Bar(
                y=grade_names,
                x=p4 * 100.0,
                orientation="h",
                marker_color=grade_cols,
                text=[f"{v:.1f}%" for v in p4 * 100.0],
                textposition="outside",
                textfont=dict(size=12, color="#0F172A"),
            ))
            fig_p4.update_yaxes(autorange="reversed")
            style_plotly(fig_p4, height=300, title="次日 PM2.5 四档概率")
            fig_p4.update_xaxes(title_text="预测概率 (%)", range=[0, max(float(p4.max()) * 100 + 18, 40)])
            st.plotly_chart(fig_p4, width="stretch")


if __name__ == "__main__":
    main()
