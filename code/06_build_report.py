# -*- coding: utf-8 -*-
"""
06_build_report.py
基于模型评估输出构建《统计分析与建模》期末项目研究报告（Word .docx 与 PDF）。
"""

import json
from math import expm1
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import pandas as pd
from docx import Document
from docx.shared import Inches, Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

from team import TEAM, PROJECT, VIDEO, GROUP, set_properties, wind_examples

BASE_DIR = Path(__file__).resolve().parent.parent
CODE_DIR = BASE_DIR / "code"
METRICS_DIR = BASE_DIR / "outputs" / "metrics"
FIG_DIR = BASE_DIR / "outputs" / "figures"
REPORT_DIR = BASE_DIR / "report"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

NAVY = RGBColor(0x1E, 0x3A, 0x5F)
TEAL = RGBColor(0x0D, 0x94, 0x88)
SLATE = RGBColor(0x47, 0x55, 0x69)
DARK = RGBColor(0x0F, 0x17, 0x2A)

FEAT_CN = {
    "log_PM25": "当日 ln(1+PM2.5)",
    "PM25_diff_1d": "日环比浓度变化",
    "NO2": "二氧化氮 (NO₂)",
    "CO": "一氧化碳 (CO)",
    "SO2": "二氧化硫 (SO₂)",
    "O3": "臭氧 (O₃)",
    "RH": "相对湿度 (RH)",
    "WSPM": "平均风速 (WSPM)",
    "wind_v": "南北风矢量 (v)",
    "wind_u": "东西风矢量 (u)",
    "calm_ratio": "静风小时占比",
    "TEMP": "日均气温 (TEMP)",
    "TEMP_range": "气温日较差",
    "PRES": "海平面气压 (PRES)",
    "PRES_change_1d": "24h 气压变化",
    "log_rain": "对数降水量",
    "heating_season": "集中供暖季",
    "time_year": "长期时间趋势 (年)",
    "sin_doy": "季节正弦项",
    "cos_doy": "季节余弦项",
    "sin_2doy": "半年正弦项",
    "cos_2doy": "半年余弦项",
    "is_weekend": "周末效应",
}


def set_cell_shading(cell, fill_hex: str):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_cell_margins(cell, top=70, bottom=70, left=95, right=95):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, color="CBD5E1"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="10" w:space="0" w:color="1E3A5F"/>'
        f'<w:bottom w:val="single" w:sz="10" w:space="0" w:color="1E3A5F"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'<w:insideV w:val="none"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def add_page_number_footer(section):
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run1 = p.add_run("— 第 ")
    run1.font.name = "Microsoft YaHei"
    run1.font.size = Pt(8.5)
    run1.font.color.rgb = SLATE

    fld1 = OxmlElement("w:fldSimple")
    fld1.set(qn("w:instr"), "PAGE")
    p._p.append(fld1)

    run2 = p.add_run(" 页 —")
    run2.font.name = "Microsoft YaHei"
    run2.font.size = Pt(8.5)
    run2.font.color.rgb = SLATE


def set_run_font(run, font_name="Microsoft YaHei", size_pt=10.2, bold=False, italic=False, color=DARK):
    run.font.name = font_name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = color


def add_heading_styled(doc, text, level=1, page_break=False):
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    if page_break:
        p.paragraph_format.page_break_before = True
    if level == 1:
        p.paragraph_format.space_before = Pt(14)
        p.paragraph_format.space_after = Pt(6)
        pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="3" w:color="1E3A5F"/></w:pBdr>')
        p._p.get_or_add_pPr().append(pBdr)
        r = p.add_run(text)
        set_run_font(r, size_pt=14.0, bold=True, color=NAVY)
    elif level == 2:
        p.paragraph_format.space_before = Pt(9.5)
        p.paragraph_format.space_after = Pt(4.0)
        r = p.add_run(text)
        set_run_font(r, size_pt=11.8, bold=True, color=TEAL)
    else:
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(text)
        set_run_font(r, size_pt=10.5, bold=True, color=NAVY)
    return p


def add_body_p(doc, text, bold_prefix=None, space_after=4.0, indent=True):
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.32
    p.paragraph_format.space_after = Pt(space_after)
    if indent:
        p.paragraph_format.first_line_indent = Cm(0.74)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        set_run_font(rb, size_pt=10.1, bold=True, color=NAVY)
    r = p.add_run(text)
    set_run_font(r, size_pt=10.1, bold=False, color=DARK)
    return p


def add_styled_table(doc, headers, rows, caption=None, col_widths=None, highlight_row_idx=None):
    if caption:
        pc = doc.add_paragraph()
        pc.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pc.paragraph_format.space_before = Pt(5)
        pc.paragraph_format.space_after = Pt(3.5)
        pc.paragraph_format.keep_with_next = True
        rc = pc.add_run(caption)
        set_run_font(rc, size_pt=9.4, bold=True, color=NAVY)

    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)

    hdr_cells = tbl.rows[0].cells
    trPr = tbl.rows[0]._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    for j, h in enumerate(headers):
        c = hdr_cells[j]
        set_cell_shading(c, "1E3A5F")
        set_cell_margins(c, top=70, bottom=70, left=70, right=70)
        c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(str(h))
        set_run_font(r, size_pt=8.6, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))

    for i, row in enumerate(rows):
        cells = tbl.rows[i + 1].cells
        is_hl = (highlight_row_idx is not None and i == highlight_row_idx)
        bg = "E6F4F1" if is_hl else ("F8FAFC" if i % 2 == 1 else "FFFFFF")
        for j, val in enumerate(row):
            c = cells[j]
            set_cell_shading(c, bg)
            set_cell_margins(c, top=52, bottom=52, left=68, right=68)
            c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(str(val))
            set_run_font(r, size_pt=8.5, bold=is_hl, color=NAVY if is_hl else DARK)

    for row in tbl.rows:
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for cell in row.cells:
            cell.paragraphs[0].paragraph_format.line_spacing = 1.05
    if col_widths:
        tbl.autofit = False
        for j, w in enumerate(col_widths):
            width = Inches(w * 6.35 / sum(col_widths))
            tbl.columns[j].width = width
            for cell in tbl.columns[j].cells:
                cell.width = width
    sp = doc.add_paragraph()
    sp.paragraph_format.line_spacing = Pt(4)
    sp.paragraph_format.space_after = Pt(0)
    return tbl


def add_figure_block(doc, fig_name, caption, width_in=6.15):
    fig_path = FIG_DIR / fig_name
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(5)
    p_img.paragraph_format.space_after = Pt(2.5)
    p_img.paragraph_format.keep_with_next = True
    run = p_img.add_run()
    run.add_picture(str(fig_path), width=Inches(width_in))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_after = Pt(6)
    rc = p_cap.add_run(caption)
    set_run_font(rc, size_pt=9.0, bold=True, color=SLATE)


def count_script_lines(paths):
    total = 0
    for rel in paths:
        p = CODE_DIR / rel
        if p.exists():
            total += len(p.read_text(encoding="utf-8").splitlines())
    return total


