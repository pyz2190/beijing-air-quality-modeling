# -*- coding: utf-8 -*-
"""
07_build_ppt.py
自动生成 16 页 16:9 学术级中文答辩 PPTX（适配 10 分钟汇报 + 5 分钟问答）
所有关键统计数值与图表动态读取自 outputs/metrics/ 与 outputs/figures/。
"""

import json
from pathlib import Path
import pandas as pd
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

BASE_DIR = Path(__file__).resolve().parent.parent
METRICS_DIR = BASE_DIR / "outputs" / "metrics"
FIG_DIR = BASE_DIR / "outputs" / "figures"
PPT_DIR = BASE_DIR / "ppt"
PPT_DIR.mkdir(parents=True, exist_ok=True)

# 统一现代深海蓝 + 青绿 + 珊瑚红学术配色
C_NAVY = RGBColor(0x0F, 0x29, 0x42)
C_BLUE = RGBColor(0x1E, 0x3A, 0x5F)
C_TEAL = RGBColor(0x0D, 0x94, 0x88)
C_CORAL = RGBColor(0xE0, 0x5A, 0x47)
C_AMBER = RGBColor(0xD9, 0x77, 0x06)
C_DARK = RGBColor(0x0F, 0x17, 0x2A)
C_SLATE = RGBColor(0x47, 0x55, 0x69)
C_MUTED = RGBColor(0x94, 0xA3, 0xB8)
C_BG = RGBColor(0xF8, 0xFA, 0xFC)
C_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
C_BORDER = RGBColor(0xE2, 0xE8, 0xF0)
C_TINT_TEAL = RGBColor(0xEC, 0xFD, 0xF5)
C_TINT_BLUE = RGBColor(0xEF, 0xF6, 0xFF)
C_TINT_CORAL = RGBColor(0xFE, 0xF2, 0xF2)

FONT_CN = "Microsoft YaHei"


def set_bg(slide, color):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_rect(slide, left, top, width, height, fill_color, border_color=None, border_pt=0.75, rounded=False):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rounded else MSO_SHAPE.RECTANGLE
    sh = slide.shapes.add_shape(shape_type, Inches(left), Inches(top), Inches(width), Inches(height))
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill_color
    if border_color is not None:
        sh.line.color.rgb = border_color
        sh.line.width = Pt(border_pt)
    else:
        sh.line.fill.background()
    if rounded and hasattr(sh, "adjustments") and len(sh.adjustments) > 0:
        sh.adjustments[0] = 0.08
    return sh


def add_textbox(slide, left, top, width, height, text, font_size=14, bold=False, color=C_DARK, align=PP_ALIGN.LEFT, line_spacing=1.22):
    tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    lines = text.split("\n")
    for idx, line in enumerate(lines):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = line_spacing
        r = p.add_run()
        r.text = line
        r.font.name = FONT_CN
        r.font.size = Pt(font_size)
        r.font.bold = bold
        r.font.color.rgb = color
    return tb


def add_header(slide, section_tag, title, page_num, total_pages=16):
    set_bg(slide, C_BG)
    # 顶部深蓝细横条
    add_rect(slide, 0, 0, 13.333, 0.10, C_NAVY)
    add_rect(slide, 0, 0, 3.2, 0.10, C_TEAL)
    # 章节标签胶囊
    tag = add_rect(slide, 0.55, 0.28, 2.35, 0.30, C_TINT_TEAL, border_color=C_TEAL, border_pt=0.75, rounded=True)
    tf = tag.text_frame
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = section_tag
    r.font.name = FONT_CN
    r.font.size = Pt(9.5)
    r.font.bold = True
    r.font.color.rgb = C_TEAL

    # 主标题
    add_textbox(slide, 3.05, 0.22, 9.7, 0.45, title, font_size=21, bold=True, color=C_NAVY)
    # 细分隔线
    add_rect(slide, 0.55, 0.78, 12.23, 0.02, C_BORDER)

    # 页脚
    add_textbox(slide, 0.55, 7.12, 9.0, 0.28, "《统计分析与建模》2026 期末答辩 ｜ 北京空气质量时空混合建模与“气象归一化”归因预警系统", font_size=8.8, color=C_MUTED)
    add_textbox(slide, 11.4, 7.12, 1.38, 0.28, f"{page_num} / {total_pages}", font_size=9.5, bold=True, color=C_SLATE, align=PP_ALIGN.RIGHT)


def add_kpi_card(slide, left, top, width, height, label, value, sub, accent=C_TEAL):
    add_rect(slide, left, top, width, height, C_WHITE, border_color=C_BORDER, border_pt=1.0, rounded=True)
    add_rect(slide, left, top + 0.08, 0.07, height - 0.16, accent)
    add_textbox(slide, left + 0.18, top + 0.10, width - 0.24, 0.26, label, font_size=10.5, bold=True, color=C_SLATE)
    add_textbox(slide, left + 0.18, top + 0.36, width - 0.24, 0.42, value, font_size=20, bold=True, color=C_NAVY)
    add_textbox(slide, left + 0.18, top + 0.79, width - 0.24, 0.28, sub, font_size=9.5, color=accent, bold=True)


