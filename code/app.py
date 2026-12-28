# -*- coding: utf-8 -*-
"""
app.py
《北京空气质量时空归因与重污染推演平台》交互式原型系统（Streamlit）
设计灵感融合：IQAir AirVisual（功能性 AQI 色彩语义与预报风险卡）、AQICN（站点空间排行榜与地图主视图）、
OpenAQ / Copernicus CAMS（开放科学透明度与克制精准的观测台排版）。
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

st.set_page_config(
    page_title="北京空气质量时空归因与重污染推演平台",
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

# 中国 GB 3095-2012 功能性 AQI 色阶（参考 IQAir / AQICN 语义体系）
AQI_LEVELS = [
    {"grade": 0, "name": "优", "range": "≤ 35", "color": "#15803D", "bg": "#ECFDF5", "border": "#A7F3D0"},
    {"grade": 1, "name": "良", "range": "35–75", "color": "#B45309", "bg": "#FFFBEB", "border": "#FDE68A"},
    {"grade": 2, "name": "轻中度污染", "range": "75–150", "color": "#C2410C", "bg": "#FFF7ED", "border": "#FDBA74"},
    {"grade": 3, "name": "重度及以上", "range": "> 150", "color": "#B91C1C", "bg": "#FEF2F2", "border": "#FCA5A5"},
]

# 统一线性 SVG 图标库（1.75px 描边，杜绝 Emoji 替代图标系统）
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
    "PRES": "海平面气压 PRES",
    "PRES_change_1d": "24h 气压变化",
    "log_rain": "对数降水量",
    "heating_season": "集中供暖季",
    "time_year": "长期趋势(年)",
    "DEWP": "露点温度 DEWP",
}


def aqi_meta(pm25: float):
    if pm25 <= 35:
        return AQI_LEVELS[0]
    if pm25 <= 75:
        return AQI_LEVELS[1]
    if pm25 <= 150:
        return AQI_LEVELS[2]
    return AQI_LEVELS[3]


def inject_design_system():
    """注入大气观测台风格设计系统 CSS（克制边界、等宽数字、统一组件质感、无左竖条装饰）。"""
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

        /* 顶部观测台页眉（干净纯白表面，无廉价渐变条） */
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

        /* 统一遥测指标卡（全边框，无左竖条，等宽数字） */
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

        /* 站点实时排行行（AQICN 风格视觉化排名，替代平庸纯表格） */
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

        /* IQAir 风格情景推演风险总览卡 */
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
    """为所有 Plotly 图表施加统一的观测台纯净风格。"""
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

    tables = {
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
    df_all = pd.read_csv(DATA_DIR / "beijing_daily_modeling.csv", parse_dates=["date"])
    reg_art = joblib.load(MODELS_DIR / "regression_artifacts.joblib")
    cls_art = joblib.load(MODELS_DIR / "classification_artifacts.joblib")

    tr_reg = df_all[df_all["split"] == "train"].dropna(subset=["PRES_change_1d", "log_PM25"]).copy()
    X_reg_design = patsy.dmatrix(reg_art["gam_formula"], tr_reg, return_type="dataframe").design_info

    tr_cls = df_all[df_all["split"] == "train"].dropna(subset=["PRES_change_1d", "PM25_diff_1d", "heavy_poll_next"]).copy()
    X_cls_design = patsy.dmatrix(cls_art["gam_cls_formula"], tr_cls, return_type="dataframe").design_info

    return reg_art, cls_art, X_reg_design, X_cls_design


def render_topbar():
    chips = "".join(
        f'<span class="aqi-chip" style="background:{lv["bg"]};color:{lv["color"]};border-color:{lv["border"]};">'
        f'<span class="aqi-dot" style="background:{lv["color"]};"></span>{lv["name"]} {lv["range"]}</span>'
        for lv in AQI_LEVELS
    )
    st.markdown(
        f"""
        <div class="obs-topbar">
            <div class="obs-brand">
                <div class="obs-logo-box">{ICONS["brand"]}</div>
                <div>
                    <div class="obs-title">北京空气质量时空归因与重污染推演平台</div>
                    <p class="obs-sub">UCI 北京 12 国控站观测面板（2013–2017） · GAM 风场张量积 · LMM+AR(1) · 气象归一化 · 序次代价决策</p>
                </div>
            </div>
            <div class="aqi-scale-strip">{chips}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_station_leaderboard(map_df):
    """AQICN 风格视觉化 12 站点排名榜（含比例条、PM2.5 均值与 LMM 偏离徽章）。"""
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
        f'<div class="rank-header"><span>12 监测站浓度与空间本底榜</span>'
        f'<span style="font-size:0.72rem;color:#64748B;font-weight:500;">PM2.5 · LMM</span></div>'
        f'{"".join(rows_html)}'
        f'</div>',
        unsafe_allow_html=True,
    )


