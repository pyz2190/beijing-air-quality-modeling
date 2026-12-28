# -*- coding: utf-8 -*-
"""
07_build_ppt.py
自动生成 16 页 16:9 学术级中文答辩 PPTX（适配 10 分钟汇报 + 5 分钟问答）
所有关键统计数值与图表动态读取自 outputs/metrics/ 与 outputs/figures/。
"""

import json
from pathlib import Path
from PIL import Image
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
    gam_cal = bin_comp.loc[bin_comp["model"].str.contains("GAM-Logit"), "Cal_Slope"].iloc[0]
    r5 = cost_df[cost_df["cost_ratio_FN_to_FP"] == 5].iloc[0]
    wald = s4["parallel_wald"]
    interval = s3["forecast_interval"]
    coverage = interval["coverage_by_group"]
    selected = next(r for r in s3["task_r2_nextday_forecast"] if r["selected"])
    year = ann_df.iloc[-1]
    stations = pd.read_csv(METRICS_DIR/"lmm_station_random_effects.csv").set_index("station_cn").pct_effect_vs_avg
    beta = pd.read_csv(METRICS_DIR/"lmm_ar1_coef_comparison.csv").set_index("feature").loc["time_year","beta_lmm_ar1"]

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
    # 右侧方法摘要
    add_rect(sl, 9.95, 1.45, 2.95, 4.6, RGBColor(0x1E, 0x44, 0x69), border_color=C_TEAL, border_pt=1.2, rounded=True)
    add_textbox(sl, 10.15, 1.65, 2.55, 0.35, "研究方法", font_size=13, bold=True, color=C_TEAL)
    highlights = [
        "12 站点日均面板", "训练期逐年扩窗验证", "GAM 与风场张量积",
        "混合模型和 AR(1)", "历史气象归一化", "平行线联合 Wald 检验",
        "漏报与误报代价", "次日浓度预测区间",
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

    add_textbox(sl, 0.85, 1.85, 8.4, 1.85, "北京多站点空气质量时空建模\n气象归一化与次日预警", font_size=31, bold=True, color=C_WHITE, line_spacing=1.25)
    add_textbox(sl, 0.85, 3.82, 8.2, 0.72, "Spatio-Temporal Mixed Modeling, Meteorological Normalisation,\nand Next-Day Forecasts for Beijing PM2.5 (2013–2017)", font_size=13.5, color=RGBColor(0xCB, 0xD5, 0xE1))
    add_rect(sl, 0.85, 4.75, 2.2, 0.05, C_CORAL)
    add_textbox(sl, 0.85, 5.05, 8.2, 1.45,
                "UCI Beijing Multi-Site Air-Quality Data (CC BY 4.0)\n"
                "https://github.com/pyz2190/beijing-air-quality-modeling\n"
                "课程汇报 10 分钟  /  问答 5 分钟",
                font_size=12, color=RGBColor(0xE2, 0xE8, 0xF0), line_spacing=1.5)

    def page(section, title, number):
        slide = prs.slides.add_slide(blank)
        add_header(slide, section, title, number)
        return slide

    sl = page("01  研究问题", "同日估计、历史趋势和次日预测分别回答什么问题？", 2)
    intro = [
        ("同日浓度估计", f"R² = {gam_r2_orig:.4f}", "末年实测气象条件下的 GAM",
         "天气与站点差异", [("输入  ","当天气温、湿度、气压、风场、日历与站点。"),("方法  ","比较线性模型、样条模型、混合模型及树模型。"),("解释  ","同日气象观测在预报未来时尚不可知。")]),
        ("历史归一化", f"{tr_gam['slope']:+.2f} μg/m³/年", "固定全年气候后的 GAM 月趋势",
         "气象条件与年际变化", [("输入  ","四年观测资料，仅用于历史回顾。"),("方法  ","用相同天气分布重算各期浓度，分列模型残差。"),("解释  ","未观测变化也会影响趋势，不能推算减排量。")]),
        ("次日重污染识别", f"AUC = {gam_auc:.4f}", "末年 GAM-Logit 的区分度",
         "次日风险与决策阈值", [("输入  ","预报当天和此前的污染与气象观测。"),("方法  ","按目标日期划分训练集和留出年。"),("解释  ","分别评估区分度、校准与阈值下的代价。")])]
    for i,(lab,val,sub,head,lines) in enumerate(intro):
        x = .55+i*4.12
        color = [C_BLUE,C_TEAL,C_CORAL][i]
        add_kpi_card(sl,x,1.29,3.96,1.3,lab,val,sub,color)
        add_bullet_card(sl,x,2.92,3.96,3.5,head,lines,accent=color)

    sl = page("02  数据与时间", "训练、校准和评分各用哪些年份？", 3)
    for i,(label,val,sub) in enumerate([
        ("UCI 原始记录",f"{s1['total_hourly_rows']:,}","12 站，每小时一条"),
        ("日均面板",f"{s1['total_daily_rows']:,}","按站点和日历日期汇总"),
        ("有效日均观测",f"{s1['valid_target_days']:,}","至少 20 小时且未插补"),
        ("次日留出集",f"{s4['test_n']:,}","按目标日计的站点日数")]):
        add_kpi_card(sl,.55+i*3.1,1.1,2.93,1.15,label,val,sub)
    add_compact_table(sl,.55,2.56,12.23,2.94,["分析任务","2013.03 起","2014.03 起","2015.03 起","2016.03 起"],
        [["同日估计","训练","扩窗验证 1","扩窗验证 2","独立评分"],
         ["次日浓度","训练候选模型","验证选模","估计预测误差","独立评分"],
         ["次日分类","训练","训练","训练","独立评分"],
         ["历史归一化","全期拟合","全期拟合","全期拟合","全期拟合"]],1,13)
    add_bottom_strip(sl,[("输入和目标分开处理",f"不足 6 小时的 {s1['low_valid_hours_replaced']} 个站点日包含全天缺测的 {s1['daily_missing_before']['PM25']['count']} 个。插补只用于输入。",C_TEAL),
        ("跨年边界",f"末年首个目标日为 {s4['test_first_target']}，前一天的观测用于预测该日。",C_BLUE)],top=5.94,height=.9)

    def chart(n,section,title,first,second):
        slide = page(section,title,n+3)
        path, = FIG_DIR.glob(f"fig{n:02d}_*.png")
        with Image.open(path) as im:
            ratio = im.width/im.height
        w = min(12.22,4.95*ratio)
        h = w/ratio
        x = .55 if n==5 else (13.333-w)/2
        slide.shapes.add_picture(str(path),Inches(x),Inches(.96+(4.95-h)/2),width=Inches(w))
        if n==5:
            add_bullet_card(slide,x+w+.24,1.14,12.78-x-w-.24,4.52,"如何读曲线",[
                ("参照条件  ","前三幅以东四站为基准。二维风场图对其他项按训练记录平均。"),
                ("纵轴  ","前三幅展示对数预测相对网格均值的变化。"),
                ("联合变化  ","风速变化时同步调整静风占比和风矢量。"),
                ("解释范围  ","阴影为模型内点态区间。风场图不能独立识别污染物来源。")],accent=C_TEAL)
        add_bottom_strip(slide,[(*first,C_TEAL),(*second,C_BLUE)],top=6.06,height=.89)

    chart(1,"02  数据与时间","监测站点与季节的浓度分布存在差别",
          ("分析单位","每个有效站点日权重相同，结果反映监测网络的浓度分布。"),
          ("供暖季和非供暖季",f"两个时段均值分别为 {s2['regime_tests']['heating_mean']:.1f} 和 {s2['regime_tests']['non_heating_mean']:.1f} μg/m³，季节和天气也同步变化。"))
    vif = s2["vif_selected"]
    chart(2,"03  模型诊断","移除露点后，气温与季节项仍有较高共线性",
          ("诊断样本","用训练期完整 OLS 公式计算 VIF，包括站点和季节谐波。"),
          ("系数解释",f"气温 VIF 为 {vif['TEMP']:.2f}，年周期余弦项为 {vif['cos_doy']:.2f}，单项系数可能不稳定。"))
    diag = s3["lmm_diagnostics"]
    chart(3,"03  模型诊断","AR(1) 校正后，站内一阶残差相关减弱",
          ("站内日历日对齐",f"OLS 一阶残差相关为 {s3['ols_diagnostics']['Residual_ACF1_mean_station']:.3f}，变换后的 LMM 为 {diag['AR1_post_ACF1']:.3f}。"),
          ("多阶检查","缺测日期保留间隔。只看一阶相关不足以判断残差是否为白噪声。"))
    chart(4,"04  同日估计","GAM 在留出年的同日浓度估计误差较低",
          ("浓度尺度",f"GAM 的 R² 为 {gam_r2_orig:.4f}，MAE 为 {gam_mae_orig:.2f} μg/m³，输入含当天气象。"),
          ("训练期验证","只在前三个年度内扩窗两次，留出年不参与调参。"))
    chart(5,"04  同日估计","样条曲线展示非线性气象关联",
          ("湿度与气温","在给定参考条件下读取曲线。相关性不能确立化学反应阈值。"),
          ("风场","二维风矢量与标量风速共同影响模型估计。"))
    chart(6,"04  同日估计","控制气象和日历特征后，站点仍有差异",
          ("相对偏离",f"东四 {stations['东四']:+.2f}%，万寿西宫 {stations['万寿西宫']:+.2f}%，定陵 {stations['定陵']:+.2f}%。"),
          ("方差与时间项",f"条件 ICC 为 {diag['conditional_ICC']:.2%}。AR(1) 校正后，对数响应的时间系数为 {beta:+.4f}/年。"))
    chart(7,"05  历史趋势","末年浓度回升包含天气变化和未解释残差",
          ("全年气候基准",f"GAM 月趋势 {tr_gam['slope']:+.2f} μg/m³/年。固定设计分块重拟合，无法识别政策净效应。"),
          ("同月气候基准下的末年同比（μg/m³）",f"观测 {year.pm25_obs_yoy:+.2f}，标准天气预测 {year.pm25_gam_seasonal_norm_yoy:+.2f}，天气项 {year.weather_yoy:+.2f}，残差 {year.unexplained_yoy:+.2f}。"))
    lo,hi = s4["auc_comparison"]["interval"]
    chart(8,"06  次日分类","两种逻辑回归的排序能力接近",
          ("GAM-Logit 原始概率",f"ROC-AUC 为 {gam_auc:.4f}，校准斜率为 {gam_cal:.3f}。普通 Logistic 的 AP 更高。"),
          ("固定模型的配对比较",f"按 7 日块重抽，AUC 差值的经验 95% 区间为 [{lo:+.4f}, {hi:+.4f}]。"))
    chart(9,"06  次日分类","三个累积阈值的斜率存在差异",
          ("日期聚类与 7 日 HAC",f"联合 Wald 为 {wald['wald']:.2f}，自由度 {wald['df']}。校正后 {wald['n_adjusted']}/{wald['features']} 项有斜率差异。"),
          ("同样的 16 项输入",f"有序和多项 Logistic 的宏 F1 分别为 {ord_comp.iloc[2].Macro_F1:.3f} 和 {ord_comp.iloc[3].Macro_F1:.3f}，均未加惩罚。"))
    chart(10,"06  次日分类","降低阈值减少漏报，同时增加误报",
          ("漏报代价为误报的 5 倍",f"阈值从 0.5 调至 1/6，召回率 {r5.default_05_recall:.2%} → {r5.opt_recall:.2%}，精确率降至 {r5.opt_precision:.2%}。"),
          ("站点日假设损失",f"漏报 {r5.FN:.0f} 次、误报 {r5.FP:.0f} 次。加权代价降幅 {r5.cost_reduction_pct:.2f}%，取决于给定代价比。"))
    sl = page("07  次日预报","重污染日的预测区间覆盖率偏低",14)
    for i,(label,val,sub) in enumerate([
        (interval["model"],f"{selected['MAE_orig']:.2f} μg/m³","次日留出年 MAE"),
        ("留出年全部站点日",f"{coverage['all']['coverage']:.2%}","第 10 至 90 百分位区间的实测覆盖率"),
        ("实际超过 150 μg/m³",f"{coverage['above150']['coverage']:.2%}","按实测值分组，仅作事后诊断")]):
        add_kpi_card(sl,.55+i*4.13,1.14,3.95,1.24,label,val,sub,[C_BLUE,C_TEAL,C_CORAL][i])
    add_compact_table(sl,.55,2.85,6.14,3.53,["季节","站点日","覆盖率","宽度 μg/m³"],
        [[label,str(coverage[k]["n"]),f"{coverage[k]['coverage']:.2%}",f"{coverage[k]['mean_width']:.2f}"] for label,k in zip("春夏秋冬",["spring","summer","autumn","winter"])],3,12)
    add_bullet_card(sl,6.99,2.85,5.79,3.53,"历史情景模拟",[
        ("校准  ","前两年拟合，第三年保留样本外误差，第四年评分。"),
        ("一致性  ","均值、区间、四档概率来自同一批预测浓度样本。"),
        ("模型区别  ","沙盘使用浓度分布。成本分析另用 GAM-Logit。"),
        ("局限  ","历史覆盖率不能保证手动修改后的情景可靠。")],accent=C_TEAL)

    # Slide 15: 团队分工、AI 披露与反思改进
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    add_header(sl, "08 ｜ 过程管理与反思", "4 人协同量化留痕、透明 AI 工具披露与未来改进方向", 15)

    # 左上：团队协作表（显式列宽 + 紧凑行高避免与下方卡片重叠）
    add_textbox(sl, 0.55, 0.90, 6.15, 0.30, "4 人小组分工与 Git 协作过程数据支撑", font_size=12, bold=True, color=C_NAVY)
    t_rows = [
        ["成员 A（数据诊断）", "数据清洗、日尺度聚合、VIF/ACF", "9", "8", "24"],
        ["成员 B（统计建模）", "GAM/LMM+AR1/气象归一化/Wald", "12", "11", "34"],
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
        ("京津冀区域联防联控：", "纳入保定、石家庄等上游城市站点，分析区域输送关联。"),
    ], accent=C_BLUE)

    add_bullet_card(sl,6.95,.95,5.83,6.02,"AI 工具使用与结果复核",[
        ("辅助内容  ","页面与绘图、文献梳理、程序实现及自动排版。修订使用 Codex 检查分析流程、修改建模和预测逻辑，生成测试与文稿。"),
        ("标签  ","按站点和日历日连接原始有效观测，核对训练与评分边界。"),
        ("历史分析  ","逐年核对标准天气浓度、模型天气差及残差之和。"),
        ("评估  ","用逐站预测重算区间覆盖率和每一个可选阈值的混淆矩阵。"),
        ("复现  ","统一从输出目录读取报告、图表和答辩稿所需的结果。")],accent=C_TEAL)

    # ==========================================================
    # Slide 16: 总结与 Q&A
    # ==========================================================
    sl = prs.slides.add_slide(blank)
    set_bg(sl, C_NAVY)
    add_rect(sl, 0, 0, 0.35, 7.5, C_TEAL)
    add_textbox(sl, 0.95, 1.05, 11.4, 0.65, "核心结论总结与现场答辩 Q&A", font_size=30, bold=True, color=C_WHITE)
    add_rect(sl, 0.95, 1.82, 2.4, 0.06, C_CORAL)

    summary_cards = [
        ("01  同日与次日",f"同日 GAM 的 MAE 为 {gam_mae_orig:.2f} μg/m³。次日预报为 {selected['MAE_orig']:.2f} μg/m³，重污染日区间覆盖率仅 {coverage['above150']['coverage']:.2%}。",C_TEAL),
        ("02  历史气象归一化",f"GAM 趋势为 {tr_gam['slope']:+.2f} μg/m³/年。末年同比天气项为 {year.weather_yoy:+.2f} μg/m³，仍有未解释残差。",C_AMBER),
        ("03  预警代价",f"r=5 时召回率达到 {r5.opt_recall:.2%}，精确率为 {r5.opt_precision:.2%}。相对 0.5 阈值，假设损失下降 {r5.cost_reduction_pct:.2f}%。",C_CORAL),
    ]
    for i, (ct, cb, col) in enumerate(summary_cards):
        x = 0.95 + i * 3.85
        add_rect(sl, x, 2.25, 3.60, 2.55, RGBColor(0x16, 0x35, 0x54), border_color=col, border_pt=1.4, rounded=True)
        add_textbox(sl, x + 0.22, 2.45, 3.16, 0.38, ct, font_size=14, bold=True, color=col)
        add_textbox(sl, x + 0.22, 2.95, 3.16, 1.65, cb, font_size=11.5, color=C_WHITE, line_spacing=1.38)

    add_textbox(sl, 0.95, 5.35, 11.4, 0.65, "感谢各位老师聆听！敬请批评指正与提问交流", font_size=24, bold=True, color=C_WHITE, align=PP_ALIGN.CENTER)
    add_textbox(sl, 0.95, 6.18, 11.4, 0.55,
                "项目仓库：https://github.com/pyz2190/beijing-air-quality-modeling\n"
                "原型系统一键启动：streamlit run code/app.py",
                font_size=11.5, color=RGBColor(0x94, 0xA3, 0xB8), align=PP_ALIGN.CENTER, line_spacing=1.35)

    out_path = PPT_DIR / "答辩PPT_北京空气质量时空混合建模与气象归一化归因预警系统.pptx"
    prs.save(str(out_path))
    print(f"Defense PPTX saved: {out_path} ({out_path.stat().st_size / 1024:.1f} KB, 16 slides)")


if __name__ == "__main__":
    build_ppt()