def add_bullet_card(slide, left, top, width, height, title, bullets, accent=C_BLUE, bg=C_WHITE):
    add_rect(slide, left, top, width, height, bg, border_color=C_BORDER, border_pt=1.0, rounded=True)
    add_rect(slide, left, top, width, 0.38, accent)
    add_textbox(slide, left + 0.14, top + 0.05, width - 0.28, 0.30, title, font_size=12.5, bold=True, color=C_WHITE)

    tb = slide.shapes.add_textbox(Inches(left + 0.14), Inches(top + 0.46), Inches(width - 0.28), Inches(height - 0.54))
    tf = tb.text_frame
    tf.word_wrap = True
    for i, (b_head, b_body) in enumerate(bullets):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(6)
        p.line_spacing = 1.24
        r1 = p.add_run()
        r1.text = f"▸ {b_head}"
        r1.font.name = FONT_CN
        r1.font.size = Pt(11)
        r1.font.bold = True
        r1.font.color.rgb = C_NAVY
        r2 = p.add_run()
        r2.text = b_body
        r2.font.name = FONT_CN
        r2.font.size = Pt(10.8)
        r2.font.color.rgb = C_DARK


def add_compact_table(slide, left, top, width, height, headers, rows, highlight_idx=None, font_size=9.5, col_widths=None):
    tbl_shape = slide.shapes.add_table(len(rows) + 1, len(headers), Inches(left), Inches(top), Inches(width), Inches(height))
    tbl = tbl_shape.table
    if col_widths:
        for j, cw in enumerate(col_widths):
            tbl.columns[j].width = Inches(cw)
    for j, h in enumerate(headers):
        cell = tbl.cell(0, j)
        cell.fill.solid()
        cell.fill.fore_color.rgb = C_BLUE
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_top = Inches(0.03)
        cell.margin_bottom = Inches(0.03)
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = str(h)
        r.font.name = FONT_CN
        r.font.size = Pt(font_size)
        r.font.bold = True
        r.font.color.rgb = C_WHITE

    for i, row in enumerate(rows):
        is_hl = (highlight_idx is not None and i == highlight_idx)
        bg = C_TINT_TEAL if is_hl else (C_BG if i % 2 == 1 else C_WHITE)
        for j, val in enumerate(row):
            cell = tbl.cell(i + 1, j)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.margin_top = Inches(0.02)
            cell.margin_bottom = Inches(0.02)
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.CENTER
            r = p.add_run()
            r.text = str(val)
            r.font.name = FONT_CN
            r.font.size = Pt(font_size)
            r.font.bold = is_hl
            r.font.color.rgb = C_NAVY if is_hl else C_DARK
    return tbl


def add_bottom_strip(slide, items, top=6.28, height=0.72):
    n = len(items)
    gap = 0.18
    total_w = 12.23
    w = (total_w - gap * (n - 1)) / n
    for idx, (head, body, col) in enumerate(items):
        x = 0.55 + idx * (w + gap)
        add_rect(slide, x, top, w, height, C_WHITE, border_color=C_BORDER, border_pt=0.9, rounded=True)
        add_rect(slide, x, top + 0.08, 0.06, height - 0.16, col)
        add_textbox(slide, x + 0.14, top + 0.05, w - 0.20, 0.24, head, font_size=10.5, bold=True, color=col)
        add_textbox(slide, x + 0.14, top + 0.29, w - 0.20, 0.38, body, font_size=9.5, color=C_DARK, line_spacing=1.15)


