# -*- coding: utf-8 -*-
"""
07_build_ppt.py
构建 16 页 16:9 课程答辩演示文稿与逐页备注（适配 10 分钟汇报 + 5 分钟问答）。
所有统计指标与图表动态读取自 outputs/metrics/ 与 outputs/figures/。
"""

import json
from math import expm1
from pathlib import Path
from PIL import Image
import pandas as pd
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE

from team import TEAM, GROUP, PROJECT, VIDEO, set_properties, wind_examples

BASE_DIR = Path(__file__).resolve().parent.parent
METRICS_DIR = BASE_DIR / "outputs" / "metrics"
FIG_DIR = BASE_DIR / "outputs" / "figures"
PPT_DIR = BASE_DIR / "ppt"
PPT_DIR.mkdir(parents=True, exist_ok=True)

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
    add_rect(slide, 0, 0, 13.333, 0.10, C_NAVY)
    add_rect(slide, 0, 0, 3.2, 0.10, C_TEAL)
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

    add_textbox(slide, 3.05, 0.22, 9.7, 0.45, title, font_size=21, bold=True, color=C_NAVY)
    add_rect(slide, 0.55, 0.78, 12.23, 0.02, C_BORDER)

    add_textbox(slide, 0.55, 7.12, 9.0, 0.28, "《统计分析与建模》2026 期末答辩 ｜ 北京空气质量时空建模、气象归一化与次日预警", font_size=8.8, color=C_MUTED)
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

    tr_gam = s3["meteorological_normalisation_trends"]["gam_normalised"]
    gam_r2_orig = reg_comp.loc[reg_comp["model"].str.contains("GAM"), "R2_orig"].iloc[0]
    gam_mae_orig = reg_comp.loc[reg_comp["model"].str.contains("GAM"), "MAE_orig"].iloc[0]
    gam_auc = bin_comp.loc[bin_comp["model"].str.contains("GAM-Logit"), "ROC_AUC"].iloc[0]
    r5 = cost_df[cost_df["cost_ratio_FN_to_FP"] == 5].iloc[0]
    wald = s4["parallel_wald"]
    interval = s3["forecast_interval"]
    coverage = interval["coverage_by_group"]
    selected = next(r for r in s3["task_r2_nextday_forecast"] if r["selected"])
    year = ann_df.iloc[-1]
    stations = pd.read_csv(METRICS_DIR / "lmm_station_random_effects.csv").set_index("station_cn").pct_effect_vs_avg
    beta = pd.read_csv(METRICS_DIR / "lmm_ar1_coef_comparison.csv").set_index("feature").loc["time_year", "beta_lmm_ar1"]
    iv_comp = pd.read_csv(METRICS_DIR / "interval_comparison.csv").set_index(["method", "subset"])
    north, south = wind_examples(s3)
    lda16 = ord_comp[ord_comp.model.str.startswith("LDA 同特征")].iloc[0]
    mn16 = ord_comp[ord_comp.model.str.startswith("多项 Logistic")].iloc[0]

    prs = Presentation()
    set_properties(prs, "答辩PPT")
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # Slide 1: 封面
    sl = prs.slides.add_slide(blank)
    set_bg(sl, C_NAVY)
    add_rect(sl, 0, 0, 0.35, 7.5, C_TEAL)
    add_rect(sl, 9.6, 0, 3.733, 7.5, RGBColor(0x16, 0x35, 0x54))
    add_rect(sl, 9.95, 1.45, 2.95, 4.6, RGBColor(0x1E, 0x44, 0x69), border_color=C_TEAL, border_pt=1.2, rounded=True)
    add_textbox(sl, 10.15, 1.65, 2.55, 0.35, "研究方法体系", font_size=13, bold=True, color=C_TEAL)
    highlights = [
        "12 国控站点日均面板", "滚动时间窗扩窗验证", "GAM 与风场张量积",
        "混合效应与 AR(1) 校正", "历史气象归一化分解", "平行线联合 Wald 检验",
        "非对称代价敏感决策", "次日浓度经验区间校准",
    ]
    add_textbox(sl, 10.15, 2.15, 2.6, 3.75, "\n".join(highlights), font_size=11.5, color=C_WHITE, line_spacing=1.55)

    badge = add_rect(sl, 0.85, 1.15, 3.55, 0.42, C_TEAL, rounded=True)
    p = badge.text_frame.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = "《统计分析与建模》2026 期末项目答辩"
    r.font.name = FONT_CN
    r.font.size = Pt(12)
    r.font.bold = True
    r.font.color.rgb = C_WHITE

    add_textbox(sl, 0.85, 1.85, 8.4, 1.85, "北京多站点空气质量时空建模\n气象归一化与次日预警", font_size=31, bold=True, color=C_WHITE, line_spacing=1.25)
    add_textbox(sl, 0.85, 3.82, 8.2, 0.72, "Spatio-Temporal Mixed Modeling, Meteorological Normalisation,\nand Next-Day Forecasts for Beijing PM2.5 (2013–2017)", font_size=13.5, color=RGBColor(0xCB, 0xD5, 0xE1))
    add_rect(sl, 0.85, 4.75, 2.2, 0.05, C_CORAL)
    add_textbox(sl, 0.85, 4.99, 8.32, 0.4, GROUP + "    /    统计分析与建模", font_size=14, bold=True, color=RGBColor(0x75, 0xDC, 0xCD))
    for i, (name, sid, role, _, _) in enumerate(TEAM):
        add_textbox(sl, 0.85 + 4.24 * (i % 2), 5.50 + 0.57 * (i // 2), 4.2, 0.45, f"{name}   {sid}   {role}", font_size=12, color=C_WHITE)

    def page(section_name, title, number):
        slide = prs.slides.add_slide(blank)
        add_header(slide, section_name, title, number)
        return slide

    # Slide 2: 研究问题
    sl = page("01  研究问题", "剥离气象波动评估长期趋势，提前一天支持重污染预警", 2)
    intro = [
        ("同日条件归因", f"R² = {gam_r2_orig:.4f}", "跨年留出集实测气象条件下的 GAM",
         "气象机理与站点异质性", [("输入  ", "当天气温、湿度、气压、风矢量、日历谐波与站点。"), ("方法  ", "OLS/Ridge/LASSO 基准 → GAM 样条与 LMM+AR(1)。"), ("价值  ", "量化温湿风非线性效应与 12 站局地固定偏离。")]),
        ("历史气象归一化", f"{tr_gam['slope']:+.2f} μg/m³/年", "固定全年气候分布后的 GAM 月趋势",
         "剥离天气干扰评估治理趋势", [("输入  ", "2013.03–2017.02 全部有效站点日观测。"), ("方法  ", "对经验气象分布积分，构建全年趋势与同月三项分解。"), ("价值  ", "解释 2016–2017 年浓度回升中的不利天气贡献。")]),
        ("次日重污染预警", f"AUC = {gam_auc:.4f}", "跨年留出集 GAM-Logit 区分度",
         "零泄漏预测与代价敏感决策", [("输入  ", "仅限预报当天及历史滞后污染与气象记录。"), ("方法  ", "按目标日切分，结合贝叶斯代价阈值 p*=1/(1+r)。"), ("价值  ", "平衡重污染漏报风险与多站点日常值班复核量。")]),
    ]
    for i, (lab, val, sub, head, lines) in enumerate(intro):
        x = 0.55 + i * 4.12
        color = [C_BLUE, C_TEAL, C_CORAL][i]
        add_kpi_card(sl, x, 1.29, 3.96, 1.3, lab, val, sub, color)
        add_bullet_card(sl, x, 2.92, 3.96, 3.5, head, lines, accent=color)

    # Slide 3: 数据与时间边界
    sl = page("02  数据与时间", "严格区分输入插补与有效标签，按目标日切分独立测试期", 3)
    for i, (label, val, sub) in enumerate([
        ("UCI 原始小时记录", f"{s1['total_hourly_rows']:,}", "北京 12 国控站连续四年监测"),
        ("站点日面板总数", f"{s1['total_daily_rows']:,}", "按站点与日历日完整对齐"),
        ("国标有效日均标签", f"{s1['valid_target_days']:,}", "GB 3095-2012 要求 ≥20 小时"),
        ("次日独立留出集", f"{s4['test_n']:,}", "目标日位于 2016.03–2017.02"),
    ]):
        add_kpi_card(sl, 0.55 + i * 3.1, 1.1, 2.93, 1.15, label, val, sub)
    add_compact_table(
        sl, 0.55, 2.56, 12.23, 2.94,
        ["统计建模任务", "2013.03–2014.02", "2014.03–2015.02", "2015.03–2016.02", "2016.03–2017.02"],
        [
            ["同日条件归因", "训练基线窗口", "逐年扩窗验证折 1", "逐年扩窗验证折 2", "跨年独立测试"],
            ["次日连续浓度", "初始训练窗口", "四季度滚动扩窗选模", "样本外残差区间校准", "跨年独立测试"],
            ["次日分类预警", "训练集", "训练集", "训练集", "跨年独立测试"],
            ["历史气象归一化", "全期回顾拟合", "全期回顾拟合", "全期回顾拟合", "全期回顾拟合"],
        ],
        1, 13,
    )
    add_bottom_strip(
        sl,
        [
            ("分层因果插补与标签隔离", f"有效观测不足 6 小时的 {s1['low_valid_hours_replaced']} 个站点日（含全天缺测 {s1['daily_missing_before']['PM25']['count']} 个）插补值仅用于历史滞后输入。", C_TEAL),
            ("真实重霾极值完整保留", f"保留 IQR 上界识别的 {s1['outlier_summary']['count_above_IQR_fence']} 个高浓度样本；99.5% 缩尾敏感性检验显示时间斜率仅变化 {s3['winsor995_sensitivity']['diff_pct']:.2f}%。", C_BLUE),
        ],
        top=5.94, height=0.9,
    )

    def chart(n, section_name, title, first, second):
        slide = page(section_name, title, n + 3)
        path, = FIG_DIR.glob(f"fig{n:02d}_*.png")
        with Image.open(path) as im:
            ratio = im.width / im.height
        w = min(12.22, 4.95 * ratio)
        h = w / ratio
        x = 0.55 if n == 5 else (13.333 - w) / 2
        slide.shapes.add_picture(str(path), Inches(x), Inches(0.96 + (4.95 - h) / 2), width=Inches(w))
        if n == 5:
            add_bullet_card(
                slide, x + w + 0.24, 1.14, 12.78 - x - w - 0.24, 4.52, "气象耦合机理要点",
                [
                    ("吸湿与逆温  ", "东四站参照下，高湿促进二次气溶胶吸湿增长，同季正温距平对应静稳暖平流。"),
                    ("风场张量积  ", "右下曲面中西北强风区（u>0, v<0）显著清除污染，偏南弱风区（v>0）形成高值汇聚。"),
                    ("高风速尾部  ", "右上剖面 >3.5 m/s 上翘源于净风矢量近零时的锋面风向切变与扬沙日，定向大风效应已由 te(u,v) 吸收。"),
                ],
                accent=C_TEAL,
            )
        add_bottom_strip(slide, [(*first, C_TEAL), (*second, C_BLUE)], top=6.06, height=0.89)

    chart(
        1, "02  数据探索", "空间呈南高北低梯度，采暖季与偏南风时段浓度显著抬升",
        ("空间异质性检验显著", f"城区东四均值 85.9 vs 北部定陵 66.0 μg/m³，对数浓度单因素 ANOVA F = {s2['spatial_heterogeneity']['anova_log_pm25_F']:.1f}（p < 10⁻⁴⁰）。"),
        ("季节与风向机制对比", f"供暖季均值 {s2['regime_tests']['heating_mean']:.1f} vs 非供暖季 {s2['regime_tests']['non_heating_mean']:.1f} μg/m³（+{s2['regime_tests']['heating_diff_pct']:.1f}%），偏南风浓度为偏北风的 {s2['regime_tests']['south_vs_north_ratio']:.2f} 倍。"),
    )
    vif = s2["vif_selected"]
    chart(
        2, "03  统计诊断", "剔除露点消减温湿冗余共线性，高湿静稳与颗粒物强正相关",
        ("VIF 特征筛选成效", f"剔除露点温度 DEWP 后，最大 VIF 由 {max(s2['vif_with_dewp'].values()):.1f} 大幅降至 {max(vif.values()):.2f}，相对湿度 VIF 降至 {vif['RH']:.2f}。"),
        ("自然季节周期共变", f"剩余较高 VIF 集中于气温（{vif['TEMP']:.2f}）与年周期余弦（{vif['cos_doy']:.2f}），建模时需联合季节项解读。"),
    )
    diag = s3["lmm_diagnostics"]
    chart(
        3, "03  统计诊断", "对数变换改善厚尾偏度，Prais–Winsten AR(1) 有效消除序列相关",
        ("站内时间自相关校正", f"OLS 站内一阶残差自相关为 {s3['ols_diagnostics']['Residual_ACF1_mean_station']:.3f}，经 LMM+AR(1) 变换后降至 {diag['AR1_post_ACF1']:.3f}（DW = {diag['AR1_post_DW']:.2f}）。"),
        ("修正标准误低估偏差", f"校正自相关后长期趋势与供暖项标准误分别放大 1.48 倍与 1.38 倍，平均放大 {diag['mean_SE_inflation_ratio']:.2f} 倍。"),
    )
    chart(
        4, "04  同日回归", "广义加性模型（GAM）在跨年独立测试与滚动验证中稳居最优",
        ("跨年原尺度泛化优势", f"GAM 原尺度 R² 达 {gam_r2_orig:.4f}，MAE 为 {gam_mae_orig:.2f} μg/m³，训练 AIC 较线性基准 OLS 下降 {s3['gam_aic_improvement_over_ols']:.0f}。"),
        ("结构化统计优于黑盒外推", f"前三年两折滚动验证中 GAM 持续领先，留出年 MAE 较 OLS 低 {s3['task_r1_attribution_models'][0]['MAE_orig'] - gam_mae_orig:.2f} μg/m³，且显著优于过拟合的随机森林。"),
    )
    chart(
        5, "04  同日回归", "自然样条与二维风矢量张量积清晰刻画温湿风非线性效应",
        ("高湿二次转化效应", "相对湿度 >60% 区间对数响应斜率陡增，印证华北雾霾高湿非均相生成机理。"),
        ("地形与风矢量传输", f"二维风场准确复现“北风清除、南风汇聚”（u≈0 时，v={north[1]:+.1f} vs {south[1]:+.1f} m/s 预测 {north[2]:.1f} vs {south[2]:.1f} μg/m³）。"),
    )
    chart(
        6, "04  混合效应", "控制共性气象后城区南部站点正偏离显著，长期年均稳步下降",
        ("12 站点空间随机截距", f"东四 {stations['东四']:+.2f}%，万寿西宫 {stations['万寿西宫']:+.2f}%，定陵 {stations['定陵']:+.2f}%，怀柔 {stations['怀柔']:+.2f}%（条件 ICC = {diag['conditional_ICC']:.2%}）。"),
        ("AR(1) 校正参数定量解读", f"时间趋势 β = {beta:+.4f}/年（1+PM2.5 条件几何均值年降 {-expm1(beta):.2%}），集中供暖期条件浓度高出 +14.18%。"),
    )
    chart(
        7, "05  气象归一化", "剥离气象后长期下降斜率达 -5.40 μg/m³/年，末年反弹主因系不利天气",
        ("全年气候基准长期趋势", f"GAM 归一化月斜率 {tr_gam['slope']:+.2f} μg/m³/年（30 日分块自助法 95% CI [-8.61, -3.01]），显著快于原始序列（-3.14）。"),
        ("2016–2017 同比反弹三项分解", f"实测同比回升 {year.pm25_obs_yoy:+.2f} μg/m³ 中，不利天气项贡献 {year.weather_yoy:+.2f}（占 {year.weather_yoy/year.pm25_obs_yoy:.0%}），标准天气变化仅 {year.pm25_gam_seasonal_norm_yoy:+.2f}。"),
    )
    lo, hi = s4["auc_comparison"]["interval"]
    chart(
        8, "06  次日预警", "统计逻辑回归跨年预警 ROC-AUC 超 0.92，校准质量优于树模型",
        (f"留出年重污染占比 {s4['test_heavy_rate_pct']:.2f}%", f"GAM-Logit 的 ROC-AUC 达 {gam_auc:.4f}（校准斜率 1.033）；二元 Logistic 基准 AP 达 0.6305、Brier 低至 0.0675。"),
        ("核心预测因子 OR 解读", f"当日 ln(1+PM2.5) 每升 1 SD 次日超标 OR = 6.11，风速每升 1 SD 超标 OR = 0.29；两类 Logit AUC 差值 95% CI [{lo:+.4f}, {hi:+.4f}]。"),
    )
    chart(
        9, "06  四档分类", "联合 Wald 检验拒绝平行线假设，同特征多项 Logit 与 LDA 显著占优",
        ("7 日 HAC 平行线联合检验", f"联合 Wald W = {wald['wald']:.2f}（df = {wald['df']}, p < 10⁻³⁰），校正后 {wald['n_adjusted']}/{wald['features']} 项斜率随污染等级陡增。"),
        ("16 项同特征受控对照", f"放宽平行约束后多项 Logistic 宏 F1 由有序模型的 0.416 升至 {mn16.Macro_F1:.3f}（宏 AUC {mn16.Macro_AUC:.3f}）；同特征 LDA 达宏 F1 {lda16.Macro_F1:.3f}、最优 RPS {lda16.RPS:.3f}。"),
    )
    chart(
        10, "06  代价决策", "引入非对称贝叶斯代价阈值 p*=1/(1+r)，大幅削减重污染漏报",
        ("漏报代价 r = 5（阈值 p* = 1/6）", f"重污染召回率由默认 0.50 阈值下的 {r5.default_05_recall:.2%} 跃升至 {r5.opt_recall:.2%}（漏报由 287 次降至 90 次），精确率 {r5.opt_precision:.2%}。"),
        ("期望损失降幅与值班排班量", f"站点日加权代价下降 {r5.cost_reduction_pct:.2f}%；全年至少一站报警天数由 {cost_df.iloc[0].alert_days:.0f} 天增至 {r5.alert_days:.0f} 天（共复核 {r5.TP + r5.FP:.0f} 条站点预警）。"),
    )

    # Slide 14: 次日浓度预报与原型回放
    sl = page("07  系统应用", "次日浓度区间校准与交互原型典型污染过程回放", 14)
    for i, (label, val, sub) in enumerate([
        (interval["model"], f"{selected['MAE_orig']:.2f} μg/m³", f"留出年 MAE（OLS 基准 {s3['task_r2_nextday_forecast'][0]['MAE_orig']:.2f}，持续性 44.42）"),
        ("全样本 80% 区间覆盖率", f"{coverage['all']['coverage']:.2%}", f"12 组分层校准后 Winkler 评分由 {iv_comp.loc[('pooled','all'),'score']:.1f} 改善至 {iv_comp.loc[('stratified','all'),'score']:.1f}"),
        ("实际重污染日区间覆盖率", f"{coverage['above150']['coverage']:.2%} → {iv_comp.loc[('stratified','heavy'),'coverage']:.2%}", "全局残差 vs 季节×预测水平 12 组分层零泄漏校准"),
    ]):
        add_kpi_card(sl, 0.55 + i * 4.13, 1.14, 3.95, 1.24, label, val, sub, [C_BLUE, C_TEAL, C_CORAL][i])
    add_compact_table(
        sl, 0.55, 2.85, 6.14, 3.53,
        ["目标日季节", "站点日", "全局覆盖率", "12组分层覆盖率", "分层均宽 μg/m³"],
        [[label, str(coverage[k]["n"]), f"{coverage[k]['coverage']:.2%}", f"{iv_comp.loc[('stratified', k), 'coverage']:.2%}", f"{iv_comp.loc[('stratified', k), 'width']:.1f}"] for label, k in zip(["春季", "夏季", "秋季", "冬季"], ["spring", "summer", "autumn", "winter"])],
        3, 11.2,
    )
    case = pd.read_csv(METRICS_DIR / "scenario_replay.csv").iloc[0]
    sl.shapes.add_picture(str(BASE_DIR / "video" / "replay.png"), Inches(7.03), Inches(2.84), width=Inches(5.70))
    station_cn = pd.read_csv(BASE_DIR / "data" / "stations_metadata.csv").set_index("station").loc[case.station, "station_cn"]
    add_textbox(
        sl, 7.03, 5.75, 5.7, 0.99,
        f"原型沙盘回放：{station_cn} · {case.target_date}（预测 {case.prediction:.2f} / 实测 {case.PM25_next:.2f} μg/m³）\n重污染概率 {case.p3:.1%} > 16.7% 触发预防性预警，支持自定义风场反事实推演。",
        font_size=11.8, bold=True, color=C_BLUE,
    )

    # Slide 15: 团队合作与五阶段过程管理
    sl = page("08  团队协作", GROUP + "分工协作、五阶段过程管理与质量核验", 15)
    add_compact_table(
        sl, 0.55, 1.10, 12.23, 3.35,
        ["成员", "学号", "负责模块", "核心研发职责与量化交付（工作量各占 25%）"],
        [[n, sid, role, task] for n, sid, role, task, _ in TEAM],
        font_size=11.5, col_widths=[1.10, 1.32, 2.35, 7.46],
    )
    add_textbox(sl, 0.57, 4.72, 5.85, 0.38, "第 12–16 周五阶段过程管理与交叉复审", font_size=14.5, bold=True, color=C_TEAL)
    add_textbox(
        sl, 0.57, 5.15, 5.85, 1.65,
        "▸ 第 12–13 周：文献立项、制定时间切分契约，聚合 42 万条小时数据并剔除高共线露点（VIF 145→25.1）。\n"
        f"▸ 第 14–15 周：完成 GAM/LMM-AR(1) 与气象归一化；交叉复审纠正跨年目标日切分（4,368+12−129={s4['test_n']:,}）。\n"
        "▸ 第 16 周：Streamlit 双模型联动联调、16 项自动化测试校验、开源仓库归档与四人限时答辩彩排。",
        font_size=10.8, color=C_DARK, line_spacing=1.30,
    )
    add_textbox(sl, 6.78, 4.72, 5.95, 0.38, "AI 工具辅助规范与数据可复核性", font_size=14.5, bold=True, color=C_TEAL)
    add_textbox(
        sl, 6.78, 5.15, 5.95, 1.65,
        "▸ 合理借助 AI 编程工具辅助前端界面布局、多子图排版脚本、报表导出模板与单元测试脚手架开发。\n"
        "▸ 统计口径界定、模型假设检验设计、跨年无泄漏核查及参数物理意义解读均由四位成员主导完成并交叉复算。\n"
        "▸ 全部 25 份汇总与配对留出明细均随包开源，运行 run_all.py 可一键端到端重算核验。",
        font_size=10.8, color=C_DARK, line_spacing=1.30,
    )

    # Slide 16: 总结与改进展望
    sl = prs.slides.add_slide(blank)
    set_bg(sl, C_NAVY)
    add_rect(sl, 0, 0, 0.35, 7.5, C_TEAL)
    add_textbox(sl, 0.95, 0.98, 11.4, 0.62, "核心结论、治理建议与系统改进方向", font_size=29, bold=True, color=C_WHITE)
    add_rect(sl, 0.95, 1.72, 2.4, 0.06, C_CORAL)

    summary_cards = [
        ("01  空间归因与热点管控", f"同日 GAM 原尺度 R² 达 {gam_r2_orig:.4f}（MAE {gam_mae_orig:.2f} μg/m³）；LMM 识别出东四（+7.81%）等城区正偏离热点，支撑差异化精细减排。", C_TEAL),
        ("02  气象归一化绩效评估", f"全期 GAM 归一化趋势为 {tr_gam['slope']:+.2f} μg/m³/年；2016–2017 同比反弹中不利气象贡献 {year.weather_yoy:+.2f} μg/m³（占 57%），宜并行考核归一化浓度。", C_AMBER),
        ("03  代价敏感分级预警", f"次日浓度预报 MAE 为 {selected['MAE_orig']:.2f} μg/m³；r=5 阈值（1/6）下重污染召回率升至 {r5.opt_recall:.2%}，加权损失降 {r5.cost_reduction_pct:.2f}%，支撑区域联防排班。", C_CORAL),
    ]
    for i, (ct, cb, col) in enumerate(summary_cards):
        x = 0.95 + i * 3.85
        add_rect(sl, x, 2.15, 3.60, 2.58, RGBColor(0x16, 0x35, 0x54), border_color=col, border_pt=1.4, rounded=True)
        add_textbox(sl, x + 0.22, 2.35, 3.16, 0.38, ct, font_size=13.5, bold=True, color=col)
        add_textbox(sl, x + 0.22, 2.83, 3.16, 1.72, cb, font_size=11.2, color=C_WHITE, line_spacing=1.38)

    add_textbox(
        sl, 0.94, 4.95, 11.42, 0.43,
        f"改进方向：12 组分层校准将重污染日覆盖率由 {coverage['above150']['coverage']:.2%} 提至 {iv_comp.loc[('stratified','heavy'),'coverage']:.2%}；后续拟扩展多年份自适应共形校准并接入实时 NWP 与综合 AQI。",
        font_size=12.0, color=RGBColor(0x99, 0xF6, 0xE4), align=PP_ALIGN.CENTER,
    )
    add_textbox(sl, 0.95, 5.46, 11.4, 0.52, "感谢各位老师聆听，敬请批评指正！", font_size=22, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)
    for j, (text, url) in enumerate([("项目开源仓库 (GitHub)", PROJECT), ("原型系统演示视频", VIDEO)]):
        link = add_textbox(sl, 1.0, 6.13 + j * 0.38, 11.33, 0.35, f"{text}    {url}", font_size=10.8, color=RGBColor(0xC9, 0xDE, 0xF2), align=PP_ALIGN.CENTER)
        link.click_action.hyperlink.address = url

    from talk import write_talk
    write_talk(prs, BASE_DIR)

    out_path = PPT_DIR / "答辩PPT_北京空气质量时空混合建模与气象归一化归因预警系统.pptx"
    prs.save(str(out_path))
    print(f"Defense PPTX saved: {out_path} ({out_path.stat().st_size / 1024:.1f} KB, 16 slides)")


if __name__ == "__main__":
    build_ppt()