def main():
    inject_design_system()
    df, meta, s1, s2, s3, s4, tables = load_data_and_metrics()
    render_topbar()

    NAV_ITEMS = [
        "空间总览与 GIS 监测网",
        "数据诊断与假设检验台",
        "气象归一化与减排归因",
        "次日预警与代价决策",
        "极端气象交互推演沙盘",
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
                <div>数据来源：UCI PRSA（CC BY 4.0）</div>
                <div>样本规模：420,768 小时 → 17,532 站点日</div>
                <div>空间覆盖：12 个国控监测站（4 功能区）</div>
                <div>开源体积：{s1['total_data_size_mb']} MB（严格 ≤ 10 MB）</div>
                <div>验证协议：2013–2016 训练 / 2016–2017 外推</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            """
            <div class="rail-card">
                <div class="rail-card-title">GB 3095-2012 分级标准</div>
                <div><span style="color:#15803D;font-weight:700;">●</span> 优：PM2.5 ≤ 35 μg/m³</div>
                <div><span style="color:#B45309;font-weight:700;">●</span> 良：35 – 75 μg/m³</div>
                <div><span style="color:#C2410C;font-weight:700;">●</span> 轻中度：75 – 150 μg/m³</div>
                <div><span style="color:#B91C1C;font-weight:700;">●</span> 重度及以上：&gt; 150 μg/m³</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    # ==========================================================
    # 视图 1：空间总览与 GIS 监测网（Map-First + AQICN 站点榜）
    # ==========================================================
    if page == NAV_ITEMS[0]:
        tr_gam = s3["meteorological_normalisation_trends"]["gam_normalised"]
        r5_row = tables["cost_tbl"][tables["cost_tbl"]["cost_ratio_FN_to_FP"] == 5].iloc[0]
        gam_r2 = tables["reg_comp"].loc[tables["reg_comp"]["model"].str.contains("GAM"), "R2_orig"].iloc[0]
        gam_auc = tables["bin_comp"].loc[tables["bin_comp"]["model"].str.contains("GAM-Logit"), "ROC_AUC"].iloc[0]

        render_metric_strip([
            ("全市日均 PM2.5", f"{s2['overall']['pm25_mean']} μg/m³", f"重污染 (>150) 天数占比 {s2['overall']['heavy_poll_pct']}%", "轻中度", "#FFF7ED", "#C2410C"),
            ("气象归一化减排", f"{tr_gam['theil_sen_slope_ug_per_yr']:+.2f} μg/m³/年", f"Mann-Kendall p = {tr_gam['mann_kendall']['p_value']:.2e}", "显著下降", "#ECFDF5", "#15803D"),
            ("GAM 跨年外推 R²", f"{gam_r2:.4f}", "超越 OLS (0.640) 与黑盒 RF (0.562)", "原空间最优", "#F0FDFA", "#0F766E"),
            ("重污染预警 AUC", f"{gam_auc:.4f}", f"r=5 代价优化降本 {r5_row['cost_reduction_pct']:.1f}%", "校准 1.02", "#EFF6FF", "#1D4ED8"),
        ])

        render_section_heading(
            "map",
            "北京 12 国控监测站空间异质性交互地图",
            "按功能区呈现显著“南高北低、城高郊低”梯度（ANOVA F = 22.42, p < 10⁻⁴⁵）；悬浮站点查看详细统计指标。",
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
                # 离线高精矢量空间底图（含北京中心同心环路、北部燕山清洁带与 12 站精准地理坐标，零网络依赖、答辩永不白屏）
                fig_map = go.Figure()
                # 北部山区/清洁生态带背景区（纬度 > 40.18）
                fig_map.add_hrect(y0=40.18, y1=40.42, fillcolor="rgba(15, 118, 110, 0.055)", line_width=0)
                fig_map.add_annotation(x=116.10, y=40.395, text="北部燕山 / 军都山清洁生态对照带", showarrow=False, font=dict(size=10.5, color="#0F766E"), xanchor="left")
                fig_map.add_annotation(x=116.10, y=39.812, text="华北平原偏南风区域输送通道 ↑", showarrow=False, font=dict(size=10.2, color="#B91C1C"), xanchor="left")

                # 绘制天安门中心与 10 km / 25 km / 45 km 环路距离等值圈（经纬度近似换算：1°lat≈111km, 1°lon≈85km）
                theta = np.linspace(0, 2 * np.pi, 120)
                c_lon, c_lat = 116.397, 39.908
                for r_km, lbl in [(10, "五环/10km"), (25, "六环/25km"), (45, "远郊/45km")]:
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
    # 视图 2：数据诊断与假设检验台（OpenAQ 透明科学风格）
    # ==========================================================
    elif page == NAV_ITEMS[1]:
        render_metric_strip([
            ("偏度治理 (对数变换)", f"{s1['outlier_summary']['skewness_raw_PM25']:.2f} → {s1['outlier_summary']['skewness_log1p_PM25']:.2f}", "保留真实重霾日 + Smearing 纠偏", "厚尾校正", "#FFF7ED", "#C2410C"),
            ("OLS 残差 Durbin-Watson", f"{s3['ols_diagnostics']['Durbin_Watson_mean_station']:.3f}", f"Prais-Winsten AR(1) 后恢复至 {s3['lmm_diagnostics']['AR1_post_DW']:.3f}", "强正自相关", "#FEF2F2", "#B91C1C"),
            ("站内残差 Lag-1 ACF", f"{s3['ols_diagnostics']['Residual_ACF1_mean_station']:.3f}", "Ljung-Box Q₁ = 193.0 (p < 10⁻⁴³)", "拒绝独立假设", "#FEF2F2", "#B91C1C"),
            ("最大 VIF 共线性治理", f"{max(s2['vif_with_dewp'].values()):.1f} → {max(s2['vif_selected'].values()):.2f}", "剔除与温湿共线的露点 DEWP", "全变量 < 10", "#ECFDF5", "#15803D"),
        ])

        render_section_heading(
            "activity",
            "经典统计假设违背诊断工作台",
            "逐项核查偏态、多重共线性、空间异质性与残差时间自相关，清晰呈现为何必须从 OLS 升级至 GAM 与 LMM+AR(1)。",
        )

        tab1, tab2, tab3 = st.tabs(["站点时序与季节波动", "VIF 共线性与相关矩阵", "AR(1) 误差校正与标准误对比"])
        with tab1:
            sel_st = st.multiselect(
                "选择对比监测站点",
                options=meta["station_cn"].tolist(),
                default=["东四", "定陵", "古城"],
            )
            if not sel_st:
                render_science_note("请至少选择一个监测站以绘制月均 PM2.5 时序演变曲线。", warn=True)
            else:
                sub_df = df[df["station_cn"].isin(sel_st)].copy()
                sub_df["ym"] = sub_df["date"].dt.to_period("M").astype(str)
                m_df = sub_df.groupby(["ym", "station_cn"], as_index=False)["PM25"].mean()
                fig_ts = px.line(
                    m_df, x="ym", y="PM25", color="station_cn", markers=True,
                    color_discrete_sequence=["#0F766E", "#DC2626", "#1E3A5F", "#D97706", "#2563EB"],
                    labels={"ym": "观测月份", "PM25": "月均 PM2.5 (μg/m³)", "station_cn": "监测站"},
                )
                fig_ts.add_hline(y=75, line_dash="dot", line_color="#B45309", annotation_text="良/轻度污染线 (75)")
                fig_ts.add_hline(y=150, line_dash="dash", line_color="#B91C1C", annotation_text="重污染线 (150)")
                style_plotly(fig_ts, height=420, title="选定国控监测站月均 PM2.5 长期演变（2013.03–2017.02）")
                st.plotly_chart(fig_ts, width="stretch")

        with tab2:
            c_l, c_r = st.columns([0.95, 1.15], gap="medium")
            with c_l:
                vif_keys = ["DEWP", "TEMP", "RH", "WSPM", "PRES", "calm_ratio", "wind_u", "wind_v", "TEMP_range", "log_rain", "time_year"]
                vif_plot_df = pd.DataFrame({
                    "特征": [FEAT_CN.get(k, k) for k in vif_keys],
                    "原始含DEWP": [s2["vif_with_dewp"].get(k, 0) for k in vif_keys],
                    "剔除DEWP后": [s2["vif_selected"].get(k, 0) for k in vif_keys],
                })
                fig_vif = go.Figure()
                fig_vif.add_trace(go.Bar(y=vif_plot_df["特征"], x=vif_plot_df["原始含DEWP"], name="含露点 DEWP", orientation="h", marker_color="#F87171"))
                fig_vif.add_trace(go.Bar(y=vif_plot_df["特征"], x=vif_plot_df["剔除DEWP后"], name="治理后保留集", orientation="h", marker_color="#0F766E"))
                fig_vif.add_vline(x=10, line_dash="dash", line_color="#B91C1C", annotation_text="VIF=10 警戒线")
                fig_vif.update_xaxes(type="log")
                fig_vif.update_yaxes(autorange="reversed")
                fig_vif.update_layout(barmode="group", legend=dict(orientation="h", y=1.10))
                style_plotly(fig_vif, height=420, title="多重共线性 VIF 治理前后对比（对数坐标）")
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
                f"<strong>核心诊断结论：</strong>OLS 站内残差一阶自相关高达 ρ̂ = {s3['lmm_diagnostics']['AR1_rho_hat']:.3f}（DW = {s3['ols_diagnostics']['Durbin_Watson_mean_station']:.2f}）。"
                f"经 Prais-Winsten AR(1) 广义最小二乘变换后，残差 DW 恢复至 <strong>{s3['lmm_diagnostics']['AR1_post_DW']:.2f}</strong>（ACF₁ 降至 {s3['lmm_diagnostics']['AR1_post_ACF1']:.3f}），"
                f"慢变政策协变量（长期趋势 time_year、供暖季 heating_season）的标准误得到有效修正，杜绝虚高 t 统计量。"
            )
            ar1_disp = tables["lmm_ar1"].copy()
            ar1_disp["feature"] = ar1_disp["feature"].map(lambda k: FEAT_CN.get(k, k))
            ar1_disp.columns = ["协变量", "Pooled OLS β", "OLS SE", "LMM β", "LMM SE", "LMM+AR(1) β", "AR(1) SE", "AR(1) p值", "SE 放大倍数"]
            st.dataframe(ar1_disp, width="stretch", height=390)

    # ==========================================================
    # 视图 3：气象归一化与减排归因（Copernicus CAMS 观测风格）
    # ==========================================================
    elif page == NAV_ITEMS[2]:
        norm_df = tables["norm_monthly"]
        ann_df = tables["annual_decomp"]
        tr_obs = s3["meteorological_normalisation_trends"]["observed"]
        tr_gam = s3["meteorological_normalisation_trends"]["gam_normalised"]
        tr_rf = s3["meteorological_normalisation_trends"]["rf_normalised"]
        y4_e = float(ann_df.loc[3, "emission_change_vs_Y1"])
        y4_w = float(ann_df.loc[3, "weather_change_vs_Y1"])

        render_metric_strip([
            ("原始观测月均斜率", f"{tr_obs['theil_sen_slope_ug_per_yr']:+.2f} μg/m³/年", f"Mann-Kendall p = {tr_obs['mann_kendall']['p_value']:.3f}", "统计不显著", "#F1F5F9", "#475569"),
            ("GAM 气象归一化斜率", f"{tr_gam['theil_sen_slope_ug_per_yr']:+.2f} μg/m³/年", f"95% CI [{tr_gam['ci_low']:.2f}, {tr_gam['ci_high']:.2f}]", "p < 1e-4", "#ECFDF5", "#15803D"),
            ("RF 归一化对照 (Grange 18)", f"{tr_rf['theil_sen_slope_ug_per_yr']:+.2f} μg/m³/年", f"Mann-Kendall p = {tr_rf['mann_kendall']['p_value']:.2e}", "方向一致", "#F0FDFA", "#0F766E"),
            ("16–17 气象 / 减排", f"{y4_w:+.1f} / {y4_e:+.1f}", "不利静稳 (+3.1) 掩盖真实减排 (-12.5)", "呼应 Zhang 17", "#FFF7ED", "#C2410C"),
        ])

        render_section_heading(
            "wind",
            "“气象归一化”真实人为减排轨迹（剥离老天帮忙与天气噪声）",
            "通过 B = 200 次历史气象协变量 Monte Carlo 重抽样（原空间无偏期望），剥离跨年与季节气象波动，对比原始观测与真实人为减排趋势。",
        )

        show_series = st.multiselect(
            "切换叠加曲线",
            ["原始观测月均 PM2.5", "GAM 气象归一化（真实人为减排）", "RF 气象归一化（Grange 2018 对照）"],
            default=["原始观测月均 PM2.5", "GAM 气象归一化（真实人为减排）", "RF 气象归一化（Grange 2018 对照）"],
            label_visibility="collapsed",
        )
        fig_norm = go.Figure()
        if "原始观测月均 PM2.5" in show_series:
            fig_norm.add_trace(go.Scatter(
                x=norm_df["ym"], y=norm_df["pm25_obs"], mode="lines+markers",
                name=f"原始观测 ({tr_obs['theil_sen_slope_ug_per_yr']:+.2f}/年, p={tr_obs['mann_kendall']['p_value']:.3f})",
                line=dict(color="#94A3B8", width=1.6), marker=dict(size=4.5),
            ))
        if "GAM 气象归一化（真实人为减排）" in show_series:
            fig_norm.add_trace(go.Scatter(
                x=norm_df["ym"], y=norm_df["pm25_gam_norm"], mode="lines",
                name=f"GAM 气象归一化 ({tr_gam['theil_sen_slope_ug_per_yr']:+.2f}/年, p<1e-4)",
                line=dict(color="#1E3A5F", width=3.2),
            ))
        if "RF 气象归一化（Grange 2018 对照）" in show_series:
            fig_norm.add_trace(go.Scatter(
                x=norm_df["ym"], y=norm_df["rf_norm_pm25"], mode="lines",
                name=f"RF 气象归一化 ({tr_rf['theil_sen_slope_ug_per_yr']:+.2f}/年, p<1e-8)",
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
            fig_dec.add_trace(go.Bar(x=sub_a["obs_year"], y=sub_a["total_change_vs_Y1"], name="观测总变化", marker_color="#1E3A5F", text=[f"{v:+.1f}" for v in sub_a["total_change_vs_Y1"]], textposition="outside"))
            fig_dec.add_trace(go.Bar(x=sub_a["obs_year"], y=sub_a["emission_change_vs_Y1"], name="真实人为减排", marker_color="#0F766E", text=[f"{v:+.1f}" for v in sub_a["emission_change_vs_Y1"]], textposition="outside"))
            fig_dec.add_trace(go.Bar(x=sub_a["obs_year"], y=sub_a["weather_change_vs_Y1"], name="气象异常扰动", marker_color="#DC2626", text=[f"{v:+.1f}" for v in sub_a["weather_change_vs_Y1"]], textposition="outside"))
            fig_dec.add_hline(y=0, line_color="#334155", line_width=1)
            fig_dec.update_layout(barmode="group", legend=dict(orientation="h", y=1.14))
            style_plotly(fig_dec, height=360, title="年度变化归因分解（相对 2013–2014 基准年）")
            fig_dec.update_yaxes(title_text="变化量 (μg/m³)")
            st.plotly_chart(fig_dec, width="stretch")

        with c2:
            reg_disp = tables["reg_comp"].copy()
            reg_disp.columns = ["模型", "层级", "R²(log)", "RMSE(log)", "MAE(log)", "R²(原空间)", "RMSE", "MAE", "AIC"]
            st.markdown('<div style="font-size:0.92rem;font-weight:700;color:#0F172A;margin-bottom:0.45rem;">三层回归模型独立跨年测试集对照（2016.03–2017.02）</div>', unsafe_allow_html=True)
            st.dataframe(reg_disp[["模型", "层级", "R²(原空间)", "RMSE", "MAE", "AIC"]], width="stretch", height=325)

        render_section_heading(
            "activity",
            "GAM 非线性气象机理与二维风场张量积曲面 te(u, v)",
            "可解释统计模型直接输出带 95% 置信带的连续非线性剂量-反应曲线与二维风向风速清除曲面。",
        )
        g1, g2 = st.columns([1.0, 1.05], gap="medium")
        with g1:
            var_map = {"RH": "相对湿度 RH (%)", "WSPM": "平均风速 WSPM (m/s)", "TEMP": "日均气温 TEMP (°C)", "PRES": "海平面气压 PRES (hPa)", "dayofyear": "年内季节周期 (天)"}
            var_pick = st.segmented_control("平滑协变量", options=list(var_map.keys()), format_func=lambda k: var_map[k].split(" ")[0], default="RH", label_visibility="collapsed") or "RH"
            c_obj = s3["gam_smooth_curves"][var_pick]
            fig_sp = go.Figure()
            fig_sp.add_trace(go.Scatter(
                x=c_obj["x"] + c_obj["x"][::-1],
                y=c_obj["ci_high_log"] + c_obj["ci_low_log"][::-1],
                fill="toself", fillcolor="rgba(15, 118, 110, 0.14)",
                line=dict(color="rgba(255,255,255,0)"), name="95% 置信带",
            ))
            fig_sp.add_trace(go.Scatter(x=c_obj["x"], y=c_obj["effect_log"], mode="lines", line=dict(color="#0F766E", width=2.8), name="GAM 平滑效应 s(x)"))
            fig_sp.add_hline(y=0, line_dash="dash", line_color="#94A3B8")
            style_plotly(fig_sp, height=370, title=f"{var_map[var_pick]} 对 ln(1+PM2.5) 的偏依赖样条")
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
            style_plotly(fig_w, height=412, title="二维风场张量积曲面 te(wind_u, wind_v)")
            fig_w.update_xaxes(title_text="东西风分量 u (m/s, 正=西风)")
            fig_w.update_yaxes(title_text="南北风分量 v (m/s, 正=南风输送 / 负=北风清除)")
            st.plotly_chart(fig_w, width="stretch")

    # ==========================================================
    # 视图 4：次日预警与代价决策
    # ==========================================================
    elif page == NAV_ITEMS[3]:
        render_section_heading(
            "shield",
            "次日空气质量分类预警与非对称代价敏感阈值优化",
            "严格基于当日可观测状态预测次日重污染（>150 μg/m³）及 4 级序次等级，兼顾区分度、概率校准与社会治理净获益。",
        )

        t1, t2 = st.tabs(["重污染二分类预警与代价决策", "4 级序次预警与 Brant 平行线检验"])
        with t1:
            r_slider = st.slider(
                "调整漏报重污染健康损失 / 误报应急停产成本比  r = C_FN / C_FP（环保政策推荐基准 r = 5）",
                min_value=1.0, max_value=10.0, value=5.0, step=1.0,
            )
            p_star = 1.0 / (1.0 + r_slider)
            cost_tbl = tables["cost_tbl"]
            near_row = cost_tbl.iloc[(cost_tbl["cost_ratio_FN_to_FP"] - r_slider).abs().argsort()[:1]].iloc[0]

            render_metric_strip([
                ("贝叶斯最优阈值 p*", f"{p_star:.3f}", f"公式 p* = 1 / (1 + {r_slider:.0f})，对比默认 0.500", f"r = {r_slider:.0f}:1", "#F0FDFA", "#0F766E"),
                ("重污染预警召回率", f"{near_row['opt_recall']*100:.1f}%", f"较默认阈值 46.1% 提升 +{(near_row['opt_recall']-near_row['default_05_recall'])*100:.1f} pp", "大幅减漏报", "#ECFDF5", "#15803D"),
                ("预警精确率", f"{near_row['opt_precision']*100:.1f}%", "严格受控的误报应急成本区间", "精准施策", "#EFF6FF", "#1D4ED8"),
                ("期望社会总成本降幅", f"-{near_row['cost_reduction_pct']:.1f}%", f"单日期望损失 {near_row['default_05_cost']:.3f} → {near_row['opt_cost']:.3f}", "净效益显著", "#FFF7ED", "#C2410C"),
            ])

            cc1, cc2 = st.columns(2, gap="medium")
            with cc1:
                fig_roc = go.Figure()
                for mk, col, w in [("GAM-Logit", "#DC2626", 2.8), ("Logistic", "#0F766E", 2.0), ("HistGB", "#1E3A5F", 2.0), ("LDA", "#2563EB", 1.8)]:
                    fig_roc.add_trace(go.Scatter(x=s4["curves"]["roc"][mk]["fpr"], y=s4["curves"]["roc"][mk]["tpr"], mode="lines", name=mk, line=dict(color=col, width=w)))
                fig_roc.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", name="随机基准", line=dict(color="#CBD5E1", dash="dash")))
                fig_roc.update_layout(legend=dict(x=0.58, y=0.06, bgcolor="rgba(255,255,255,0.85)"))
                style_plotly(fig_roc, height=370, title="ROC 曲线对比（GAM-Logit AUC = 0.9214）")
                fig_roc.update_xaxes(title_text="假阳性率 FPR")
                fig_roc.update_yaxes(title_text="真阳性率 / 召回率 TPR")
                st.plotly_chart(fig_roc, width="stretch")

            with cc2:
                dca = s4["curves"]["dca"]
                fig_dca = go.Figure()
                fig_dca.add_trace(go.Scatter(x=dca["thresholds"], y=dca["GAM-Logit"], mode="lines", name="GAM-Logit", line=dict(color="#DC2626", width=2.8)))
                fig_dca.add_trace(go.Scatter(x=dca["thresholds"], y=dca["HistGB"], mode="lines", name="HistGB", line=dict(color="#1E3A5F", width=2.0, dash="dash")))
                fig_dca.add_trace(go.Scatter(x=dca["thresholds"], y=dca["treat_all"], mode="lines", name="全部启动应急", line=dict(color="#94A3B8", dash="dot")))
                fig_dca.add_hline(y=0, line_color="#334155", line_width=1)
                fig_dca.add_vline(x=p_star, line_dash="dash", line_color="#B45309", annotation_text=f"当前最优 p*={p_star:.2f}")
                fig_dca.update_layout(legend=dict(x=0.55, y=0.95, bgcolor="rgba(255,255,255,0.85)"))
                style_plotly(fig_dca, height=370, title="决策曲线分析 DCA（净社会获益）")
                fig_dca.update_xaxes(title_text="预警概率阈值 pt")
                fig_dca.update_yaxes(title_text="净获益 Net Benefit", range=[-0.02, 0.13])
                st.plotly_chart(fig_dca, width="stretch")

            st.dataframe(tables["bin_comp"], width="stretch")

        with t2:
            brant = s4["brant_parallel_lines_test"]
            render_science_note(
                f"<strong>Brant 平行线（比例优势）假设检验：</strong>全局 LRT = <strong>{brant['global_lrt_stat']:.2f}</strong> "
                f"(df = {brant['global_lrt_df']}, p = {brant['global_lrt_p']:.2e})，共 <strong>{brant['n_features_violated_005']}/16</strong> 项核心特征违背平行假设。"
                f"据此由受约束有序 Logistic 升级为多项 Logistic / GAM-Multinomial，Macro-F1 提升 +9.4 个百分点，Macro-AUC 达最优 0.7837。",
                warn=True,
            )
            brant_df = pd.DataFrame(brant["per_feature"])
            show_f = ["log_PM25", "WSPM", "wind_v", "RH", "heating_season", "TEMP", "PRES_change_1d", "CO"]
            sub_b = brant_df[brant_df["feature"].isin(show_f)].copy()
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
                fig_br.update_layout(legend=dict(orientation="h", y=1.12))
                style_plotly(fig_br, height=370, title="Brant 检验：各阈值累积 Logit 斜率漂移")
                fig_br.update_xaxes(title_text="标准化回归斜率 β")
                st.plotly_chart(fig_br, width="stretch")

            with b_col2:
                st.markdown('<div style="font-size:0.92rem;font-weight:700;color:#0F172A;margin-bottom:0.45rem;">4 级序次预警模型综合对照</div>', unsafe_allow_html=True)
                st.dataframe(tables["ord_comp"], width="stretch", height=330)

    # ==========================================================
    # 视图 5：极端气象交互推演沙盘（IQAir 预报卡 + Windy 控制台风格）
    # ==========================================================
    else:
        render_section_heading(
            "sliders",
            "极端气象情景与次日四级空气质量实时推演沙盘",
            "选择典型天气情景或自定义气象参数，实时驱动离线 GAM 归因模型、短期浓度预报与 GAM-Multinomial 四级序次预警。",
        )
        reg_art, cls_art, X_reg_design, X_cls_design = load_inference_engines()

        presets = {
            "冬季静稳高湿雾霾": dict(station="Dongsi", month=12, pm25_today=195.0, rh=82.0, wspm=0.7, wd="S · 南风", temp=-1.0, pres=1024.0, rain=0.0, calm=0.75),
            "西北强冷空气清除": dict(station="Dongsi", month=1, pm25_today=140.0, rh=25.0, wspm=4.2, wd="NW · 西北风", temp=-4.0, pres=1034.0, rain=0.0, calm=0.05),
            "春季晴好通风": dict(station="Dingling", month=4, pm25_today=38.0, rh=38.0, wspm=2.4, wd="NNW · 北西北", temp=15.0, pres=1014.0, rain=0.0, calm=0.20),
            "夏季高湿降雨湿沉降": dict(station="Aotizhongxin", month=7, pm25_today=65.0, rh=78.0, wspm=1.6, wd="SE · 东南风", temp=27.0, pres=1004.0, rain=15.0, calm=0.35),
            "自定义气象配置": dict(station="Dongsi", month=11, pm25_today=95.0, rh=60.0, wspm=1.5, wd="SW · 西南风", temp=8.0, pres=1018.0, rain=0.0, calm=0.40),
        }
        preset_name = st.segmented_control(
            "典型情景预设",
            options=list(presets.keys()),
            default="冬季静稳高湿雾霾",
            label_visibility="collapsed",
        ) or "冬季静稳高湿雾霾"
        p_cfg = presets[preset_name]

        col_in, col_out = st.columns([0.95, 1.32], gap="large")
        with col_in:
            with st.container(border=True):
                st.markdown('<div style="font-size:0.92rem;font-weight:700;color:#0F172A;margin-bottom:0.45rem;">情景参数控制台</div>', unsafe_allow_html=True)
                st_opts = dict(zip(meta["station"], meta["station_cn"] + " · " + meta["zone_cn"]))
                station = st.selectbox("监测站点", list(st_opts.keys()), index=list(st_opts.keys()).index(p_cfg["station"]), format_func=lambda k: st_opts[k])
                c_a, c_b = st.columns(2)
                month = c_a.slider("观测月份", 1, 12, int(p_cfg["month"]))
                pm25_today = c_b.slider("当日 PM2.5 (μg/m³)", 5.0, 400.0, float(p_cfg["pm25_today"]), 5.0)
                rh = c_a.slider("相对湿度 RH (%)", 10.0, 98.0, float(p_cfg["rh"]), 1.0)
                wspm = c_b.slider("平均风速 (m/s)", 0.2, 6.0, float(p_cfg["wspm"]), 0.1)
                wd_label = st.selectbox("主导风向", list(WD_TO_DEG.keys()), index=list(WD_TO_DEG.keys()).index(p_cfg["wd"]))
                temp = c_a.slider("日均气温 (°C)", -15.0, 35.0, float(p_cfg["temp"]), 0.5)
                pres = c_b.slider("海平面气压 (hPa)", 995.0, 1042.0, float(p_cfg["pres"]), 0.5)
                rain = c_a.slider("日降水量 (mm)", 0.0, 50.0, float(p_cfg["rain"]), 0.5)
                calm = c_b.slider("静风小时占比", 0.0, 1.0, float(p_cfg["calm"]), 0.05)
                policy_r = st.slider("政策成本比 r = C_FN / C_FP", 1.0, 10.0, 5.0, 0.5)

        # 实时联合统计推理
        deg = WD_TO_DEG[wd_label]
        rad = np.deg2rad(deg)
        wind_u = -wspm * np.sin(rad)
        wind_v = -wspm * np.cos(rad)
        doy = int((month - 0.5) * 30.4)
        heating = 1 if (month in [11, 12, 1, 2, 3]) else 0

        med = cls_art["feature_medians"]
        row = {
            "station": station, "time_year": 3.5, "dayofyear": doy, "heating_season": heating, "is_weekend": 0,
            "log_PM25": np.log1p(pm25_today), "PM25_lag1": pm25_today * 0.92,
            "PM25_roll3_mean": pm25_today * 0.90, "PM25_roll7_mean": pm25_today * 0.85,
            "PM25_diff_1d": pm25_today * 0.08, "PM10": pm25_today * 1.35,
            "NO2": max(15.0, 22.0 + 0.35 * pm25_today),
            "SO2": max(3.0, 6.0 + 0.12 * pm25_today * (1.4 if heating else 0.7)),
            "CO": max(300.0, 500.0 + 11.5 * pm25_today), "O3": med["O3"],
            "TEMP": temp, "TEMP_range": 9.0 if calm < 0.5 else 5.5,
            "PRES": pres, "RH": rh, "WSPM": wspm, "wind_u": wind_u, "wind_v": wind_v,
            "calm_ratio": calm, "log_rain": np.log1p(rain), "PRES_change_1d": 0.0, "TEMP_change_1d": 0.0,
            "sin_doy": np.sin(2 * np.pi * doy / 365.25), "cos_doy": np.cos(2 * np.pi * doy / 365.25),
        }
        sim_df = pd.DataFrame([row])

        sim_reg = sim_df.copy()
        for col, (lo, hi) in reg_art["train_clip_bounds"].items():
            sim_reg[col] = sim_reg[col].clip(lo, hi)
        Xg_reg = patsy.build_design_matrices([X_reg_design], sim_reg, return_type="dataframe")[0]
        eta_reg = float((Xg_reg.values @ reg_art["gam_params"]).ravel()[0])
        gam_met_pm25 = float(np.clip(np.exp(eta_reg) * reg_art["gam_smear"] - 1.0, 0.0, 600.0))

        fc_log = float(reg_art["forecast_model"].predict(sim_df)[0])
        fc_pm25 = float(np.clip(np.exp(fc_log) * reg_art["forecast_smear"] - 1.0, 0.0, 600.0))
        fc_low = float(np.clip(np.exp(fc_log - 1.28 * reg_art["forecast_resid_std"]) - 1.0, 0.0, 600.0))
        fc_high = float(np.clip(np.exp(fc_log + 1.28 * reg_art["forecast_resid_std"]) - 1.0, 0.0, 600.0))

        sim_cls = sim_df.copy()
        for col, (lo, hi) in cls_art["train_clip_bounds"].items():
            sim_cls[col] = sim_cls[col].clip(lo, hi)
        Xg_cls = patsy.build_design_matrices([X_cls_design], sim_cls, return_type="dataframe")[0]
        Xg_cls_s = cls_art["gam_scaler"].transform(Xg_cls.iloc[:, 1:])
        p_heavy = float(cls_art["gam_logit_binary"].predict_proba(Xg_cls_s)[0, 1])
        p4 = cls_art["gam_multinomial_4class"].predict_proba(Xg_cls_s)[0]
        p_star = 1.0 / (1.0 + policy_r)

        # 结合四级序次最大概率等级与重污染预警概率统一风险卡语义色阶
        pred_grade_idx = int(np.argmax(p4))
        lv = AQI_LEVELS[3] if p_heavy >= max(0.50, p_star) else AQI_LEVELS[pred_grade_idx]
        if p_heavy >= max(0.50, p_star):
            status_label, status_icon = "高危重污染预警", ICONS["alert"]
            adv = [
                ("应急减排管控", "立即启动工业源错峰限产、施工工地停工与重型柴油车限行。"),
                ("敏感人群防护", "建议中小学暂停户外体育活动，老人儿童佩戴 KN95 防护口罩。"),
                ("气象扩散研判", "静稳高湿条件下二次气溶胶快速累积，需持续跟踪冷锋到达时间。"),
            ]
        elif p_heavy >= p_star:
            status_label, status_icon = "代价最优预警触发", ICONS["alert"]
            adv = [
                ("分级预警响应", f"重污染概率 ({p_heavy*100:.1f}%) 已超过最优阈值 ({p_star*100:.1f}%)，建议提前发布健康提示。"),
                ("重点源巡查", "加强扬尘与餐饮油烟监管，抑制本地一次颗粒物叠加。"),
                ("出行通风建议", "午后扩散条件较好时短时通风，早晚高湿时段减少室外剧烈运动。"),
            ]
        else:
            status_label, status_icon = "扩散良好 · 无需应急", ICONS["check"]
            adv = [
                ("治理成本节约", f"重污染概率 ({p_heavy*100:.1f}%) 低于阈值 ({p_star*100:.1f}%)，无需启动停产限行。"),
                ("户外活动适宜", "大气边界层扩散通畅，常规户外运动与自然通风安全。"),
                ("常规监测保持", "维持国控站点常规小时监测与区域传输动态跟踪。"),
            ]

        with col_out:
            # IQAir 风格英雄级预报风险卡
            adv_html = "".join(f'<div class="advisory-item"><strong>{t}</strong>{d}</div>' for t, d in adv)
            st.markdown(
                f"""
                <div class="forecast-hero" style="border-color:{lv['border']};">
                    <div class="forecast-hero-top" style="background:{lv['bg']};color:{lv['color']};">
                        <div>
                            <div style="font-size:0.78rem;font-weight:600;opacity:0.9;">次日预期日均 PM2.5（80% 预测区间 {fc_low:.0f}–{fc_high:.0f} μg/m³）</div>
                            <div class="forecast-big-num">{fc_pm25:.1f}<span class="forecast-unit">μg/m³</span></div>
                        </div>
                        <div style="text-align:right;">
                            <div class="forecast-badge" style="background:{lv['color']};color:#FFFFFF;">{status_icon}<span>{status_label}</span></div>
                            <div style="font-size:0.80rem;font-weight:600;margin-top:0.35rem;font-variant-numeric:tabular-nums;">
                                预期等级：{lv['name']} · 重污染概率 {p_heavy*100:.1f}% (阈值 {p_star*100:.1f}%)
                            </div>
                        </div>
                    </div>
                    <div class="forecast-hero-body">
                        <div style="display:flex;justify-content:space-between;align-items:center;font-size:0.82rem;color:#475569;margin-bottom:0.3rem;font-variant-numeric:tabular-nums;">
                            <span><strong>GAM 纯气象条件潜在负荷（剥离前日惯性）：</strong><span style="color:#0F172A;font-weight:700;">{gam_met_pm25:.1f} μg/m³</span></span>
                            <span>风矢量 (u, v) = ({wind_u:+.2f}, {wind_v:+.2f}) m/s</span>
                        </div>
                        <div class="advisory-grid">{adv_html}</div>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            # 4 级序次概率条形图（采用 GB 3095-2012 功能色阶）
            grade_names = ["优 (≤35)", "良 (35–75)", "轻中度 (75–150)", "重度+ (>150)"]
            grade_cols = [x["color"] for x in AQI_LEVELS]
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
            style_plotly(fig_p4, height=300, title="次日 4 级空气质量序次概率分布（GAM-Multinomial）")
            fig_p4.update_xaxes(title_text="预测概率 (%)", range=[0, max(float(p4.max()) * 100 + 18, 40)])
            st.plotly_chart(fig_p4, width="stretch")


if __name__ == "__main__":
    main()