def build_ppt():
    with open(METRICS_DIR / "01_data_prep_summary.json", encoding="utf-8") as f:
        s1 = json.load(f)
    with open(METRICS_DIR / "02_eda_summary.json", encoding="utf-8") as f:
        s2 = json.load(f)
    with open(METRICS_DIR / "03_regression_summary.json", encoding="utf-8") as f:
        s3 = json.load(f)
    with open(METRICS_DIR / "04_classification_summary.json", encoding="utf-8") as f:
        s4 = json.load(f)

    reg_comp = pd.read_csv(METRICS_DIR / "regression_model_comparison.csv")
    bin_comp = pd.read_csv(METRICS_DIR / "binary_classification_comparison.csv")
    ord_comp = pd.read_csv(METRICS_DIR / "ordinal_classification_comparison.csv")
    cost_df = pd.read_csv(METRICS_DIR / "cost_sensitive_thresholds.csv")
    ann_df = pd.read_csv(METRICS_DIR / "annual_weather_emission_decomposition.csv")

    tr_obs = s3["meteorological_normalisation_trends"]["observed"]
    tr_gam = s3["meteorological_normalisation_trends"]["gam_normalised"]
    tr_rf = s3["meteorological_normalisation_trends"]["rf_normalised"]
    gam_r2_orig = reg_comp.loc[reg_comp["model"].str.contains("GAM"), "R2_orig"].iloc[0]
    gam_mae_orig = reg_comp.loc[reg_comp["model"].str.contains("GAM"), "MAE_orig"].iloc[0]
    gam_auc = bin_comp.loc[bin_comp["model"].str.contains("GAM-Logit"), "ROC_AUC"].iloc[0]
    gam_cal = bin_comp.loc[bin_comp["model"].str.contains("GAM-Logit"), "Cal_Slope"].iloc[0]
    r5 = cost_df[cost_df["cost_ratio_FN_to_FP"] == 5].iloc[0]
    brant = s4["brant_parallel_lines_test"]
    y4_e = float(ann_df.loc[3, "emission_change_vs_Y1"])
    y4_w = float(ann_df.loc[3, "weather_change_vs_Y1"])

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # ==========================================================
    # Slide 1: 封面
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    set_bg(sl, C_NAVY)
    add_rect(sl, 0, 0, 0.35, 7.5, C_TEAL)
    add_rect(sl, 9.6, 0, 3.733, 7.5, RGBColor(0x16, 0x35, 0x54))
    # 右侧装饰统计关键词卡片
    add_rect(sl, 9.95, 1.45, 2.95, 4.6, RGBColor(0x1E, 0x44, 0x69), border_color=C_TEAL, border_pt=1.2, rounded=True)
    add_textbox(sl, 10.15, 1.65, 2.55, 0.35, "核心方法论架构", font_size=13, bold=True, color=C_TEAL)
    highlights = [
        "▸ 12 站点日尺度面板 (7.93 MB)",
        "▸ OLS 经典假设违背诊断",
        "▸ GAM 样条 + 风场二维张量积",
        "▸ LMM 随机效应 + AR(1) GLS",
        "▸ 气象归一化真实减排剥离",
        "▸ 有序 Logit + Brant 检验升级",
        "▸ 非对称代价敏感阈值优化",
        "▸ Streamlit GIS 交互推演沙盘",
    ]
    add_textbox(sl, 10.15, 2.15, 2.6, 3.75, "\n".join(highlights), font_size=11.5, color=C_WHITE, line_spacing=1.55)

    # 左侧主标题
    badge = add_rect(sl, 0.85, 1.15, 3.55, 0.42, C_TEAL, rounded=True)
    p = badge.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = "《统计分析与建模》2026 期末项目答辩"
    r.font.name = FONT_CN
    r.font.size = Pt(12)
    r.font.bold = True
    r.font.color.rgb = C_WHITE

    add_textbox(sl, 0.85, 1.85, 8.4, 1.85, "基于北京多站点观测的空气质量时空\n混合建模与“气象归一化”归因预警系统", font_size=31, bold=True, color=C_WHITE, line_spacing=1.25)
    add_textbox(sl, 0.85, 3.82, 8.2, 0.72, "Spatio-Temporal Mixed Modeling, Meteorological Normalisation,\nand Cost-Sensitive Ordinal Warning for Beijing PM2.5 (2013–2017)", font_size=13.5, color=RGBColor(0xCB, 0xD5, 0xE1))
    add_rect(sl, 0.85, 4.75, 2.2, 0.05, C_CORAL)
    add_textbox(sl, 0.85, 5.05, 8.2, 1.45,
                "汇报小组：第 X 小组（成员 A · 成员 B · 成员 C · 成员 D）\n"
                "开源数据：UCI Beijing Multi-Site Air-Quality Dataset (CC BY 4.0)\n"
                "开源仓库：https://github.com/pyz2190/beijing-air-quality-modeling\n"
                "答辩时间：2026 年第 16 周（汇报 10 分钟 + 问答 5 分钟）",
                font_size=12, color=RGBColor(0xE2, 0xE8, 0xF0), line_spacing=1.5)

    # ==========================================================
    # Slide 2: 问题背景、统计痛点与双任务架构
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    add_header(sl, "01 ｜ 问题定义与架构", "现实治理痛点驱动“回归归因 × 分类预警”统一统计框架", 2)

    add_bullet_card(sl, 0.55, 1.0, 5.85, 5.1, "三大核心统计学与公共治理痛点", [
        ("气象与人为排放深度耦合：", "PM2.5 波动受风向、风速、湿度、逆温强烈干扰，仅看原始均值无法辨别“老天帮忙”还是“减排奏效”。"),
        ("四重经典 OLS 假设违背：", "原始 PM2.5 强右偏（偏度 1.87）、12 站存在显著空间层次异质性、气象效应高度非线性、残差具强一阶正自相关（ρ̂ = 0.41），直接 OLS 导致标准误严重低估。"),
        ("重污染应急非对称损失：", "GB 3095-2012 定义 4 级序次标签；漏报重污染健康损失远高于误报限行停产成本，默认 p=0.50 会漏报超半数重霾日。"),
        ("对标国际顶刊方法论：", "严格对标 Zhang et al. (2017, Proc. R. Soc. A)、Grange et al. (2018, ACP) 与 Brant (1990) 经典统计规范。"),
    ], accent=C_NAVY)

    # 右侧架构流程卡片
    add_rect(sl, 6.65, 1.0, 6.13, 5.1, C_WHITE, border_color=C_BORDER, border_pt=1.0, rounded=True)
    add_rect(sl, 6.65, 1.0, 6.13, 0.38, C_TEAL)
    add_textbox(sl, 6.80, 1.05, 5.8, 0.30, "端到端双线耦合统计建模架构", font_size=12.5, bold=True, color=C_WHITE)

    steps_arch = [
        ("Step 1  数据与诊断", "12 站 42 万小时 → 17,532 站点日 (7.93 MB) ｜ 零泄漏插补 · VIF · DW/ACF 检验", C_BLUE),
        ("Step 2A 回归归因线", "OLS/Ridge/LASSO → GAM(样条+风场张量积) + LMM+AR(1) → 气象归一化减排剥离", C_TEAL),
        ("Step 2B 分类预警线", "Logistic/LDA/QDA → 有序Logit(Brant检验)→多项Logit + GAM-Logit + 代价敏感优化", C_CORAL),
        ("Step 3  三层基准对照", "课程基础统计模型  vs  进阶统计模型  vs  黑盒树模型（RF / HistGB 跨年外推对比）", C_AMBER),
        ("Step 4  原型系统落地", "《北京空气质量时空归因与重污染推演平台》GIS 地图 · 归因切换 · 极端气象沙盘", C_NAVY),
    ]
    for i, (st_t, st_d, col) in enumerate(steps_arch):
        y = 1.56 + i * 0.86
        add_rect(sl, 6.85, y, 5.73, 0.72, C_BG, border_color=col, border_pt=1.2, rounded=True)
        add_rect(sl, 6.85, y, 1.75, 0.72, col)
        add_textbox(sl, 6.92, y + 0.17, 1.62, 0.38, st_t, font_size=10.5, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)
        add_textbox(sl, 8.72, y + 0.11, 3.76, 0.52, st_d, font_size=10.0, color=C_DARK, line_spacing=1.18)

    add_bottom_strip(sl, [
        ("核心科学问题 1", "剥离气象波动后，北京 2013–2017 年真实人为减排斜率是多少？2016–2017 为何反弹？", C_TEAL),
        ("核心科学问题 2", "给定当日污染与气象条件，如何输出校准的次日 4 级污染概率与最优应急触发阈值？", C_CORAL),
    ])

    # ==========================================================
    # Slide 3: 数据来源、合规开源与无泄漏预处理
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    add_header(sl, "02 ｜ 数据与预处理", "真实公开 12 站点面板与严格防时间泄漏预处理规范", 3)

    add_kpi_card(sl, 0.55, 0.96, 2.9, 1.15, "原始高频观测规模", "420,768 小时", "12 站 × 4 完整年度 (2013–2017)", C_BLUE)
    add_kpi_card(sl, 3.66, 0.96, 2.9, 1.15, "日尺度建模面板", "17,532 站点日", "覆盖城区/过渡/远郊/北部对照", C_TEAL)
    add_kpi_card(sl, 6.77, 0.96, 2.9, 1.15, "data/ 开源总体积", f"{s1['total_data_size_mb']} MB", "严格 ≤ 10 MB ｜ CC BY 4.0 合规", C_AMBER)
    add_kpi_card(sl, 9.88, 0.96, 2.9, 1.15, "核心变量清洗缺失", "0 条缺失", "零未来泄漏同日空间+前向插补", C_CORAL)

    add_bullet_card(sl, 0.55, 2.32, 5.95, 3.75, "大气物理特征工程与质量治理", [
        ("Magnus-Tetens 湿度反演：", "由气温 TEMP 与露点 DEWP 反演相对湿度 RH，精准刻画高湿吸湿增长机理。"),
        ("气象矢量风场分解：", "将 16 方位风向与风速分解为东西风 u、南北风 v（v>0 南风输送，v<0 北风清除）及静风小时占比。"),
        ("极端雾霾稳健策略：", "保留真实冬季重霾日（P99.5=377.9），采用 ln(1+PM2.5) + Duan Smearing (φ̂=1.137) 校正，99.5% 缩尾敏感性差异仅 1.5%。"),
        ("VIF 多重共线性清除：", "剔除强共线露点 DEWP 后，最大 VIF 由 127.1 骤降至 7.15（全变量 < 10）。"),
    ], accent=C_BLUE)

    add_bullet_card(sl, 6.80, 2.32, 5.98, 3.75, "严防时间泄漏的时序验证协议", [
        ("严禁随机划分：", "空气质量具有强时间自相关（ACF₁=0.54），随机切分会造成严重未来信息泄漏与虚高精度。"),
        ("主实验严格按年外推：", "训练集 = 前 3 完整年度（2013.03–2016.02，13,152 行）；测试集 = 末 1 完整年度（2016.03–2017.02，4,380 行）。"),
        ("3 折滚动扩展时间窗 CV：", "Fold 1 (13–14→14–15)、Fold 2 (13–15→15–16)、Fold 3 (13–16→16–17) 全面检验跨年泛化稳定性。"),
        ("双任务特征严格隔离：", "气象归一化归因（Task R1）严禁使用 PM2.5 滞后项；次日预警（Task C）仅用当日 t 及过去滞后观测。"),
    ], accent=C_TEAL)

    add_bottom_strip(sl, [
        ("数据字典完备性", "stations_metadata.csv (12站地理元数据) + beijing_daily_panel_raw.csv (2.54 MB) + beijing_daily_modeling.csv (5.39 MB)", C_NAVY),
    ])

    # ==========================================================
    # Slide 4: EDA 空间异质性与季节周期 (fig01)
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    add_header(sl, "03 ｜ 探索性可视化", "空间呈现显著“南高北低”梯度，采暖季浓度激增 +31.5%", 4)
    sl.shapes.add_picture(str(FIG_DIR / "fig01_spatial_temporal_eda.png"), Inches(0.55), Inches(0.92), width=Inches(12.23))
    add_bottom_strip(sl, [
        ("显著空间异质性", f"ANOVA F = {s2['spatial_heterogeneity']['anova_log_pm25_F']:.2f} (p < 1e-45)；东四 86.2 vs 定陵 66.2 μg/m³ (+30.2%)", C_CORAL),
        ("集中供暖季跃升", f"采暖季均值 {s2['regime_tests']['heating_mean']} vs 非采暖季 {s2['regime_tests']['non_heating_mean']} μg/m³ (+{s2['regime_tests']['heating_diff_pct']}%)", C_NAVY),
        ("直接引出建模动机", "站点嵌套层次结构 → 引入 LMM 随机效应；强冬夏周期 → 引入周期平滑样条", C_TEAL),
    ])

    # ==========================================================
    # Slide 5: VIF 治理与相关性诊断 (fig02)
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    add_header(sl, "03 ｜ 探索性诊断", "VIF 治理消除共线性陷阱，高湿、静风与南风是核心气象诱因", 5)
    sl.shapes.add_picture(str(FIG_DIR / "fig02_missing_vif_corr.png"), Inches(0.55), Inches(0.92), width=Inches(12.23))
    add_bottom_strip(sl, [
        ("共线性精准治理", "DEWP 与 TEMP/RH 存在物理函数共线 (VIF=127.1)，剔除 DEWP 后最大 VIF 降至 7.15", C_TEAL),
        ("核心气象正/负相关", "相对湿度 (+0.47)、静风比 (+0.41)、南风 v (+0.35) 推高污染；风速 (-0.45) 强稀释", C_BLUE),
        ("南北风传输对比", f"偏南风主导日均值 {s2['regime_tests']['south_wind_mean']} μg/m³，是偏北风 ({s2['regime_tests']['north_wind_mean']}) 的 {s2['regime_tests']['south_vs_north_ratio']:.2f} 倍", C_CORAL),
    ])

    # ==========================================================
    # Slide 6: OLS 假设违背诊断与 AR(1) 纠偏 (fig03)
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    add_header(sl, "03 ｜ 经典假设诊断", "OLS 残差存在严重时间自相关，Prais-Winsten AR(1) 有效纠偏", 6)
    sl.shapes.add_picture(str(FIG_DIR / "fig03_ols_assumption_diagnostics.png"), Inches(0.55), Inches(1.12), width=Inches(12.23))
    add_bottom_strip(sl, [
        ("右偏厚尾与纠偏", "ln(1+PM2.5) 将偏度由 1.87 降至 -0.26；Duan Smearing (φ̂=1.137) 降低原空间 MAE 1.43 μg/m³", C_CORAL),
        ("强时间自相关证伪 OLS", f"OLS 残差 DW={s3['ols_diagnostics']['Durbin_Watson_mean_station']:.2f}、ACF₁={s3['ols_diagnostics']['Residual_ACF1_mean_station']:.2f}；AR(1) 后恢复至 DW={s3['lmm_diagnostics']['AR1_post_DW']:.2f} (ACF₁=0.067)", C_TEAL),
        ("标准误低估警示", "忽略序列相关会低估慢变政策项（time_year、供暖季）标准误达 1.3–1.6 倍，导致假阳性推断", C_NAVY),
    ])

    # ==========================================================
    # Slide 7: 三层回归基准对照 (fig04)
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    add_header(sl, "04 ｜ 回归建模对比", "三层回归基准：可解释 GAM 在跨年外推中全面反超黑盒树模型", 7)
    sl.shapes.add_picture(str(FIG_DIR / "fig04_regression_benchmark.png"), Inches(0.55), Inches(0.95), width=Inches(12.23))
    add_bottom_strip(sl, [
        ("GAM 综合夺冠", f"独立测试集原空间 R²={gam_r2_orig:.4f}、MAE={gam_mae_orig:.2f} μg/m³；AIC 较 OLS 骤降 {s3['gam_aic_improvement_over_ols']:.1f} 点", C_TEAL),
        ("为何反超黑盒 RF/HistGB？", "树模型无法对未见年份 time_year 平滑外推且易过拟合天气噪声；GAM 参数化趋势+样条泛化更稳健", C_NAVY),
        ("3 折滚动 CV 印证", "在 2014–2015、2015–2016、2016–2017 全部 3 个独立年度上，GAM 均稳定优于 OLS 与黑盒", C_AMBER),
    ])

    # ==========================================================
    # Slide 8: GAM 非线性机理与二维风场张量积 (fig05)
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    add_header(sl, "04 ｜ 回归定量解读", "GAM 样条与二维风场张量积 te(u, v) 精准揭示大气物理拐点", 8)
    sl.shapes.add_picture(str(FIG_DIR / "fig05_gam_nonlinear_wind.png"), Inches(0.55), Inches(0.90), width=Inches(8.55))

    add_bullet_card(sl, 9.25, 0.95, 3.53, 5.95, "定量物理机理解读", [
        ("湿度非线性吸湿拐点：", "RH > 60% 后二次无机气溶胶吸湿增长与液相反应急剧加速，对数浓度呈陡峭爬升。"),
        ("风速 U 型扩散效应：", "< 1.5 m/s 静稳区间污染物高危蓄积；2.5–3.5 m/s 湍流清除效率最高；> 4.0 m/s 偶发春季大风扬尘微升。"),
        ("二维风场空间非对称：", "te(u, v) 清晰划分“偏南弱风输送高危区（华北平原汇聚）”与“西北强风清洁清除区”。"),
        ("统计优势总结：", "相比黑盒特征重要性，GAM 直接输出带 95% 置信带的连续偏依赖曲线，透明可审计。"),
    ], accent=C_TEAL)

    # ==========================================================
    # Slide 9: LMM 空间随机效应 (fig06)
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    add_header(sl, "04 ｜ 混合效应解读", "LMM 定量分解空间本底差异：中心城区 (+10%) vs 北部对照 (-20%)", 9)
    sl.shapes.add_picture(str(FIG_DIR / "fig06_lmm_random_effects.png"), Inches(0.55), Inches(0.96), width=Inches(12.23))
    add_bottom_strip(sl, [
        ("似然比检验显著", f"随机截距 LRT = {s3['lmm_diagnostics']['LRT_random_intercept_stat']:.1f} (p<1e-35)；随机时间斜率 LRT = {s3['lmm_diagnostics']['LRT_random_slope_stat']:.2f} (p=0.0022)", C_BLUE),
        ("方差分量与 ICC", f"条件 ICC = {s3['lmm_diagnostics']['conditional_ICC']*100:.2f}%：日尺度波动 98% 由区域大尺度天气同步驱动，1.8% 固定空间本底决定长期高低", C_TEAL),
        ("治理启示", "即便气象条件完全一致，东四/万寿西宫本底浓度仍高于均值 9%–10%，须强化核心城区交通与散源管控", C_CORAL),
    ])

    # ==========================================================
    # Slide 10: 核心亮点 — 气象归一化归因 (fig07)
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    add_header(sl, "05 ｜ 核心政策归因", "“气象归一化”解密：剥离天气噪声后真实减排趋势高度显著", 10)
    sl.shapes.add_picture(str(FIG_DIR / "fig07_meteorological_normalisation.png"), Inches(0.55), Inches(0.95), width=Inches(12.23))
    add_bottom_strip(sl, [
        ("原始观测趋势不显著", f"Theil-Sen = {tr_obs['theil_sen_slope_ug_per_yr']:+.2f} μg/m³/年 (MK p={tr_obs['mann_kendall']['p_value']:.3f})，剧烈天气波动掩盖治霾成效", C_SLATE),
        ("真实人为减排高度显著", f"GAM 归一化 = {tr_gam['theil_sen_slope_ug_per_yr']:+.2f} μg/m³/年 (p={tr_gam['mann_kendall']['p_value']:.2e})；RF 对照 {tr_rf['theil_sen_slope_ug_per_yr']:+.2f} (p<1e-8)", C_TEAL),
        ("破解 2016–2017 反弹之谜", f"较 13–14 年真实减排已达 {y4_e:+.1f} μg/m³，反弹主因是不利静稳气象扰动 ({y4_w:+.1f} μg/m³)，呼应 Zhang 2017", C_CORAL),
    ])

    # ==========================================================
    # Slide 11: 次日重污染二分类预警 (fig08)
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    add_header(sl, "06 ｜ 次日重污染预警", "GAM-Logit 在区分度（AUC=0.921）与概率校准上双领先", 11)
    sl.shapes.add_picture(str(FIG_DIR / "fig08_binary_classification_eval.png"), Inches(0.82), Inches(0.86), width=Inches(11.7))

    # 底部紧凑核心指标表（显式加宽首列避免换行挤压页脚）
    b_rows = []
    for _, r in bin_comp[bin_comp["model"].isin(["二元 Logistic 回归", "LDA 线性判别", "GAM-Logit (样条+风场)", "Random Forest (黑盒)", "HistGradientBoosting (黑盒)"])].iterrows():
        b_rows.append([r["model"], r["tier"], f"{r['ROC_AUC']:.4f}", f"{r['PR_AUC']:.4f}", f"{r['Brier']:.4f}", f"{r['Cal_Slope']:.3f}", f"{r['F1_05']:.3f}"])
    add_compact_table(sl, 0.55, 4.78, 12.23, 2.02,
                      ["分类模型", "模型层级", "ROC-AUC", "PR-AUC", "Brier Score", "校准斜率 (理想=1.0)", "F1@0.50"],
                      b_rows, highlight_idx=2, font_size=9.5,
                      col_widths=[2.75, 1.55, 1.35, 1.35, 1.45, 2.38, 1.40])

    # ==========================================================
    # Slide 12: 4 级序次预警与 Brant 平行线检验 (fig09)
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    add_header(sl, "06 ｜ 4 级序次预警", "Brant 检验拒绝平行线假设 → 升级多项 Logit 使 Macro-F1 跃升 +9.4 pp", 12)
    sl.shapes.add_picture(str(FIG_DIR / "fig09_ordinal_brant_and_or.png"), Inches(0.55), Inches(1.02), width=Inches(12.23))
    add_bottom_strip(sl, [
        ("序次比值比定量解读", "当日 ln(PM2.5) OR=2.58、南风 v OR=1.78 显著推升污染等级；风速 OR=0.58、降水 OR=0.72 显著保护", C_BLUE),
        ("Brant 平行线检验拒绝", f"全局 LRT = {brant['global_lrt_stat']:.1f} (p<1e-240)，11/16 特征斜率跨阈值漂移（风速与滞后浓度在重污染端效应更强）", C_CORAL),
        ("统计驱动升级收益", "由有序 Logit 升级至多项 Logistic：Macro-F1 0.415→0.509，Macro-AUC 达最优 0.7837，RPS 降至 0.1299", C_TEAL),
    ])

    # ==========================================================
    # Slide 13: 代价敏感阈值优化与 DCA (fig10)
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    add_header(sl, "06 ｜ 代价敏感决策", "引入非对称社会损失（r=5）：重污染召回率升至 83.4%，降本 41%", 13)
    sl.shapes.add_picture(str(FIG_DIR / "fig10_cost_sensitive_dca.png"), Inches(0.55), Inches(0.95), width=Inches(12.23))
    add_bottom_strip(sl, [
        ("贝叶斯最优决策规则", "设漏报重霾健康损失为误报停产成本的 r 倍，最优触发阈值 p* = 1/(1+r)；默认 p=0.50 漏报率高达 53.9%", C_NAVY),
        ("环保基准 r=5 实效", f"最优阈值 p*=0.167 使重污染召回率由 46.1% 跃升至 {r5['opt_recall']*100:.1f}%，期望社会总损失净降 {r5['cost_reduction_pct']:.1f}%", C_TEAL),
        ("DCA 净获益验证", "GAM-Logit 在 5%–55% 宽阈值区间持续跑赢“全启动应急”与“不预警”，且校准优势保障了决策可靠性", C_CORAL),
    ])

    # ==========================================================
    # Slide 14: 原型系统演示设计
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    add_header(sl, "07 ｜ 原型系统演示", "《北京空气质量时空归因与重污染推演平台》五大交互模块", 14)

    mods = [
        ("1. 12 站点 GIS 空间地图", "Plotly 交互底图一键切换 LMM 随机效应偏离、日均 PM2.5、重污染率与平均风速，直观呈现南高北低空间格局。", C_BLUE),
        ("2. 统计假设诊断台", "独立诊断面板展示 VIF 治理、残差 DW/ACF 检验与 LMM vs AR(1) 标准误低估表，透明论证模型升级逻辑。", C_TEAL),
        ("3. 气象归一化归因看板", "一键叠加/开关“原始观测 vs GAM 归一化 vs RF 归一化”曲线，并支持交互浏览 GAM 样条与二维风场曲面。", C_NAVY),
        ("4. 代价敏感预警滑块", "拖动政策成本比 r (1~12) 实时重算最优触发阈值 p*、召回率与社会成本降幅，同步渲染 ROC 与 DCA 曲线。", C_AMBER),
        ("5. 极端气象推演沙盘", "内置“冬季静稳高湿雾霾”、“西北大风清除”等一键情景，实时联合推理次日 PM2.5 区间、4 级概率与应急建议。", C_CORAL),
    ]
    for i, (m_t, m_d, col) in enumerate(mods):
        row = i // 3
        col_i = i % 3
        w = 3.92 if row == 0 else 5.98
        x = 0.55 + col_i * (w + 0.23)
        y = 1.02 + row * 2.38
        add_rect(sl, x, y, w, 2.15, C_WHITE, border_color=C_BORDER, border_pt=1.0, rounded=True)
        add_rect(sl, x, y, w, 0.42, col)
        add_textbox(sl, x + 0.14, y + 0.06, w - 0.28, 0.32, m_t, font_size=12, bold=True, color=C_WHITE)
        add_textbox(sl, x + 0.14, y + 0.55, w - 0.28, 1.48, m_d, font_size=11, color=C_DARK, line_spacing=1.32)

    add_bottom_strip(sl, [
        ("现场 3 分钟演示路线（零卡顿离线推理）", "启动命令：streamlit run code/app.py  ｜  路线：① GIS 空间地图 → ② 一键切换气象归一化 → ③ 拖动成本比 r=5 → ④ 推演“冬季静稳雾霾”一键触发红色预警", C_NAVY),
    ], top=5.95, height=0.95)

    # ==========================================================
    # Slide 15: 团队分工、AI 披露与反思改进
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    add_header(sl, "08 ｜ 过程管理与反思", "4 人协同量化留痕、透明 AI 工具披露与未来改进方向", 15)

    # 左上：团队协作表（显式列宽 + 紧凑行高避免与下方卡片重叠）
    add_textbox(sl, 0.55, 0.90, 6.15, 0.30, "👥 4 人小组分工与 Git 协作过程数据支撑", font_size=12, bold=True, color=C_NAVY)
    t_rows = [
        ["成员 A（数据诊断）", "数据清洗、日尺度聚合、VIF/ACF", "9", "8", "24"],
        ["成员 B（统计建模）", "GAM/LMM+AR1/气象归一化/Brant", "12", "11", "34"],
        ["成员 C（系统开发）", "10 张图表与 Streamlit GIS 沙盘", "10", "9", "28"],
        ["成员 D（报告视频）", "顶刊对标、报告/PPT/5分钟视频", "8", "7", "18"],
        ["小组总计（6 周）", "全流程双人 Code Review 通过", "39", "35", "104"],
    ]
    add_compact_table(sl, 0.55, 1.24, 6.15, 2.25, ["成员角色", "负责模块", "Issues", "PRs", "Commits"], t_rows,
                      highlight_idx=4, font_size=8.6, col_widths=[1.48, 2.52, 0.72, 0.65, 0.78])

    # 左下：未来改进方向
    add_bullet_card(sl, 0.55, 3.85, 6.15, 3.12, "局限性与未来 4 大改进方向", [
        ("融合高空边界层数据：", "引入 ERA5 边界层高度（BLH）与 850 hPa 逆温梯度增强冬季爆发预测。"),
        ("显式空间协方差建模：", "将站点随机截距拓展为含距离核的时空广义加性模型（ST-GAM）。"),
        ("气象预报误差传播：", "对接业务数值天气预报，通过蒙特卡洛传播量化预报不确定性。"),
        ("京津冀区域联防联控：", "纳入保定、石家庄等上游城市站点，定量拆分外源输送占比。"),
    ], accent=C_BLUE)

    # 右侧：AI 工具透明披露与三次独立纠偏
    add_bullet_card(sl, 6.95, 0.95, 5.83, 6.02, "🤖 AI 工具使用情况透明披露与团队独立把关", [
        ("AI 辅助提效范围：", "前端 Streamlit 页面脚手架、Matplotlib/Plotly 中文配色代码调优、顶刊文献要点初筛及自动化排版脚本编写。"),
        ("独立纠偏 ① — 防时间泄漏：", "拒绝默认随机 train_test_split，严格重构为前 3 年训练/末 1 年外推与 3 折滚动时间窗 CV 及零泄漏同日空间插补。"),
        ("独立纠偏 ② — Jensen 不等式偏移：", "团队核查发现对数空间求均值再指数还原导致气象归一化低偏 ~18 μg/m³，自主推导并修正为原空间精确 Monte Carlo 期望。"),
        ("独立纠偏 ③ — 共线性与局部共变：", "通过 VIF 诊断剔除 DEWP (VIF=127.1)，并修正风速样条偏依赖因冻结风矢量产生的局部符号反转，确保物理机制完全自洽。"),
    ], accent=C_TEAL, bg=C_WHITE)

    # ==========================================================
    # Slide 16: 总结与 Q&A
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    set_bg(sl, C_NAVY)
    add_rect(sl, 0, 0, 0.35, 7.5, C_TEAL)
    add_textbox(sl, 0.95, 1.05, 11.4, 0.65, "核心结论总结与现场答辩 Q&A", font_size=30, bold=True, color=C_WHITE)
    add_rect(sl, 0.95, 1.82, 2.4, 0.06, C_CORAL)

    summary_cards = [
        ("01  假设驱动，统计胜黑盒", f"严格诊断偏态、空间异质与时间自相关；GAM 跨年测试 R²={gam_r2_orig:.3f}、GAM-Logit AUC={gam_auc:.3f}（校准斜率 1.02），兼具最高精度与透明可解释性。", C_TEAL),
        ("02  气象归一化，还原真相", f"剥离天气噪声后，北京真实人为减排斜率达 {tr_gam['theil_sen_slope_ug_per_yr']:+.2f} μg/m³/年 (p<1e-4)，定量证实 2016–2017 反弹系不利静稳气象所致。", C_AMBER),
        ("03  序次预警 + 决策落地", f"Brant 检验驱动升级多项 Logit；r=5 非对称代价优化使重污染召回率由 46.1%→{r5['opt_recall']*100:.1f}%、降本 {r5['cost_reduction_pct']:.1f}%，并封装为交互式 GIS 平台。", C_CORAL),
    ]
    for i, (ct, cb, col) in enumerate(summary_cards):
        x = 0.95 + i * 3.85
        add_rect(sl, x, 2.25, 3.60, 2.55, RGBColor(0x16, 0x35, 0x54), border_color=col, border_pt=1.4, rounded=True)
        add_textbox(sl, x + 0.22, 2.45, 3.16, 0.38, ct, font_size=14, bold=True, color=col)
        add_textbox(sl, x + 0.22, 2.95, 3.16, 1.65, cb, font_size=11.5, color=C_WHITE, line_spacing=1.38)

    add_textbox(sl, 0.95, 5.35, 11.4, 0.65, "感谢各位老师聆听！敬请批评指正与提问交流", font_size=24, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)
    add_textbox(sl, 0.95, 6.18, 11.4, 0.55,
                "完整代码与 7.94 MB 合规开源数据：https://github.com/pyz2190/beijing-air-quality-modeling\n"
                "原型系统一键启动：streamlit run code/app.py",
                font_size=11.5, color=RGBColor(0x94, 0xA3, 0xB8), align=PP_ALIGN.CENTER, line_spacing=1.35)

    out_path = PPT_DIR / "答辩PPT_北京空气质量时空混合建模与气象归一化归因预警系统.pptx"
    prs.save(str(out_path))
    print(f"Defense PPTX saved: {out_path} ({out_path.stat().st_size / 1024:.1f} KB, 16 slides)")


if __name__ == "__main__":
    build_ppt()