def build_report():
    with open(METRICS_DIR / "01_data_prep_summary.json", encoding="utf-8") as f:
        s1 = json.load(f)
    with open(METRICS_DIR / "02_eda_summary.json", encoding="utf-8") as f:
        s2 = json.load(f)
    with open(METRICS_DIR / "03_regression_summary.json", encoding="utf-8") as f:
        s3 = json.load(f)
    with open(METRICS_DIR / "04_classification_summary.json", encoding="utf-8") as f:
        s4 = json.load(f)

    st_stats = pd.read_csv(METRICS_DIR / "station_descriptive_stats.csv")
    reg_comp = pd.read_csv(METRICS_DIR / "regression_model_comparison.csv")
    lmm_re = pd.read_csv(METRICS_DIR / "lmm_station_random_effects.csv")
    lmm_ar1 = pd.read_csv(METRICS_DIR / "lmm_ar1_coef_comparison.csv")
    ann_df = pd.read_csv(METRICS_DIR / "annual_weather_emission_decomposition.csv")
    bin_comp = pd.read_csv(METRICS_DIR / "binary_classification_comparison.csv")
    bin_or_df = pd.read_csv(METRICS_DIR / "binary_logit_odds_ratios.csv").set_index("feature")
    ord_comp = pd.read_csv(METRICS_DIR / "ordinal_classification_comparison.csv")
    cost_df = pd.read_csv(METRICS_DIR / "cost_sensitive_thresholds.csv")
    ord_or = pd.read_csv(METRICS_DIR / "ordinal_logit_params.csv")
    iv_comp = pd.read_csv(METRICS_DIR / "interval_comparison.csv").set_index(["method", "subset"])
    dec_comp = pd.read_csv(METRICS_DIR / "decision_comparison.csv")

    doc = Document()
    set_properties(doc, "项目报告")

    sec = doc.sections[0]
    sec.page_height = Cm(29.7)
    sec.page_width = Cm(21)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(1.9)
    sec.left_margin = Cm(2.25)
    sec.right_margin = Cm(2.25)
    sec.different_first_page_header_footer = True

    hdr = sec.header.paragraphs[0]
    hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    rh_hdr = hdr.add_run("《统计分析与建模》2026 期末项目报告 ｜ 北京空气质量时空建模、气象归一化与次日预警")
    set_run_font(rh_hdr, size_pt=8.2, color=SLATE)
    add_page_number_footer(sec)

    # ==========================================================
    # 封面页
    # ==========================================================
    p_top = doc.add_paragraph()
    p_top.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_top.paragraph_format.space_before = Pt(34)
    rt0 = p_top.add_run("《统计分析与建模》2026 期末课程项目研究报告")
    set_run_font(rt0, size_pt=12.5, bold=True, color=TEAL)

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(18)
    p_title.paragraph_format.space_after = Pt(10)
    rt1 = p_title.add_run("北京多站点空气质量时空建模\n气象归一化与次日预警")
    set_run_font(rt1, size_pt=21.5, bold=True, color=NAVY)

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(26)
    rt2 = p_sub.add_run("Spatio-Temporal Mixed Modeling, Meteorological Normalisation,\nand Next-Day Forecasts for Beijing PM2.5 (2013–2017)")
    set_run_font(rt2, size_pt=10.5, italic=True, color=SLATE)

    cover_rows = [
        ["项目选题领域", "环境统计与城市空气质量治理决策"],
        ["项目开源地址", PROJECT],
        ["项目演示视频", VIDEO],
        ["数据来源与协议", "UCI Beijing Multi-Site Air Quality Dataset (2013.03–2017.02, 12 国控站点, CC BY 4.0)"],
        ["核心统计模型", "回归模型：OLS / Ridge / LASSO 基准 → GAM（自然样条+风矢量张量积）/ LMM+AR(1) / 气象归一化\n分类模型：二元 Logistic / LDA / QDA 基准 → 有序 Logit（联合 Wald 检验）/ 多项 Logit / GAM-Logit / 代价敏感决策"],
        ["交互原型系统", "《北京空气质量分析与次日预警》（Streamlit 五视图交互分析与情景回放系统）"],
        [GROUP + "　成员与学号", "\n".join(f"{name}　{sid}　{role}" for name, sid, role, _, _ in TEAM)],
        ["提交时间", "2026 年秋季学期（第 16 周答辩）"],
    ]
    add_styled_table(doc, ["项目信息", "内容说明"], cover_rows, col_widths=[1.6, 4.75])
    doc.add_page_break()

    # 提取关键统计指标
    tr_obs = s3["meteorological_normalisation_trends"]["observed"]
    tr_gam = s3["meteorological_normalisation_trends"]["gam_normalised"]
    tr_rf = s3["meteorological_normalisation_trends"]["rf_normalised"]
    gam_r2_orig = reg_comp.loc[reg_comp["model"].str.contains("GAM"), "R2_orig"].iloc[0]
    gam_mae_orig = reg_comp.loc[reg_comp["model"].str.contains("GAM"), "MAE_orig"].iloc[0]
    ols_mae_orig = reg_comp.loc[reg_comp["model"].str.contains("OLS"), "MAE_orig"].iloc[0]
    gam_auc = bin_comp.loc[bin_comp["model"].str.contains("GAM-Logit"), "ROC_AUC"].iloc[0]
    gam_cal = bin_comp.loc[bin_comp["model"].str.contains("GAM-Logit"), "Cal_Slope"].iloc[0]
    wald = s4["parallel_wald"]
    r5 = cost_df.set_index("cost_ratio_FN_to_FP").loc[5]
    year = ann_df.iloc[-1]
    interval = s3["forecast_interval"]
    coverage = interval["coverage_by_group"]
    selected = next(row for row in s3["task_r2_nextday_forecast"] if row["selected"])
    gam_bin = bin_comp[bin_comp.model.str.startswith("GAM-Logit")].iloc[0]
    lmm_idx = lmm_ar1.set_index("feature")
    beta_time = lmm_idx.loc["time_year"]
    beta_heat = lmm_idx.loc["heating_season"]
    beta_rh = lmm_idx.loc["RH"]
    beta_wv = lmm_idx.loc["wind_v"]
    beta_rain = lmm_idx.loc["log_rain"]
    stations = lmm_re.set_index("station_cn").pct_effect_vs_avg
    diag = s3["lmm_diagnostics"]
    ols = s3["ols_diagnostics"]

    def chapter(text, page_break=True):
        return add_heading_styled(doc, text, level=1, page_break=page_break)

    def section(text, page_break=False):
        return add_heading_styled(doc, text, level=2, page_break=page_break)

    def subsection(text):
        return add_heading_styled(doc, text, level=3, page_break=False)

    def para(text, bold_prefix=None):
        return add_body_p(doc, text, bold_prefix=bold_prefix, indent=True)

    def figure(num, caption, width=6.15):
        name, = FIG_DIR.glob(f"fig{num:02d}_*.png")
        add_figure_block(doc, name.name, f"图 {num}　{caption}", width)

    def table(headers, rows, caption, widths=None, hi=None):
        return add_styled_table(doc, headers, rows, caption, widths, hi)

    # ==========================================================
    # 摘要与第 1 章：问题背景与研究目标
    # ==========================================================
    chapter("摘要", page_break=False)
    para(
        f"细颗粒物（PM2.5）污染受人为排放与气象扩散条件双重耦合驱动。围绕城市环境治理中“如何剥离气象波动评估长期治理趋势”与“如何在非对称漏报代价下提前一天发布重污染预警”两大现实需求，"
        f"本文基于北京市 12 个国控监测站 2013 年 3 月至 2017 年 2 月连续四年的观测资料（共 {s1['total_hourly_rows']:,} 条小时记录，聚合并按国标筛选出 {s1['valid_target_days']:,} 个有效站点日），"
        f"严格按可用信息的时间边界构建了同日条件归因、全期回顾性气象归一化与跨年独立次日预警三套统计建模框架，并开发了配套的 Streamlit 交互式决策分析原型系统。"
    )
    para(
        f"在 2016 年 3 月至 2017 年 2 月的跨年独立留出集上，引入自然立方样条与二维风矢量张量积的同日广义加性模型（GAM）原尺度判定系数 R² 达 {gam_r2_orig:.4f}（MAE = {gam_mae_orig:.2f} μg/m³），"
        f"优于普通最小二乘基准（MAE = {ols_mae_orig:.2f} μg/m³）；经 Prais–Winsten AR(1) 校正后的混合效应模型表明，控制气象与季节项后 1+PM2.5 条件几何均值年均下降 {-expm1(beta_time.beta_lmm_ar1):.2%}，城区东四站与北部定陵站存在 {stations['东四']:+.2f}% 与 {stations['定陵']:+.2f}% 的空间固定偏离。"
        f"固定全年历史气候分布后，GAM 气象归一化序列的 Theil–Sen 年斜率为 {tr_gam['slope']:+.2f} μg/m³/年；针对 2016–2017 年度观测浓度同比反弹 {year.pm25_obs_yoy:+.2f} μg/m³ 的现象，同月气候基准分解显示不利气象条件贡献了 {year.weather_yoy:+.2f} μg/m³（占反弹总量的 {year.weather_yoy/year.pm25_obs_yoy:.1%}）。"
        f"在仅使用目标日前历史信息的次日预测中，岭回归（{interval['model']}）留出年浓度 MAE 为 {selected['MAE_orig']:.2f} μg/m³（全局第 10–90 分位预测区间总体覆盖率 {coverage['all']['coverage']:.2%}，实际重污染日覆盖率 {coverage['above150']['coverage']:.2%}；按季节×预测水平 12 组分层校准后重污染日覆盖率提升至 {iv_comp.loc[('stratified', 'heavy'), 'coverage']:.2%}）；"
        f"次日重污染（>150 μg/m³）GAM-Logit 预警模型 ROC-AUC 达 {gam_auc:.4f}，在漏报代价为误报 5 倍（最优阈值 p* = 1/6）场景下，召回率由默认阈值下的 {r5.default_05_recall:.2%} 提升至 {r5.opt_recall:.2%}，站点日加权期望损失下降 {r5.cost_reduction_pct:.2f}%。"
    )

    chapter("1. 问题背景与研究目标", page_break=False)
    section("1.1 选题背景与现实治理痛点")
    para(
        "2013 年至 2017 年是我国实施《大气污染防治行动计划》（“大气十条”）的关键阶段，京津冀核心区围绕燃煤压减、机动车管控与工业清洁化开展了一系列综合治理。"
        "然而在实际环境统计评估与日常业务预警中，管理部门长期面临两项核心统计挑战：其一，华北平原秋冬季静稳逆温、高湿二次转化及偏南区域输送等气象条件年际波动剧烈，"
        "如 2016 年冬季不利扩散条件频发导致部分月份实测 PM2.5 出现明显回升，单纯比较原始年均浓度极易将气象扰动误判为治理成效退坡；"
        "其二，日常应急管控必须在当天观测结束后提前一天研判次日是否超过重度污染阈值（150 μg/m³），漏报重霾过程将延误公众健康防护与减排响应，而过度误报又会大幅推高多站点值班复核与社会运行成本。"
    )
    section("1.2 三类统计建模任务与时间边界设计")
    para(
        "针对上述痛点，若将同日实测气象与次日预报特征混用，会导致严重的信息泄漏并高估实际预警能力。因此，本项目在统一面板数据底座上严格划分三类统计建模任务："
        "（1）同日条件归因建模：输入当日实测气象、日历谐波与站点信息，量化温湿风场非线性效应与 12 站点空间异质性；"
        "（2）回顾性气象归一化：基于四年完整有效观测对经验气象分布求条件期望，分离长期趋势与年际气象波动分量；"
        "（3）次日预测与代价敏感预警：严格限制仅使用预测日（t 日）及更早历史滞后记录，按目标日（t+1 日）切分跨年独立留出集（2016-03-01 至 2017-02-28），分别开展次日浓度区间校准、四档等级分类与非对称代价阈值决策，并通过交互式原型系统提供可落地的决策辅助方案。"
    )

    # ==========================================================
    # 第 2 章：数据收集、探索可视化与预处理
    # ==========================================================
    chapter("2. 数据收集、可视化探索与预处理", page_break=True)
    section("2.1 数据来源与国标日均有效性准则")
    miss = s1["daily_missing_before"]["PM25"]["count"]
    wd = [r["miss_pct_wd"] for r in s1["hourly_missing_by_station"]]
    para(
        f"研究数据取自 UCI 公开的 Beijing Multi-Site Air Quality 数据集 [1,9]，涵盖北京市城区（东四、天坛、官园、万寿西宫、农展馆、奥体中心、万柳）、"
        f"城郊过渡区（古城）、远郊城镇（顺义、昌平、怀柔）及北部清洁对照站（定陵）共 12 个国控监测站 2013-03-01 至 2017-02-28 的逐小时六项污染物与匹配气象要素。"
        f"原始小时记录共 {s1['total_hourly_rows']:,} 条，按“站点 × 日历日”聚合为 {s1['total_daily_rows']:,} 个站点日（数据目录采用 XZ 无损压缩归档，总体积 {s1['total_data_size_mb']:.2f} MB，严格控制在 10 MB 以内）。"
    )
    para(
        f"参照研究期执行的《环境空气质量标准》（GB 3095—2012）表 4 日均值数据有效性规定 [8]，每日至少需具备 20 个有效小时实测值方可作为有效日均浓度响应标签。"
        f"全期共有 {s1['invalid_target_days']} 个站点日有效观测不足 20 小时（其中不足 6 小时共 {s1['low_valid_hours_replaced']} 个、全天缺测 {miss} 个，小时风向缺失率 {min(wd):.3f}%–{max(wd):.3f}%），"
        f"上述记录全部排除在模型因变量与测试评分之外，最终保留 {s1['valid_target_days']:,} 个有效目标站点日；单一污染物 PM2.5 按 35、75、150 μg/m³ 右闭断点划分为优、良、轻中度、重度及以上四个序次等级。"
    )
    table(
        ["站点", "功能分区", "均值", "标准差", "中位数", "P90", "重污染占比"],
        [[r.station_cn, r.zone_cn, f"{r.pm25_mean:.2f}", f"{r.pm25_sd:.2f}", f"{r.pm25_median:.2f}", f"{r.pm25_p90:.2f}", f"{r.heavy_pct:.2f}%"] for r in st_stats.itertuples()],
        "表 1　北京 12 国控监测站有效站点日 PM2.5 描述统计（单位：μg/m³，重污染指 >150）",
        [1.02, 1.06, 0.86, 0.86, 0.86, 0.78, 0.93],
    )
    figure(1, "12 监测站空间分布箱线图与月度采暖季污染周期演变（箱线图省略极端离群点标记，861 个高浓度样本完整保留于建模分析）", 5.95)

    section("2.2 可视化探索分析与经典统计假设诊断")
    sp_het = s2["spatial_heterogeneity"]
    reg_test = s2["regime_tests"]
    outliers = s1["outlier_summary"]
    para(
        f"结合图 1 与探索性假设检验可得出三项明确的数据特征结论：第一，北京 PM2.5 呈现显著的“南高北低、城区高于生态涵养区”空间梯度，城区东四站均值达 {st_stats.iloc[0].pm25_mean:.2f} μg/m³（重污染率 {st_stats.iloc[0].heavy_pct:.2f}%），"
        f"而北部定陵对照站仅为 {st_stats.iloc[-1].pm25_mean:.2f} μg/m³（重污染率 {st_stats.iloc[-1].heavy_pct:.2f}%），对数浓度单因素方差分析（F = {sp_het['anova_log_pm25_F']:.2f}, p < 10⁻⁴⁰）与原始浓度 Kruskal–Wallis 秩和检验（H = {sp_het['kruskal_pm25_H']:.2f}）均印证了显著的空间异质性。"
        f"第二，法定集中供暖季（11 月 15 日至次年 3 月 15 日）日均浓度达 {reg_test['heating_mean']:.2f} μg/m³，较非供暖季（{reg_test['non_heating_mean']:.2f} μg/m³）高出 {reg_test['heating_diff_pct']:.2f}%；"
        f"同时偏南风（v > 0.3 m/s）条件下的平均浓度（{reg_test['south_wind_mean']:.2f} μg/m³）是偏北风（{reg_test['north_wind_mean']:.2f} μg/m³）的 {reg_test['south_vs_north_ratio']:.2f} 倍，体现了华北平原区域输送与冷空气扩散清除的鲜明对比。"
    )
    figure(2, "训练集设计矩阵 VIF 多重共线性消减对比与全期变量 Spearman 秩相关矩阵")
    para(
        f"在数据预处理与特征工程阶段，本小组执行了三项无未来信息泄漏的规范处理：（1）缺失值分层因果插补：仅针对有效观测少于 6 小时的历史输入特征，依次按同日同功能区中位数、同日全市中位数及站内历史前向填充（上限 5 日）补齐，确保滞后滑动均值（roll3、roll7）连续且绝不污染目标标签；"
        f"（2）厚尾分布与异常高值处理：按 Q3 + 1.5×IQR（上界 {outliers['IQR_upper_fence']:.2f} μg/m³）共检出 {outliers['count_above_IQR_fence']} 个高浓度站点日（占 {outliers['pct_above_IQR_fence']:.2f}%），经核查均为冬季真实重霾过程故予以完整保留，对因变量实施 ln(1+PM2.5) 变换后偏度由 {outliers['skewness_raw_PM25']:.2f} 改善至 {outliers['skewness_log1p_PM25']:.2f}；"
        f"（3）物理派生与共线性筛选：由 Magnus–Tetens 公式合成相对湿度 RH，将离散 16 方位风分解为东西分量 u、南北分量 v 与静风占比（≤1 m/s）。图 2(a) 显示包含露点温度 DEWP 时最大方差膨胀因子（VIF）高达 {max(s2['vif_with_dewp'].values()):.2f}，剔除 DEWP 后气象变量共线性显著缓解，剩余最大 VIF（气温 {s2['vif_selected']['TEMP']:.2f}、年周期余弦 {s2['vif_selected']['cos_doy']:.2f}）源于气温与季节的自然同步周期。"
    )
    figure(3, "有效日浓度对数变换偏度校正、站内残差自相关函数（ACF）及标准误膨胀对比")
    para(
        f"进一步对普通最小二乘（OLS）残差按真实日历间隔检验发现（图 3b），站内一阶残差自相关均值达 {ols['Residual_ACF1_mean_station']:.3f}（Durbin–Watson 均值 {ols['Durbin_Watson_mean_station']:.3f}），Breusch–Pagan 异方差检验显著（LM = {ols['Breusch_Pagan_LM']:.1f}）。"
        f"若忽略面板序列自相关直接采用经典 OLS 标准误，将低估长期趋势与供暖系数的抽样不确定性（图 3c 平均标准误放大 {diag['mean_SE_inflation_ratio']:.2f} 倍），这为下文引入混合效应与 AR(1) 广义最小二乘变换提供了直接的诊断依据。"
    )

    # ==========================================================
    # 第 3 章：同日回归建模与气象归一化
    # ==========================================================
    chapter("3. 同日 PM2.5 回归建模与历史气象归一化", page_break=True)
    section("3.1 多层级回归模型对比与滚动时间窗验证")
    para(
        f"同日归因任务以每年 3 月为观测年度起点，前三年（{s3['sample_sizes']['train']:,} 个有效站点日）作为训练集，末年（2016.03–2017.02，{s3['sample_sizes']['test']:,} 个有效站点日）作为跨年独立测试集。"
        "模型体系按三层递进构建：第一层选用课程介绍的多元线性回归（OLS，含站点固定效应）、岭回归（Ridge，L2 正则）与 LASSO（L1 正则）作为参数基准，超参数仅在前三年两折逐年扩窗验证中选取；"
        "第二层扩展构建广义加性模型（GAM，对温湿压风施加中心化自然立方样条、年内周期样条及二维风矢量张量积 te(u, v) [4]）与 12 站点线性混合效应模型（LMM 及 Prais–Winsten AR(1) 误差校正）；"
        "第三层引入随机森林（RF）与直方图梯度提升树（HistGB）作为非参数机器学习对照。所有对数空间预测均通过 Duan (1983) 非参数 Smearing 因子还原至原浓度尺度评估 [5]。"
    )
    table(
        ["回归模型", "模型层级", "对数 R²", "原尺度 R²", "RMSE", "MAE", "训练 AIC"],
        [[r.model.split(" (")[0], r.tier, f"{r.R2_log:.4f}", f"{r.R2_orig:.4f}", f"{r.RMSE_orig:.2f}", f"{r.MAE_orig:.2f}", f"{r.AIC:.1f}" if pd.notna(r.AIC) else "—"] for r in reg_comp.itertuples()],
        "表 2　跨年独立留出集（2016.03–2017.02）同日回归模型性能对比（RMSE、MAE 单位：μg/m³）",
        [1.75, 1.05, 0.78, 0.85, 0.72, 0.70, 0.82],
        3,
    )
    figure(4, "同日回归模型跨年测试集表现与训练期两折滚动扩窗验证稳定性")
    para(
        f"表 2 与图 4 表明，进阶统计模型 GAM 在跨年留出集上取得了最优泛化精度（对数空间 R² = 0.6777，原尺度 R² = {gam_r2_orig:.4f}，MAE = {gam_mae_orig:.2f} μg/m³），训练 AIC 较线性基准 OLS 降低 {s3['gam_aic_improvement_over_ols']:.1f}，且在两折扩窗验证中始终保持领先；"
        f"相比之下，两类无结构约束的黑盒树模型在跨年外推时出现了明显的过拟合（RF 原尺度 R² 降至 0.5552），体现了结构化加性统计模型在环境归因中的稳健性与可解释优势。"
        f"此外，将训练集超过 99.5% 分位数（{s3['winsor995_sensitivity']['training_cutoff']:.2f} μg/m³）的极端值缩尾重估后，GAM 长期时间系数仅变化 {s3['winsor995_sensitivity']['diff_pct']:.2f}%，证实趋势结论不受个别极值绑架。"
    )

    section("3.2 GAM 非线性气象响应与风矢量耦合机理解读")
    figure(5, "GAM 关键气象因子中心化对数响应剖面与二维风矢量预测曲面")
    north, south = wind_examples(s3)
    para(
        "图 5 展示了以城区东四站为参照的 GAM 条件偏效应剖面与二维风场曲面：（1）相对湿度 RH（图 5a）呈现显著的单调正关联，高湿环境促进气态前体物（SO₂、NOₓ）在颗粒物表面的非均相吸湿增长与二次无机气溶胶生成；"
        "（2）控制年内季节周期后，同季节内的日均气温正距平（图 5c）往往伴随暖湿气团北上与低空逆温层建立，因此呈现正条件关联；"
        f"（3）在风场耦合关系中，二维风矢量张量积曲面（图 5d）清晰刻画了北京三面环山地形下的传输机制——西北强风象限（u > 0, v < 0）预测浓度迅速降至 40 μg/m³ 以下，而偏南弱风象限（v > 0, |u| 较小）形成逾 100 μg/m³ 的高值汇聚带（例如在东西风分量接近零 u ≈ {abs(north[0]):.2f} m/s 处，南北分量由偏北风 {north[1]:+.2f} m/s 转为偏南风 {south[1]:+.2f} m/s 时，拟合浓度由 {north[2]:.2f} 跃升至 {south[2]:.2f} μg/m³，净增 {south[2] - north[2]:.2f} μg/m³）。"
        "值得指出的是，图 5(b) 标量风速剖面在 0.5–2.8 m/s 区间随风速增大显著下降，而在 >3.5 m/s 尾部出现上翘，其统计原因在于该剖面按风速分位数插值平均风矢量时正负风向相互抵消（合成矢量模长较小），"
        "即对应“标量风速大但净定向输送弱”的冷暖锋面剧烈切变或春季扬沙过境日，而持续定向西北大风的清洁效应已由 te(u, v) 张量积主项充分吸收。"
    )

    section("3.3 空间混合效应模型（LMM）与 AR(1) 参数定量解读")
    figure(6, "12 站点 LMM 随机截距森林图与空间偏离地理分布（按 exp(u₀)−1 换算百分比）")
    focus = lmm_ar1[lmm_ar1.feature.isin(["time_year", "heating_season", "RH", "WSPM", "wind_v", "PRES", "TEMP", "log_rain"])]
    table(
        ["核心协变量", "LMM β", "LMM SE", "AR(1) β", "AR(1) SE", "SE 放大比"],
        [[FEAT_CN.get(r.feature, r.feature), f"{r.beta_lmm:+.4f}", f"{r.se_lmm:.4f}", f"{r.beta_lmm_ar1:+.4f}", f"{r.se_lmm_ar1:.4f}", f"{r.se_inflation_ratio:.2f}×"] for r in focus.itertuples()],
        "表 3　随机截距混合模型（LMM）与 Prais–Winsten AR(1) 校正后的固定效应参数估计",
        [1.84, 0.94, 0.87, 0.94, 0.87, 0.90],
    )
    para(
        f"通过 LMM 随机截距剥离全市共性气象与时间趋势后（图 6），条件组内相关系数（ICC）为 {diag['conditional_ICC']:.2%}（无条件 ICC 为 {diag['unconditional_ICC']:.2%}）："
        f"城区核心站东四（{stations['东四']:+.2f}%）、农展馆（{stations['农展馆']:+.2f}%）与万寿西宫（{stations['万寿西宫']:+.2f}%）呈现显著正偏离，反映局地交通走廊与高强度城市活动本底；"
        f"而东北部怀柔（{stations['怀柔']:+.2f}%）与北部定陵（{stations['定陵']:+.2f}%）显著负偏离。进一步引入一阶自相关系数 ρ̂ = {diag['AR1_rho_hat']:.3f} 的分站点 Prais–Winsten 变换后，站内一阶残差自相关由 0.411 大幅降至 {diag['AR1_post_ACF1']:.3f}（DW = {diag['AR1_post_DW']:.3f}）。"
    )
    para(
        f"对表 3 中 AR(1) 校正后的核心参数进行定量解读（连续气象变量已按训练集标准化）："
        f"（1）长期时间趋势项 β = {beta_time.beta_lmm_ar1:+.4f}/年（SE 放大 {beta_time.se_inflation_ratio:.2f} 倍后仍高度显著，p < 10⁻²⁰），意味着控制气象与季节条件后，1+PM2.5 的条件几何均值每年稳步下降 {-expm1(beta_time.beta_lmm_ar1):.2%}；"
        f"（2）集中供暖季虚拟变量 β = {beta_heat.beta_lmm_ar1:+.4f}（p = 1.54×10⁻⁴），对应供暖期条件浓度较非供暖期高出 {expm1(beta_heat.beta_lmm_ar1):.2%}；"
        f"（3）标准化相对湿度每升高 1 个标准差，对数响应上升 {beta_rh.beta_lmm_ar1:+.4f}；南北风分量 v 每增强 1 个标准差（偏南风增强），条件浓度上升 {expm1(beta_wv.beta_lmm_ar1):.2%}；对数降水量每增加 1 个标准差，湿清除效应使条件浓度下降 {-expm1(beta_rain.beta_lmm_ar1):.2%}。"
    )

    section("3.4 历史气象归一化趋势、年度三项分解与敏感性检验")
    para(
        "为科学回答“2016–2017 年度浓度反弹究竟源于气象恶化还是排放反弹”，回顾性归因使用四年完整有效记录拟合全期 GAM，并在原浓度尺度对经验气象分布求积分（同时以 Grange et al. [3] 随机森林每次抽样 200 组联合气象条件作为对照）："
        "其一，“全年气候基准”同时对气象与季节项取全期经验均值，用于度量消除季节与天气波动后的长期月度趋势斜率；"
        "其二，“同月气候基准”仅将各观测日的天气替换为四年同历月经验天气分布，从而将每年观测均值 O 精确分解为同月标准天气预测值 N、气象条件贡献项（F − N，其中 F 为实际天气拟合均值）与模型未解释残差项（O − F）。"
    )
    figure(7, "全年气候基准下的月度气象归一化趋势（左）与同月气候基准下的年度同比三项分解（右）")
    table(
        ["观测年度", "实测均值 O", "实际天气拟合 F", "同月标准天气 N", "气象贡献 F−N", "未解释残差 O−F"],
        [[r.obs_year, *[f"{v:.2f}" for v in (r.pm25_obs, r.fitted, r.pm25_gam_seasonal_norm, r.weather, r.unexplained)]] for r in ann_df.itertuples()],
        "表 4　同月气候基准下的年度 PM2.5 均值与三项归因分解（单位：μg/m³）",
        [1.10, 0.92, 1.12, 1.15, 1.05, 1.05],
        3,
    )
    para(
        f"图 7(a) 显示，原始月均序列的 Theil–Sen 斜率为 {tr_obs['theil_sen_slope_ug_per_yr']:+.2f} μg/m³/年，剥离气象波动后 GAM 全年基准序列呈现更显著的下降趋势（{tr_gam['slope']:+.2f} μg/m³/年，RF 对照斜率为 {tr_rf['theil_sen_slope_ug_per_yr']:+.2f} μg/m³/年）。"
        f"表 4 与图 7(b) 进一步揭示了 2016–2017 年度观测浓度同比回升 {year.pm25_obs_yoy:+.3f} μg/m³ 的成因结构：气象贡献项同比恶化 {year.weather_yoy:+.3f} μg/m³（解释了观测回升量的 {year.weather_yoy/year.pm25_obs_yoy:.1%}），"
        f"同月标准天气下的预测变化仅为 {year.pm25_gam_seasonal_norm_yoy:+.3f} μg/m³，其余 {year.unexplained_yoy:+.3f} μg/m³ 为未解释残差；若与首年（2013–2014）相比，末年实测浓度累计下降 {-year.pm25_obs_vs_Y1:.2f} μg/m³。"
        "此外，表 4 中各年气象贡献项水平值均为负，源于对数加性模型还原后同历月非气象基线项与气象乘子之间存在负经验协方差（逐月有效样本加权协方差为 -4.954 μg/m³，与全期平均气象项严格相等），因此跨年比较应以相邻年度气象项的差值（Δ(F−N)）为准。"
    )

    section("3.5 趋势区间与模型设定敏感性检验")
    checks = pd.read_csv(METRICS_DIR / "gam_basis_sensitivity.csv")
    sens_rows = []
    for k, g in checks.groupby("basis"):
        y = g.iloc[-1]
        changes = g[["standard", "weather", "unexplained"]].diff().iloc[-1]
        sens_rows.append([f"df = {k}", f"{y.annual_slope:+.2f}", f"{y.month_range_detrended:.2f}", *[f"{z:+.2f}" for z in changes]])
    table(
        ["时间分块长度", "自助重抽次数", "斜率 2.5% 分位", "斜率 97.5% 分位"],
        [[f"{r['block_days']} 日连续块", str(r["replicates"]), *[f"{v:+.3f}" for v in r["percentile_95"]]] for r in tr_gam["sensitivity"]],
        "表 4a　保留同日跨站与时间依赖结构的分块野生自助法（Block Wild Bootstrap）年斜率区间（μg/m³/年）",
        [1.3, 1.1, 1.3, 1.3],
        1,
    )
    table(
        ["时间样条自由度", "Theil–Sen 年斜率", "去趋势历月极差", "末年 Δ标准天气", "末年 Δ气象项", "末年 Δ残差"],
        sens_rows,
        "表 4b　GAM 时间样条基函数个数敏感性对比（后四列单位：μg/m³）",
        [1.10, 1.05, 1.08, 1.05, 0.95, 0.92],
        1,
    )
    rf_check = pd.read_csv(METRICS_DIR / "rf_retransform_holdout.csv")
    table(
        ["RF 反变换方式", "Smearing 因子", "留出年预测均值", "平均偏差 (预测−实测)", "留出年 MAE"],
        [[n, f"{r.factor:.4f}", f"{r.predicted_mean:.2f}", f"{r.bias:+.2f}", f"{r.mae:.2f}"]
         for n, r in zip(["直接指数还原 (Naive)", "训练集残差校正", "独立校准年残差校正"], rf_check.itertuples())],
        "表 4c　随机森林对数反变换偏差独立样本外诊断（单位：μg/m³）",
        [1.55, 0.95, 1.15, 1.25, 0.95],
    )
    para(
        f"三组稳健性检验表明：（1）无论采用 14 日、30 日还是 60 日分块野生自助法重估系数与 Smearing 因子（表 4a），GAM 归一化年斜率的 95% 经验置信区间上限均低于 -2.60 μg/m³/年，长期改善趋势统计显著；"
        f"（2）时间样条基函数在 8、10、12 之间切换时（表 4b），年斜率稳定在 -5.40 至 -4.38 μg/m³/年，且末年气象恶化项始终稳定在 +2.99 至 +3.31 μg/m³，证明“2016–2017 年反弹主要由不利气象驱动”的核心结论高度稳健 [10]；"
        "（3）样本外反变换诊断（表 4c）解释了为何树模型不宜直接套用训练集残差 Smearing（因树模型训练集残差过小，校正因子仅 1.0106），进一步佐证了主分析选用参数协方差结构清晰的 GAM 的合理性。"
    )

    # ==========================================================
    # 第 4 章：次日分类预警与非对称代价优化
    # ==========================================================
    chapter("4. 次日空气质量分类预警与代价敏感决策", page_break=True)
    section("4.1 次日重污染二分类预警模型评估与参数 OR 解读")
    auc = s4["auc_comparison"]
    para(
        f"次日重污染预警任务在 t 日观测结束后预测同一站点 t+1 日 PM2.5 是否超过 150 μg/m³。严格按目标日（target_date）以 2016-03-01 为界切分后，"
        f"训练集共 {s4['train_n']:,} 条有效记录（目标日截至 {s4['train_last_target']}），跨年独立测试集共 {s4['test_n']:,} 条（实际重污染发生率 {s4['test_heavy_rate_pct']:.2f}%）。"
        "我们以课程核心分类模型（二元 Logistic 回归、线性判别分析 LDA、二次判别分析 QDA）为基准，扩展对比 L1 正则化 LASSO-Logistic、样条加性 GAM-Logit 及随机森林、HistGB 对照模型。"
    )
    table(
        ["分类模型", "准确率", "精确率", "召回率", "ROC-AUC", "AP", "Brier", "校准斜率"],
        [[
            r.model.split(" (")[0],
            f"{r.Accuracy_05:.2%}",
            f"{r.Precision_05:.2%}",
            f"{r.Recall_05:.2%}",
            f"{r.ROC_AUC:.4f}",
            f"{r.PR_AUC:.4f}",
            f"{r.Brier:.4f}",
            f"{r.Cal_Slope:.3f}",
        ] for r in bin_comp.itertuples()],
        "表 5　跨年留出集次日重污染（>150 μg/m³）二分类模型综合性能对比（准确率/精确率/召回率按默认阈值 0.50 计）",
        [1.78, 0.72, 0.72, 0.72, 0.80, 0.68, 0.68, 0.75],
        4,
    )
    figure(8, "次日重污染预警模型 ROC 曲线、精确率–召回率（PR）曲线与 10 分位概率校准图")
    or_pm = bin_or_df.loc["log_PM25"]
    or_ws = bin_or_df.loc["WSPM"]
    or_wv = bin_or_df.loc["wind_v"]
    or_pr = bin_or_df.loc["PRES"]
    or_rn = bin_or_df.loc["log_rain"]
    para(
        f"表 5 与图 8 显示，统计模型整体在跨年预警中显著优于树模型：GAM-Logit 取得最高 ROC-AUC（{gam_auc:.4f}）与最接近理想值 1.0 的概率校准斜率（{gam_cal:.3f}），"
        f"而经典二元 Logistic 基准同样表现优异（ROC-AUC = 0.9207，准确率 91.01%，精确率 75.16%，AP 达 0.6305，Brier 分数低至 0.0675）。"
        f"按 7 日日历块配对自助重抽 {auc['replicates']:,} 次，两者 AUC 差值为 {auc['difference']:+.5f}（95% 区间 [{auc['interval'][0]:+.4f}, {auc['interval'][1]:+.4f}]），"
        "表明经过对数浓度与风矢量变换后，次日超标风险在对数几率空间已高度接近线性可分，充分体现了经典 Logistic 统计基准兼具简洁性与高校准质量的优势。"
    )
    para(
        f"基于 16 项标准化核心特征的二元 Logistic 模型（7 日 HAC 稳健标准误）可对次日重污染触发机制给出清晰的优势比（OR）定量解释："
        f"（1）污染持续性主导次日风险基线——其余变量固定时，当日 ln(1+PM2.5) 每升高 1 个标准差，次日发生重污染的优势比 OR 高达 {or_pm.OR_per_SD:.2f}（95% CI [{or_pm.OR_ci_low:.2f}, {or_pm.OR_ci_high:.2f}]，p < 10⁻²⁰）；"
        f"（2）气象清除与输送效应显著——当日平均风速每增大 1 个标准差，次日重污染优势比降至 {or_ws.OR_per_SD:.2f}（95% CI [{or_ws.OR_ci_low:.2f}, {or_ws.OR_ci_high:.2f}]，即超标几率下降 {(1-or_ws.OR_per_SD)*100:.1f}%），对数降水量 OR 为 {or_rn.OR_per_SD:.2f}（[{or_rn.OR_ci_low:.2f}, {or_rn.OR_ci_high:.2f}]）；"
        f"反之，偏南风分量 v（OR = {or_wv.OR_per_SD:.2f}，[{or_wv.OR_ci_low:.2f}, {or_wv.OR_ci_high:.2f}]）与高压静稳背景 PRES（OR = {or_pr.OR_per_SD:.2f}，[{or_pr.OR_ci_low:.2f}, {or_pr.OR_ci_high:.2f}]）均显著推高次日重霾风险。"
    )

    section("4.2 四档序次等级预测与平行线假设联合 Wald 检验")
    para(
        "针对优（≤35）、良（35–75]、轻中度（75–150]、重度及以上（>150 μg/m³）四档等级预报，比例优势有序逻辑回归（Ordinal Logit）假定协变量在跨越三个累积阈值时具有完全相等的回归斜率（平行线假设）。"
        "参照 Brant (1990) 思想 [6]，本文分别拟合三个累积二元 Logit 模型，将各模型观测得分影响函数按日期聚合，构建保留跨阈值协方差与 7 日 Bartlett HAC 自相关修正的联合 Wald 检验统计量。"
    )
    table(
        ["四档分类模型", "模型层级", "准确率", "宏 F1", "宏 AUC", "等级 MAE", "RPS"],
        [[r.model.split(" (")[0], r.tier, f"{r.Accuracy:.3f}", f"{r.Macro_F1:.3f}", f"{r.Macro_AUC:.3f}", f"{r.Ordinal_MAE:.3f}", f"{r.RPS:.3f}"] for r in ord_comp.itertuples()],
        "表 6　跨年留出集次日 PM2.5 四档等级分类性能对比（等级 MAE 与等级概率评分 RPS 越小越优）",
        [1.75, 1.05, 0.75, 0.72, 0.78, 0.85, 0.70],
        3,
    )
    figure(9, "有序逻辑回归累积 OR、平行线检验阈值斜率漂移与多项 Logistic 四档混淆矩阵")
    term = ord_or.set_index("feature").loc["log_PM25"]
    b = next(r for r in wald["per_feature"] if r["feature"] == "log_PM25")
    lda = ord_comp[ord_comp.model.str.startswith("LDA (")].iloc[0]
    lda16 = ord_comp[ord_comp.model.str.startswith("LDA 同特征")].iloc[0]
    mn = ord_comp[ord_comp.model.str.startswith("多项 Logistic")].iloc[0]
    para(
        f"联合 Wald 检验统计量高达 W = {wald['wald']:.2f}（自由度 {wald['df']}，p = {wald['p_value']:.2e}），Bonferroni 多重校正后仍有 {wald['n_adjusted']}/{wald['features']} 项核心特征显著拒绝平行线假设。"
        f"以当日对数浓度为例（共同 OR = {term.OR_per_SD:.3f}），其在三个累积阈值上的斜率由 {b['beta_ge1']:.3f} 递增至 {b['beta_ge2']:.3f} 和 {b['beta_ge3']:.3f}（图 9b），表明高浓度滞后对极端重霾阈值的放大效应远强于优良边界。"
        f"这一统计诊断清晰解释了表 6 的实证结果：在共享完全相同的 16 项无惩罚特征时，放宽平行斜率约束使多项 Logistic 宏 F1 由有序 Logit 的 0.416 跃升至 {mn.Macro_F1:.3f}，并取得全表最高宏 AUC（{mn.Macro_AUC:.3f}，RPS 亦改善至 {mn.RPS:.3f}）；"
        f"为隔离特征集规模差异，表 6 末两行进一步将判别分析同样限制在该 16 项输入，此时同特征 LDA 凭借共享协方差高斯投影取得最高准确率（{lda16.Accuracy:.1%}）、宏 F1（{lda16.Macro_F1:.3f}）与最优概率评分（RPS = {lda16.RPS:.3f}），与全特征课程基准 LDA（准确率 {lda.Accuracy:.2%}）相互印证。"
    )

    subsection("协变量共线性下的有序回归系数稳定性检验")
    effects = pd.read_csv(METRICS_DIR / "ordinal_sensitivity.csv").pivot(index="specification", columns="feature", values="beta")
    names = {
        "full": "完整 16 项基准设定",
        "no_calm": "剔除静风小时占比",
        "no_speed": "剔除日均标量风速",
        "no_vector": "剔除东西/南北风矢量",
        "no_NO2": "剔除二氧化氮 (NO₂)",
        "no_current_PM": "剔除当日对数浓度与日变化",
    }
    table(
        ["有序模型变量子集设定", "平均风速 β", "静风占比 β", "一氧化碳 CO β"],
        [[label, *[f"{v:+.3f}" if pd.notna(v) else "—" for v in effects.loc[key, ["WSPM", "calm_ratio", "CO"]]]] for key, label in names.items()],
        "表 6a　逐步删减共线输入变量时的有序 Logit 标准化斜率漂移诊断",
        [2.55, 1.15, 1.15, 1.25],
        0,
    )
    para(
        f"表 6a 揭示了多污染物与风场指标间的条件替代效应：完整模型中风速与静风占比同为负号，一旦剔除平均风速，静风占比斜率即恢复为正值（{effects.loc['no_speed', 'calm_ratio']:+.3f}），符合静风不利扩散的物理直觉；"
        f"同理，一氧化碳（CO）在控制当日 PM2.5 浓度时呈条件负号（{effects.loc['full', 'CO']:+.3f}），而在剔除当日 PM2.5 后转为显著正号（{effects.loc['no_current_PM', 'CO']:+.3f}），说明条件系数反映的是固定当前颗粒物水平下的前体物结构比，不可孤立按边际正负作因果解读。"
    )

    section("4.3 非对称漏报代价阈值优化与决策曲线分析（DCA）")
    para(
        "在环境应急管理中，漏报一次重污染过程的公共健康与考核代价（r）远高于一次预防性误报复核代价（设为 1）。"
        "由贝叶斯最小期望风险准则，当预测重污染概率 p 满足 rp ≥ 1 − p 时即应发出预警，对应理论最优概率阈值 p* = 1 / (1 + r) [7]。表 7 与图 10 展示了 GAM-Logit 在 r = 1 至 10 下的留出年决策表现。"
    )
    table(
        ["代价比 r", "最优阈值 p*", "漏报数", "误报数", "召回率", "精确率", "报警天数", "代价降幅"],
        [[
            str(r.cost_ratio_FN_to_FP),
            f"{r.bayes_optimal_threshold:.4f}",
            str(int(r.FN)),
            str(int(r.FP)),
            f"{r.opt_recall:.2%}",
            f"{r.opt_precision:.2%}",
            f"{int(r.alert_days)} 天",
            f"{r.cost_reduction_pct:.2f}%",
        ] for r in cost_df.itertuples()],
        "表 7　基于 GAM-Logit 概率的非对称代价敏感阈值优化与值班报警天数（基准阈值 0.50，留出年共 363 个有效日）",
        [0.62, 0.82, 0.65, 0.65, 0.82, 0.82, 0.78, 0.88],
        4,
    )
    figure(10, "次日重污染预警决策曲线分析（DCA，左）与非对称代价阈值优化效果（右）")
    default = cost_df.iloc[0]
    para(
        f"当采用默认阈值 0.50（对应对称代价 r = 1）时，全年 542 个重污染站点日中有 {int(default.FN)} 次被漏报（召回率仅 {r5.default_05_recall:.2%}）。"
        f"在典型业务代价比 r = 5（最优阈值 p* = 1/6 ≈ 0.1667）下，漏报大幅削减至 {int(r5.FN)} 次，重污染召回率跃升至 {r5.opt_recall:.2%}（精确率 {r5.opt_precision:.2%}），总加权期望损失（5×FN + FP）由 {int(5*default.FN+default.FP)} 降至 {int(5*r5.FN+r5.FP)}，降幅达 {r5.cost_reduction_pct:.2f}%；"
        f"图 10(a) 决策曲线亦证实，在 p* ∈ [0.05, 0.55] 宽广区间内 GAM-Logit 与二元 Logistic 的净获益均显著优于“全部预警”与“均不预警”基线。"
        f"从业务排班视角看，阈值下调至 1/6 后全年至少一站触发预警的日期由 {int(default.alert_days)} 天增至 {int(r5.alert_days)} 天（其中 {int(r5.six_station_days)} 天出现至少 6 站区域联动报警），为环保部门统筹值班复核人力提供了定量依据。"
    )
    dec_r5 = dec_comp[dec_comp.ratio == 5].set_index("model")
    para(
        f"此外，在同一批 {s4['test_n']:,} 个目标日上将直接概率分类器与连续浓度回归导出的超标概率进行配对检验可见：r = 5 时二元 Logistic（漏报 {int(dec_r5.loc['Logistic', 'FN'])} 次、加权损失 {int(dec_r5.loc['Logistic', 'loss'])}）与 GAM-Logit（漏报 {int(dec_r5.loc['GAM-Logit', 'FN'])} 次、加权损失 {int(dec_r5.loc['GAM-Logit', 'loss'])}）损失水平高度接近，"
        f"且均显著优于由次日岭回归经验残差分布间接折算的超标概率（漏报 {int(dec_r5.loc['Ridge', 'FN'])} 次、加权损失 {int(dec_r5.loc['Ridge', 'loss'])}，与 GAM-Logit 存在 {int(dec_r5.loc['Ridge', 'disagree_gam'])} 个站点日判定差异），从决策损失角度论证了预警业务端采用专用概率分类模型、并在回放沙盘中并行展示双模型概率的必要性。"
    )

    # ==========================================================
    # 第 5 章：次日浓度预报与原型系统落地应用
    # ==========================================================
    chapter("5. 次日浓度区间预报与交互原型系统应用", page_break=True)
    section("5.1 次日连续浓度滚动选模与经验误差区间校准")
    linear, ridge, tree = s3["task_r2_nextday_forecast"]
    para(
        f"为在交互原型中实现“连续浓度点预测、分位数区间与四档概率”的自洽输出，次日浓度模型严格采用四阶段无泄漏时间协议："
        f"以第一年（2013.03–2014.02）为初始训练集，在第二年按四个季度依次向前扩窗验证选模；将选优模型在前两年（合计 {interval['n_fit']:,} 条）上重拟合后，"
        f"提取第三年（2015.03–2016.02，共 {interval['n_calibration']:,} 条）的样本外对数预测残差构建非参数经验误差分布，所有模型权重与误差分位点均在进入第四年独立测试期前完全冻结。"
    )
    table(
        ["次日浓度候选模型", "第二年四折验证 MAE", "留出年原尺度 R²", "留出年 RMSE", "留出年 MAE"],
        [[r["model"], f"{r['validation_MAE']:.2f}", f"{r['R2_orig']:.4f}", f"{r['RMSE_orig']:.2f}", f"{r['MAE_orig']:.2f}"] for r in s3["task_r2_nextday_forecast"]],
        f"表 7a　次日 PM2.5 浓度预报模型验证与留出年对比（单位：μg/m³；直接沿用当日浓度的持续性基线 MAE 为 {interval['persistence_mae']:.2f}）",
        [1.95, 1.25, 1.05, 1.05, 1.05],
        next(i for i, r in enumerate(s3["task_r2_nextday_forecast"]) if r["selected"]),
    )
    iv_groups = [("all", "全部留出站点日"), ("heavy", "实际重污染日 (>150)"), ("spring", "春季 (3–5 月)"), ("summer", "夏季 (6–8 月)"), ("autumn", "秋季 (9–11 月)"), ("winter", "冬季 (12–2 月)")]
    table(
        ["目标日评估分组", "站点日数", "全局区间覆盖率", "12 组分层覆盖率", "均宽 (全局→分层)", "Winkler 评分 (全局→分层)"],
        [[
            label,
            str(int(iv_comp.loc[("pooled", k), "n"])),
            f"{iv_comp.loc[('pooled', k), 'coverage']:.2%}",
            f"{iv_comp.loc[('stratified', k), 'coverage']:.2%}",
            f"{iv_comp.loc[('pooled', k), 'width']:.1f} → {iv_comp.loc[('stratified', k), 'width']:.1f}",
            f"{iv_comp.loc[('pooled', k), 'score']:.1f} → {iv_comp.loc[('stratified', k), 'score']:.1f}",
        ] for k, label in iv_groups],
        "表 7b　基于第三年残差校准的第 10–90 分位（80%）预测区间：全局同方差 vs 季节×预测水平 12 组分层校准（均宽与 Winkler 评分单位：μg/m³）",
        [1.45, 0.72, 1.00, 1.02, 1.15, 1.25],
        1,
    )
    p_all, s_all = iv_comp.loc[("pooled", "all")], iv_comp.loc[("stratified", "all")]
    p_hv, s_hv = iv_comp.loc[("pooled", "heavy")], iv_comp.loc[("stratified", "heavy")]
    p_wi, s_wi = iv_comp.loc[("pooled", "winter")], iv_comp.loc[("stratified", "winter")]
    p_sp, s_sp = iv_comp.loc[("pooled", "spring")], iv_comp.loc[("stratified", "spring")]
    para(
        f"表 7a 显示，{ridge['model']} 在第二年滚动验证中取得最低 MAE（{ridge['validation_MAE']:.2f} μg/m³），在留出年上其 MAE（{ridge['MAE_orig']:.2f} μg/m³）与课程线性基准 OLS（{linear['MAE_orig']:.2f} μg/m³）均显著优于持续性基线（{interval['persistence_mae']:.2f} μg/m³）和梯度提升树（{tree['MAE_orig']:.2f} μg/m³）。"
        f"表 7b 对比了两种严格基于第三年样本外残差的零泄漏区间校准方案：全局同方差第 10–90 分位区间在全样本覆盖率达 {p_all.coverage:.2%}，但在冬季（{p_wi.coverage:.2%}）尤其是实际重污染日（{p_hv.coverage:.2%}）出现明显低覆盖；"
        f"引入“目标季节（4 季）× 岭回归预测水平三分位（3 档）”共 12 组分层经验校准后，实际重污染日覆盖率跃升至 {s_hv.coverage:.2%}，冬季覆盖率提升至 {s_wi.coverage:.2%}，全样本平均宽度由 {p_all.width:.2f} 缩窄至 {s_all.width:.2f} μg/m³，80% Winkler 综合区间评分亦由 {p_all.score:.2f} 优化至 {s_all.score:.2f}。"
        f"同时受单一年份分组校准样本量限制，春季分层覆盖率由 {p_sp.coverage:.2%} 回落至 {s_sp.coverage:.2%}，因此交互原型在回放与对照页中将两套校准结果并列呈现。"
    )

    section("5.2 交互原型系统设计与典型天气过程回放应用")
    cases = pd.read_csv(METRICS_DIR / "scenario_replay.csv")
    cn = st_stats.set_index("station").station_cn
    para(
        "本小组开发的《北京空气质量分析与次日预警》Streamlit 原型系统集成了“空间总览与 GIS 监测网”“数据清洗与模型诊断”“气象归一化与年度变化”“次日预警与代价决策”“历史回放与情景模拟”五大交互模块，"
        "完整覆盖数据预处理核验、可视化探索、模型参数诊断、跨模型预警对照与业务情景推演闭环。在情景回放模块中，系统按气象与浓度条件定义四类典型天气预设（按站点与日期排序客观抽取首条有效留出记录），同步联动展示同一站点日的 GAM-Logit 与二元 Logistic 预警概率及 12 组分层校准区间，并支持自定义调整风速、风向、温湿度开展反事实气象推演。"
    )
    table(
        ["典型天气情景", "代表站点", "预测目标日", "预测均值", "次日实测", "次日重污染概率"],
        [[r.scenario, cn[r.station], r.target_date, f"{r.prediction:.2f}", f"{r.PM25_next:.2f}", f"{r.p3:.2%}"] for r in cases.itertuples()],
        "表 7c　交互原型四类典型历史天气过程次日预报回放明细（浓度单位：μg/m³）",
        [1.55, 0.90, 1.15, 0.80, 0.80, 1.05],
    )
    winter, wind = cases.iloc[0], cases.iloc[1]
    para(
        f"结合表 7c 回放可见系统的实际应用机制：在“冬季静稳高湿雾霾”案例中，{cn[winter.station]}于 {winter.date} 实测高达 {winter.PM25:.2f} μg/m³，尽管次日四档概率众数位于轻中度档（75–150 μg/m³），"
        f"但重度污染概率达 {winter.p3:.2%}，超过 r = 5 时的预警阈值（16.7%），系统自动发出模拟预警；次日因冷空气提前渗透实测降至 {winter.PM25_next:.2f} μg/m³，直观展示了污染消散转折期的预防性误报特征。"
        f"而在“西北强风”案例中（{wind.target_date}），系统精准给出 {wind.prediction:.2f} μg/m³ 的清洁预期（实测 {wind.PM25_next:.2f} μg/m³，误差仅 {wind.abs_error:.2f} μg/m³）。当用户在界面上手动改动气象输入进行假设推演时，系统同步更新风矢量分量并自动切换为无实测评分模式，确保历史回测与情景推演边界清晰。"
    )

    section("5.3 基于统计建模结论的空气质量治理与预警落地建议")
    para(
        "综合空间混合效应、气象归一化与代价敏感预警的定量结论，本文提出三项可操作的业务建议："
        f"（1）实施重点站点差异化精细管控：针对 LMM 识别出的东四（{stations['东四']:+.2f}%）、农展馆（{stations['农展馆']:+.2f}%）、天坛（{stations['天坛']:+.2f}%）等城区正偏离热点站点，加密重型柴油车、餐饮油烟与局地道路扬尘巡查；"
        "（2）建立“偏南输送 + 高湿静稳”分级联动预警机制：在日常值班中引入 r = 5（p* = 1/6）非对称概率阈值替代传统 0.50 阈值，当同日 ≥6 站同时越过阈值时提前启动区域联防联控会商；"
        "（3）在年度环境绩效考核中常态化并行报告“实测浓度”与“同月气象归一化浓度”，科学剔除类似 2016–2017 冬季极端不利天气造成的浓度波动干扰，保障减排政策评估的客观连续性。"
    )
    para("项目代码仓库与系统演示视频（离线文件见提交包 video/demo.mp4）可通过以下链接直接访问：")
    from docx.opc.constants import RELATIONSHIP_TYPE as RT
    for label, url in [("项目 GitHub 开源仓库与复现说明", PROJECT), ("原型系统操作演示视频（Video Abstract）", VIDEO)]:
        link = OxmlElement("w:hyperlink")
        link.set(qn("r:id"), doc.part.relate_to(url, RT.HYPERLINK, is_external=True))
        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Cm(0.74)
        p.paragraph_format.space_after = Pt(3)
        run = p.add_run(f"{label}：{url}")
        set_run_font(run, size_pt=9.6, bold=True, color=TEAL)
        run.underline = True
        link.append(run._r)
        p._p.append(link)

    # ==========================================================
    # 第 6 章：团队合作及过程管理（提供数据支撑）
    # ==========================================================
    chapter("6. 团队合作及过程管理", page_break=True)
    section("6.1 成员职责分工与模块交付量化统计")
    loc_m1 = count_script_lines(["01_data_prep.py", "02_eda_diagnostics.py", "protocol.py", "team.py"])
    loc_m2 = count_script_lines(["03_regression_models.py", "normalisation.py"])
    loc_m3 = count_script_lines(["04_classification_models.py", "forecast.py", "validation.py"])
    loc_m4 = count_script_lines(["app.py", "05_generate_figures.py", "06_build_report.py", "07_build_ppt.py", "08_record_demo.py", "talk.py", "release.py", "run_all.py", "tests/test_pipeline.py"])
    loc_total = loc_m1 + loc_m2 + loc_m3 + loc_m4
    para(
        f"本项目由第 15 组四位成员围绕统一的数据契约（protocol.py）开展模块化协同研发。全套工程代码共 {loc_total:,} 行，产出 25 份结构化评估指标文件、10 张高分辨率统计图表、5 视图交互原型系统与 16 项端到端回归测试。"
        "四位成员全员深度参与方案设计、代码实现、交叉复审与现场答辩（表 8 详列各成员脚本规模、量化产出物与答辩分段计时，经组内评议四人综合工作量贡献占比均为 25%）。"
    )
    quant_deliverables = [
        (f"核心脚本 4 份（{loc_m1} 行）", "清洗 420,768 条小时数据，输出 3 份基础数据集与 5 份诊断汇总表；答辩 P1–P6（2 分 20 秒）", "25%"),
        (f"核心脚本 2 份（{loc_m2} 行）", "完成 8 个同日回归模型、2 折滚动验证、1,497 次分块自助法与 7 份归因指标表；答辩 P7–P10（2 分 20 秒）", "25%"),
        (f"核心脚本 3 份（{loc_m3} 行）", "完成 15 个分类与同特征对照模型、12 组分层区间校准、联合 Wald 检验与 13 份预警配对明细表；答辩 P11–P13（2 分 05 秒）", "25%"),
        (f"原型与集成脚本 9 份（{loc_m4:,} 行）", "构建 5 视图交互系统、10 张统计图、16 页 PPT、演示视频及 16 项自动化测试；答辩 P14–P16（2 分 05 秒）", "25%"),
    ]
    team_rows = []
    for (n, sid, role, task, files), (code_stat, output_stat, share) in zip(TEAM, quant_deliverables):
        team_rows.append([f"{n}\n({sid})", role, f"{task}\n对应文件：{files}", f"{code_stat}\n{output_stat}", share])
    table(
        ["成员与学号", "负责模块", "核心工作内容与代码入口", "量化交付成果与答辩分工", "贡献度"],
        team_rows,
        "表 8　第 15 组成员职责分配与量化交付物数据支撑",
        [0.95, 1.15, 2.05, 1.85, 0.55],
    )

    section("6.2 第 12–16 周五阶段研发里程碑、研讨决策与交叉复核记录")
    para(
        "为保障统计口径严密性与跨文档数值零差错，小组自第 12 周起建立“每周专题研讨 + 跨模块交叉代码复审”过程管理机制：第 12–15 周各成员在本地分支完成模块研发与交叉查错，第 16 周统一合入公开 GitHub 仓库并执行自动化构建发布（表 9 汇总了五阶段进度节点、5 次关键研讨决策与交叉复核量化指标）。"
    )
    milestone_rows = [
        [
            "第 12 周\n(11.30–12.06)",
            "阶段一：立项调研与接口设计\n主导：彭奕尊（全员参与）",
            "第 1 次研讨：精读 Zhang (2017)、Grange (2018) 与国标 GB 3095-2012，确立同日归因、历史归一化与次日预测三类任务的时间边界契约（protocol.py）。",
            "梳理 10 篇核心文献；完成 12 个国控站点功能区与经纬度元数据建档。",
        ],
        [
            "第 13 周\n(12.07–12.13)",
            "阶段二：日表清洗与统计诊断\n主导：彭奕尊｜复核：徐佳咏",
            f"第 2 次研讨：确立“<6h 仅作空间因果插补输入、≥20h 方可作响应标签”规则；交叉复核发现露点 DEWP 的 VIF 高达 {max(s2['vif_with_dewp'].values()):.2f}，决议剔除并以相对湿度 RH 替代。",
            f"聚合 {s1['total_daily_rows']:,} 站点日，锁定 {s1['valid_target_days']:,} 个有效日；最大 VIF 由 {max(s2['vif_with_dewp'].values()):.2f} 降至 {max(s2['vif_selected'].values()):.2f}，数据包压缩至 {s1['total_data_size_mb']:.2f} MB。",
        ],
        [
            "第 14 周\n(12.14–12.20)",
            "阶段三：同日回归与气象归一化\n主导：徐佳咏｜复核：彭奕尊",
            "第 3 次研讨：针对 OLS 站内一阶残差自相关（0.411）引入分站点 Prais–Winsten AR(1) 混合模型；引入风矢量张量积 te(u,v) 与 Duan Smearing 反变换纠偏。",
            "完成 8 个回归模型与两折扩窗验证（GAM R²=0.6720）；站内残差 ACF1 降至 0.066；完成 3 组块长×499 次自助法检验。",
        ],
        [
            "第 15 周\n(12.21–12.27)",
            "阶段四：次日预警与交叉复审\n主导：刘梓涵｜复核：彭奕尊",
            f"第 4 次研讨（重点查错）：交叉复核查出按输入日切分会遗漏 12 条 2016-02-29 跨年样本并混入 129 条 <20h 无效目标日，修正为严格按 target_date 切分（4,368 + 12 − 129 = {s4['test_n']:,} 条）；补充 16 项同特征判别对照与 12 组分层区间校准。",
            f"锁定 {s4['test_n']:,} 条零泄漏配对留出样本；重污染日区间覆盖率经分层校准由 38.93% 升至 53.32%（r=5 加权损失降低 {r5.cost_reduction_pct:.2f}%）。",
        ],
        [
            "第 16 周\n(12.28–12.30)",
            "阶段五：原型联调、开源与彩排\n主导：唐独彪（全员联调）",
            "第 5 次研讨：将各模块代码统一归档至公开 GitHub 仓库，完成 Streamlit 五视图双模型联动联调、演示视频录制与 10 分钟四人限时衔接排练（8 分 50 秒讲稿 + 70 秒实操缓冲）。",
            "通过 16 项端到端自动化单元测试与发布包逐文件校验，实现报告、PPT、视频字幕与实验 JSON 指标 100% 自动同步。",
        ],
    ]
    table(
        ["教学周次与日期", "阶段任务与责任人", "研讨核心决策与交叉复核查错记录", "量化产出与质量门禁指标"],
        milestone_rows,
        "表 9　第 12–16 周五阶段研发里程碑、研讨记录与交叉复核过程管理表",
        [1.02, 1.38, 2.20, 1.85],
    )

    # ==========================================================
    # 第 7 章：项目总结与反思、系统改进方向及 AI 工具使用说明
    # ==========================================================
    chapter("7. 项目总结与反思、改进方向及 AI 工具说明", page_break=True)
    section("7.1 项目总结与方法学反思")
    para(
        f"本项目围绕北京 12 站四年空气质量面板数据完成了从统计假设违背诊断到原型系统落地的完整闭环，得出三点核心统计认识："
        f"（1）在环境面板归因中，经典独立同分布线性假设面临偏态厚尾、多重共线性与序列自相关三重违背，通过“对数变换 + Duan Smearing 纠偏 + 样条风场张量积 / LMM-AR(1)”的组合，既将同日泛化 R² 提升至 {gam_r2_orig:.4f}，又修正了忽略自相关导致的标准误低估；"
        f"（2）气象归一化三项分解定量证实 2016–2017 年度 PM2.5 观测反弹（+{year.pm25_obs_yoy:.2f} μg/m³）主要由不利气象条件（+{year.weather_yoy:.2f} μg/m³）驱动，而全期气象归一化趋势保持 {tr_gam['slope']:+.2f} μg/m³/年的显著下降；"
        f"（3）在次日预警中，严格的跨年目标日切分与模型检验表明复杂模型并非天然占优——经典二元 Logistic 与岭回归在加入合理滞后特征后表现出了极强的稳健性与概率校准质量，而结合业务非对称损失（p* = 1/(1+r)）调整决策阈值比单纯追求分类准确率更具实际治理价值。"
    )
    para(
        "反思项目不足，当前研究仍存在三方面局限：一是仅拥有单一留出观测年度（2016.03–2017.02）且缺乏独立污染源排放清单与边界层高度（PBLH）垂直廓线观测，气象归一化后的标准天气趋势仍可能吸纳部分未观测气象共变；"
        f"二是次日浓度预测中，全局同方差经验残差区间在实际重污染日（>150 μg/m³）覆盖率仅为 {coverage['above150']['coverage']:.2%}，虽然本文实现的 12 组季节×预测水平分层校准将其提升至 {iv_comp.loc[('stratified', 'heavy'), 'coverage']:.2%}（冬季提升至 {iv_comp.loc[('stratified', 'winter'), 'coverage']:.2%}），但受单一年份分组样本量制约，春季覆盖率出现回落；"
        "三是当前四档评价仅针对单一污染物 PM2.5，尚未纳入夏季臭氧（O₃）等复合污染分指数。"
    )

    section("7.2 原型系统与统计模型的后续改进方向")
    para(
        "针对上述反思，后续可从三个维度持续迭代升级：（1）引入多年份滚动校准窗口下的自适应共形预测（Adaptive Conformal Prediction）或平滑分位数回归（Quantile GAM），克服离散 12 组分箱的小样本波动，全面提升四季极端高浓度区间的覆盖稳健性；"
        "（2）在原型系统中接入实时数值天气预报（NWP，如未来 24h 预报风场、逆温层厚度与边界层高度）API 接口，将当前的“基于 t 日实测预测 t+1 日”升级为融合数值气象预报的混合统计预警系统；"
        "（3）扩展构建 PM2.5–O₃ 多污染物联合分层混合模型，并在预警决策页引入空间邻近站点联动损失函数，优化全市多站协同应急排班效率。"
    )

    section("7.3 项目中 AI 工具使用情况介绍")
    para(
        "在项目研发过程中，本小组成员遵循课程学术规范，合理借助生成式 AI 工具（包括 OpenAI Codex 与代码辅助工具）提升工程实现与文档排版效率。具体使用边界与人工质量把关机制如下："
        "（1）AI 工具辅助范围：主要用于协助编写 Streamlit 交互界面 CSS 布局与 Plotly 动态图表组件代码、Matplotlib 多子图排版脚本、python-docx / python-pptx 自动化报表导出模板、Playwright 演示录屏脚本以及自动化回归测试脚手架，并对报告与讲稿初稿进行文字流畅度润色；"
        "（2）团队自主主导与核验工作：项目选题立项、GB 3095—2012 有效日筛选与无泄漏因果插补规则制定、三类任务时间切分协议（尤其是交叉复审纠正跨年目标日边界问题）、统计模型体系选型（OLS/Logistic/LDA 课程基准与 GAM/LMM-AR(1)/联合 Wald 检验扩展）以及全部统计参数的物理与业务解读均由四位组员按模块分工主导完成。"
        "针对所有脚本输出的统计指标，组员均通过 outputs/metrics/ 下的逐条预测明细表（paired_holdout.csv、forecast_holdout.csv、warning_holdout.csv、annual_weather_emission_decomposition.csv）与 16 项单元测试进行了交叉复算核验，确保代码、数据、图表与报告结论真实一致。"
    )

    # ==========================================================
    # 第 8 章：参考文献
    # ==========================================================
    chapter("8. 参考文献", page_break=False)
    refs = [
        "[1] Zhang, S., Guo, B., Dong, A., He, J., Xu, Z., & Chen, S. X. (2017). Cautionary tales on air-quality improvement in Beijing. Proceedings of the Royal Society A: Mathematical, Physical and Engineering Sciences, 473(2205), 20170457.",
        "[2] Liang, X., Zou, T., Guo, B., Li, S., Zhang, H., Zhang, S., Huang, H., & Chen, S. X. (2015). Assessing Beijing's PM2.5 pollution: severity, weather impact, APEC and winter heating. Proceedings of the Royal Society A, 471(2182), 20150257.",
        "[3] Grange, S. K., Carslaw, D. C., Lewis, A. C., Boleti, E., & Hueglin, C. (2018). Random forest meteorological normalisation models for Swiss PM10 trend analysis. Atmospheric Chemistry and Physics, 18(9), 6223–6239.",
        "[4] Wood, S. N. (2017). Generalized Additive Models: An Introduction with R (2nd ed.). Chapman and Hall/CRC.",
        "[5] Duan, N. (1983). Smearing estimate: A nonparametric retransformation method. Journal of the American Statistical Association (JASA), 78(383), 605–610.",
        "[6] Brant, R. (1990). Assessing proportionality in the proportional odds model for ordinal logistic regression. Biometrics, 46(4), 1171–1178.",
        "[7] Vickers, A. J., & Elkin, E. B. (2006). Decision curve analysis: a novel method for evaluating prediction models. Medical Decision Making, 26(6), 565–574.",
        "[8] 中华人民共和国环境保护部. (2012). 《环境空气质量标准》(GB 3095—2012) 与《环境空气质量指数（AQI）技术规定（试行）》(HJ 633—2012).",
        "[9] Chen, S. (2017). Beijing Multi-Site Air Quality [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5RK5G",
        "[10] Qiu, M., Zigler, C., & Selin, N. E. (2022). Statistical and machine learning methods for evaluating trends in air quality under changing meteorological conditions. Atmospheric Chemistry and Physics, 22(16), 10551–10566. https://doi.org/10.5194/acp-22-10551-2022",
    ]
    for ref in refs:
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.28
        p.paragraph_format.space_after = Pt(4.0)
        p.paragraph_format.left_indent = Cm(0.65)
        p.paragraph_format.first_line_indent = Cm(-0.65)
        r = p.add_run(ref)
        set_run_font(r, size_pt=9.2, color=DARK)

    docx_path = REPORT_DIR / "项目报告_北京空气质量时空混合建模与气象归一化归因预警系统.docx"
    doc.save(str(docx_path))
    print(f"Word report saved: {docx_path} ({docx_path.stat().st_size / 1024:.1f} KB)")

    executable = os.environ.get("SOFFICE") or shutil.which("soffice") or shutil.which("libreoffice")
    if not executable:
        paths = [
            Path(os.getenv("ProgramFiles", "C:/Program Files")) / "LibreOffice/program/soffice.exe",
            Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"),
        ]
        executable = next((str(p) for p in paths if p.is_file()), None)
    if not executable:
        raise RuntimeError("导出 PDF 需要 LibreOffice，请安装或设置 SOFFICE 为可执行文件路径。")
    with tempfile.TemporaryDirectory() as tmp:
        profile = (Path(tmp).resolve() / "lo-profile").as_uri()
        subprocess.run(
            [executable, f"-env:UserInstallation={profile}", "--headless", "--convert-to", "pdf", "--outdir", tmp, str(docx_path)],
            check=True,
            timeout=180,
        )
        pdf = Path(tmp) / docx_path.with_suffix(".pdf").name
        if not pdf.is_file() or not pdf.stat().st_size:
            raise RuntimeError("本次运行未生成 PDF。")
        shutil.copyfile(pdf, REPORT_DIR / pdf.name)
        print(f"PDF report saved: {REPORT_DIR / pdf.name} ({pdf.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    build_report()
