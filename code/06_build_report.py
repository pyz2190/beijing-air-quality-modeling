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
        f"<w:tblBorders {nsdecls('w')}>"
        f'<w:top w:val="single" w:sz="10" w:space="0" w:color="1E3A5F"/>'
        f'<w:bottom w:val="single" w:sz="10" w:space="0" w:color="1E3A5F"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'<w:insideV w:val="none"/>'
        f"</w:tblBorders>"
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


def set_run_font(
    run, font_name="Microsoft YaHei", size_pt=10.2, bold=False, italic=False, color=DARK
):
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
        pBdr = parse_xml(
            f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="3" w:color="1E3A5F"/></w:pBdr>'
        )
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
    trPr.append(parse_xml(f"<w:tblHeader {nsdecls('w')}/>"))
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
        is_hl = highlight_row_idx is not None and i == highlight_row_idx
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
    rh_hdr = hdr.add_run(
        "《统计分析与建模》2026 期末项目报告 ｜ 北京空气质量时空建模、气象归一化与次日预警"
    )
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
    rt2 = p_sub.add_run(
        "Spatio-Temporal Mixed Modeling, Meteorological Normalisation,\nand Next-Day Forecasts for Beijing PM2.5 (2013–2017)"
    )
    set_run_font(rt2, size_pt=10.5, italic=True, color=SLATE)

    cover_rows = [
        ["项目选题领域", "环境统计与城市空气质量分析"],
        ["项目开源地址", PROJECT],
        [
            "数据来源与协议",
            "UCI Beijing Multi-Site Air Quality 数据集（2013.03–2017.02，北京 12 国控站点，CC BY 4.0）",
        ],
        [
            "主要统计模型",
            "回归：普通最小二乘 / 岭回归 / LASSO 基准；广义加性模型（含二维风场平滑）；线性混合效应模型与一阶自回归校正；气象归一化\n分类：二元 Logistic / 线性与二次判别分析基准；有序与多项 Logistic 回归（含平行线联合检验）；广义加性逻辑回归；非对称代价阈值决策",
        ],
        [
            "交互原型系统",
            "《北京空气质量分析与次日预警》（基于 Streamlit 的五视图分析与历史回放系统）",
        ],
        [
            GROUP + "　成员与学号",
            "\n".join(f"{name}　{sid}　{role}" for name, sid, role, _, _ in TEAM),
        ],
        ["提交时间", "2026 年秋季学期"],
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
        (name,) = FIG_DIR.glob(f"fig{num:02d}_*.png")
        add_figure_block(doc, name.name, f"图 {num}　{caption}", width)

    def table(headers, rows, caption, widths=None, hi=None):
        return add_styled_table(doc, headers, rows, caption, widths, hi)

    # ==========================================================
    # 摘要与第 1 章：问题背景与研究目标
    # ==========================================================
    chapter("摘要", page_break=False)
    para(
        f"细颗粒物（PM2.5）浓度同时受人为排放变化与气象扩散条件影响。本项目针对城市大气分析中的两个实际问题展开：如何在年际天气波动下评估多年浓度趋势，以及如何在当天观测结束后提前一天对次日重污染（日均浓度高于 150 μg/m³）给出预警。"
        f"研究使用北京市 12 个国控监测站 2013 年 3 月至 2017 年 2 月连续四年的公开观测数据，将 {s1['total_hourly_rows']:,} 条小时记录聚合为日均面板，并按国标有效性要求筛选出 {s1['valid_target_days']:,} 个有效站点日。"
        f"按照各任务可用的信息时间边界，全部分析划分为同日条件归因、全期回顾性气象归一化与次日跨年预报预警三部分，并配套开发了基于 Streamlit 的五视图交互原型系统。"
    )
    para(
        f"在 2016 年 3 月至 2017 年 2 月的跨年独立留出集上，加入自然立方样条与二维风矢量平滑项的同日广义加性模型（GAM）在原浓度尺度上的判定系数 R² 为 {gam_r2_orig:.4f}，平均绝对误差（MAE）为 {gam_mae_orig:.2f} μg/m³，低于普通最小二乘基准（{ols_mae_orig:.2f} μg/m³）。"
        f"经过一阶自回归（AR(1)）误差校正的线性混合效应模型（LMM）显示，控制共性气象与季节项后，1+PM2.5 的条件几何均值每年下降 {-expm1(beta_time.beta_lmm_ar1):.2%}；城区东四站相对全网平均偏高 {stations['东四']:+.2f}%，北部定陵站偏低 {stations['定陵']:+.2f}%。"
        f"固定全年历史气象分布后，GAM 气象归一化月均序列的 Theil–Sen 年斜率为 {tr_gam['slope']:+.2f} μg/m³/年；对于 2016–2017 年度实测均值同比上升 {year.pm25_obs_yoy:+.2f} μg/m³ 的现象，同月气候基准分解表明不利气象项贡献 {year.weather_yoy:+.2f} μg/m³，占同比增量的 {year.weather_yoy / year.pm25_obs_yoy:.1%}。"
        f"在仅使用目标日前历史信息的次日预报中，选出的岭回归模型（{interval['model']}）留出年 MAE 为 {selected['MAE_orig']:.2f} μg/m³；其全局第 10–90 分位预测区间在全样本上的覆盖率为 {coverage['all']['coverage']:.2%}，在实际重污染日为 {coverage['above150']['coverage']:.2%}，改用季节与预测水平 12 组分层校准后重污染日覆盖率升至 {iv_comp.loc[('stratified', 'heavy'), 'coverage']:.2%}。"
        f"次日重污染二分类预警中，广义加性逻辑回归（GAM-Logit）的跨年受试者工作特征曲线下面积（ROC-AUC）为 {gam_auc:.4f}；当漏报代价设为误报的 5 倍（最优概率阈值 p* = 1/6）时，重污染召回率由默认 0.50 阈值下的 {r5.default_05_recall:.2%} 升至 {r5.opt_recall:.2%}，站点日加权期望损失相对默认阈值下降 {r5.cost_reduction_pct:.2f}%。"
    )

    chapter("1. 问题背景与研究目标", page_break=False)
    section("1.1 研究背景")
    para(
        "2013 年至 2017 年正值《大气污染防治行动计划》实施期间，北京在燃煤压减、机动车排放控制和工业治理等方面推进了多项措施。"
        "但直接用监测站原始年均浓度评价治理进展容易受到年际天气起伏干扰。例如华北平原秋冬季常见静稳逆温、高湿和偏南风输送，2016 年末至 2017 年初不利扩散天气偏多，导致该观测年度实测 PM2.5 均值较前一年回升，单看原始均值难以区分这是天气偏不利还是排放出现反弹。"
        "另一方面，在日常空气质量业务中，预报人员需要在当天观测结束后判断次日是否会超过重度污染线（150 μg/m³）。漏报重污染会延误健康防护与减排调度，而频繁误报则会增加多站点值班复核负担，因此预警阈值不能机械停留在 0.50，需要结合漏报与误报的代价比例来确定。"
    )
    section("1.2 三类建模任务")
    para(
        "如果在次日预报中混入目标日当天的实测气象要素，就会引入未来信息泄漏，虚高模型的业务表现。为此，本项目在同一套站点日面板数据上按可用信息的时间边界划分三项独立任务。"
        "第一项是同日条件归因，使用当日实测气象、日历周期项与站点信息，估计温湿风场对浓度的非线性影响以及 12 个站点的局地截距差异。"
        "第二项是全期回顾性气象归一化，在四年全部有效观测上拟合模型，并对历史经验气象分布求平均，以分离长期变化趋势和年际气象波动。"
        "第三项是次日浓度预报与重污染预警，严格限定只使用预报当天（t 日）及更早的历史污染和气象记录，按次日目标日期（t+1 日）切分出 2016 年 3 月 1 日至 2017 年 2 月 28 日作为跨年独立留出集，依次完成次日浓度区间校准、四档等级分类和非对称代价阈值评估，并在交互原型中提供历史回放与气象情景模拟。"
    )

    # ==========================================================
    # 第 2 章：数据收集、探索可视化与预处理
    # ==========================================================
    chapter("2. 数据收集与预处理", page_break=True)
    section("2.1 原始数据整理")
    miss = s1["daily_missing_before"]["PM25"]["count"]
    wd = [r["miss_pct_wd"] for r in s1["hourly_missing_by_station"]]
    para(
        f"数据来自 UCI 机器学习仓库公开的 Beijing Multi-Site Air Quality 数据集 [1,9]，覆盖北京市 12 个国控监测站 2013 年 3 月 1 日至 2017 年 2 月 28 日的逐小时污染物与气象观测。"
        f"按站点功能区划分，包括 7 个城区站（东四、天坛、官园、万寿西宫、农展馆、奥体中心、万柳）、1 个城郊过渡站（古城）、3 个远郊城镇站（顺义、昌平、怀柔）以及 1 个北部清洁对照站（定陵）。"
        f"原始数据共 {s1['total_hourly_rows']:,} 条小时记录，按站点与日历日聚合后得到 {s1['total_daily_rows']:,} 个站点日；随附数据文件经 XZ 无损压缩后总计 {s1['total_data_size_mb']:.2f} MB。"
    )
    para(
        f"参照研究期执行的《环境空气质量标准》（GB 3095—2012）表 4 日均值数据有效性规定 [8]，某站某日至少具备 20 个有效小时实测值，其日均浓度才作为有效因变量标签。"
        f"全期共有 {s1['invalid_target_days']} 个站点日不足 20 小时，其中不足 6 小时的有 {s1['low_valid_hours_replaced']} 个、全天缺测 {miss} 个，各站小时风向缺失率介于 {min(wd):.3f}% 至 {max(wd):.3f}%。"
        f"这些不足 20 小时的记录全部移出因变量拟合与留出评分，最终保留 {s1['valid_target_days']:,} 个有效站点日。参照单一污染物 PM2.5 浓度分档标准，按 35、75、150 μg/m³ 右闭断点将日均浓度划分为优、良、轻中度和重度及以上四档。"
    )
    table(
        ["站点", "功能分区", "均值", "标准差", "中位数", "P90", "重污染占比"],
        [
            [
                r.station_cn,
                r.zone_cn,
                f"{r.pm25_mean:.2f}",
                f"{r.pm25_sd:.2f}",
                f"{r.pm25_median:.2f}",
                f"{r.pm25_p90:.2f}",
                f"{r.heavy_pct:.2f}%",
            ]
            for r in st_stats.itertuples()
        ],
        "表 1　北京 12 国控监测站有效站点日 PM2.5 描述统计（单位：μg/m³，重污染指 >150）",
        [1.02, 1.06, 0.86, 0.86, 0.86, 0.78, 0.93],
    )
    figure(
        1,
        "12 监测站空间分布箱线图与月度采暖季污染周期演变（箱线图省略极端离群点标记，861 个高浓度样本完整保留于建模分析）",
        5.95,
    )

    section("2.2 探索分析及假设诊断")
    sp_het = s2["spatial_heterogeneity"]
    reg_test = s2["regime_tests"]
    outliers = s1["outlier_summary"]
    para(
        f"从表 1 和图 1 可以看到北京 PM2.5 的空间与季节分布特征。空间上总体呈南高北低、城区高于北部生态涵养区的梯度：城区东四站均值最高，为 {st_stats.iloc[0].pm25_mean:.2f} μg/m³（重污染占比 {st_stats.iloc[0].heavy_pct:.2f}%），"
        f"北部定陵对照站均值最低，为 {st_stats.iloc[-1].pm25_mean:.2f} μg/m³（重污染占比 {st_stats.iloc[-1].heavy_pct:.2f}%）；对数浓度单因素方差分析（F = {sp_het['anova_log_pm25_F']:.2f}，p < 10⁻⁴⁰）和原始浓度 Kruskal–Wallis 检验（H = {sp_het['kruskal_pm25_H']:.2f}）均拒绝各站均值相同的原假设。"
        f"时间与风向上，法定集中供暖季（11 月 15 日至次年 3 月 15 日）日均浓度为 {reg_test['heating_mean']:.2f} μg/m³，比非供暖季的 {reg_test['non_heating_mean']:.2f} μg/m³ 高 {reg_test['heating_diff_pct']:.2f}%；"
        f"偏南风时段（南北风分量大于 0.3 m/s）的平均浓度为 {reg_test['south_wind_mean']:.2f} μg/m³，是偏北风时段（{reg_test['north_wind_mean']:.2f} μg/m³）的 {reg_test['south_vs_north_ratio']:.2f} 倍。"
    )
    figure(2, "训练集设计矩阵 VIF 多重共线性消减对比与全期变量 Spearman 秩相关矩阵")
    para(
        f"在预处理阶段，团队按无未来信息泄漏原则处理缺失值与极端高值。对于有效观测少于 6 小时的站点日，只对其用作历史输入的特征做分层因果插补：先取同日同功能区中位数，若仍缺失则取同日全市中位数，最后用站内历史值向前填充（上限 5 日），使次日预报所需的前 3 日和前 7 日滑动均值保持连续，同时绝不回填任何目标标签。"
        f"按四分位距规则（上四分位数加 1.5 倍四分位距，上界 {outliers['IQR_upper_fence']:.2f} μg/m³）共识别出 {outliers['count_above_IQR_fence']} 个高浓度站点日（占 {outliers['pct_above_IQR_fence']:.2f}%），核查均对应秋冬季真实重霾过程，因此全部保留。"
        f"考虑到原始浓度分布明显右偏，对因变量做 ln(1+PM2.5) 对数变换后，偏度由 {outliers['skewness_raw_PM25']:.2f} 降至 {outliers['skewness_log1p_PM25']:.2f}。"
    )
    para(
        f"特征构造方面，依据气温与露点温度按 Magnus–Tetens 公式计算相对湿度，并将 16 方位离散风向结合小时风速分解为东西风分量、南北风分量以及静风小时占比（风速不超过 1 m/s 的小时比例）。"
        f"用方差膨胀因子（VIF，用于衡量某自变量被其余自变量线性解释的程度，值越大说明共线性越强）检查训练集设计矩阵时发现（图 2a），同时保留露点温度、气温与相对湿度会使最大 VIF 达到 {max(s2['vif_with_dewp'].values()):.2f}。"
        f"剔除与气温和湿度高度冗余的露点温度后，气象变量共线性明显下降，剩余较高的 VIF 仅出现在气温（{s2['vif_selected']['TEMP']:.2f}）与年周期余弦项（{s2['vif_selected']['cos_doy']:.2f}），这是因为北京气温与公历季节本身存在同步周期。"
    )
    figure(3, "有效日浓度对数变换偏度校正、站内残差自相关函数（ACF）及标准误膨胀对比")
    para(
        f"对普通最小二乘（OLS）回归残差按真实日历间隔做诊断发现（图 3b），站内一阶残差自相关系数均值达到 {ols['Residual_ACF1_mean_station']:.3f}，杜宾–沃森统计量（DW，独立误差下接近 2，越小于 2 表示正自相关越强）均值为 {ols['Durbin_Watson_mean_station']:.3f}，同时 Breusch–Pagan 检验提示存在异方差（LM = {ols['Breusch_Pagan_LM']:.1f}）。"
        f"若忽略站点内相邻日期的残差相关而直接使用经典 OLS 标准误，会低估长期趋势和供暖季系数的抽样误差（图 3c 中校正后的标准误平均放大 {diag['mean_SE_inflation_ratio']:.2f} 倍），因此后文在同日推断中引入带一阶自回归误差结构的混合效应模型。"
    )

    # ==========================================================
    # 第 3 章：同日回归建模与气象归一化
    # ==========================================================
    chapter("3. 同日 PM2.5 回归建模", page_break=True)
    section("3.1 回归模型对比")
    para(
        f"同日归因任务以每年 3 月为观测年度起点，将前三年（{s3['sample_sizes']['train']:,} 个有效站点日）作为训练集，第四年（2016 年 3 月至 2017 年 2 月，{s3['sample_sizes']['test']:,} 个有效站点日）作为跨年独立测试集。"
        "模型分三组对照：第一组是课程基础线性模型，包括含站点固定效应的普通最小二乘（OLS）、L2 正则化的岭回归（Ridge）和 L1 正则化的套索回归（LASSO），正则化参数在前三年两折逐年扩窗验证中选取；"
        "第二组是结构化统计扩展模型，包括广义加性模型（GAM，对温湿压风拟合中心化自然立方样条、年内周期样条以及二维风矢量张量积平滑项 [4]）和 12 站点线性混合效应模型（LMM，并进一步做分站点 Prais–Winsten 一阶自回归校正）；"
        "第三组引入随机森林（RF）与直方图梯度提升树（HistGB）作为非参数树模型对照。"
        "由于模型在对数尺度拟合，直接取指数还原会系统性低估原尺度均值，因此所有对数预测统一乘以 Duan (1983) 提出的非参数涂抹因子（Smearing 因子，由训练集残差的指数均值计算）还原到 μg/m³ 后评估 [5]。"
    )
    table(
        ["回归模型", "模型层级", "对数 R²", "原尺度 R²", "RMSE", "MAE", "训练 AIC"],
        [
            [
                r.model.split(" (")[0],
                r.tier,
                f"{r.R2_log:.4f}",
                f"{r.R2_orig:.4f}",
                f"{r.RMSE_orig:.2f}",
                f"{r.MAE_orig:.2f}",
                f"{r.AIC:.1f}" if pd.notna(r.AIC) else "—",
            ]
            for r in reg_comp.itertuples()
        ],
        "表 2　跨年独立留出集（2016.03–2017.02）同日回归模型性能对比（RMSE、MAE 单位：μg/m³）",
        [1.75, 1.05, 0.78, 0.85, 0.72, 0.70, 0.82],
        3,
    )
    figure(4, "同日回归模型跨年测试集表现与训练期两折滚动扩窗验证稳定性")
    para(
        f"表 2 和图 4 显示，广义加性模型在跨年测试集上的误差最小，对数空间 R² 为 0.6777，原尺度 R² 为 {gam_r2_orig:.4f}，MAE 为 {gam_mae_orig:.2f} μg/m³，训练集赤池信息准则（AIC）比普通最小二乘低 {s3['gam_aic_improvement_over_ols']:.1f}，且在训练期两折滚动扩窗验证中同样排名第一。"
        f"两类树模型在跨年外推时误差大于广义加性模型，其中随机森林原尺度 R² 降至 0.5552，说明在存在跨年时间外推与季节结构的数据上，带平滑约束的加性模型比无参数约束的树模型更稳定。"
        f"为检验极端重霾日对长期趋势估计的影响，我们将训练集中高于 99.5% 分位数（{s3['winsor995_sensitivity']['training_cutoff']:.2f} μg/m³）的观测做缩尾重估，结果广义加性模型的长期时间系数仅变化 {s3['winsor995_sensitivity']['diff_pct']:.2f}%，说明趋势估计不依赖个别极值点。"
    )

    section("3.2 广义加性模型气象响应")
    figure(5, "GAM 关键气象因子中心化对数响应剖面与二维风矢量预测曲面")
    north, south = wind_examples(s3)
    para(
        "图 5(a) 和 (c) 以东四站为参照。固定其他条件时，相对湿度和气温升高均与预测浓度上升相关。湿度曲线整体平滑，单凭该图无法确定 60% 是变化阈值，也无法区分吸湿增长和其他气象过程。"
        "图 5(b) 中，预测浓度随风速增加先下降，超过约 3.5 m/s 后回升。标量风速不包含风向信息，高风速段的估计不确定性也更大，因此还需结合风场曲面解读。"
        f"图 5(d) 对训练记录中的其他条件取平均。当东西风分量约为 {north[0]:.2f} m/s 时，南北分量取 {north[1]:+.2f} 和 {south[1]:+.2f} m/s 时的预测浓度分别为 {north[2]:.2f} 和 {south[2]:.2f} μg/m³。该组条件下，偏南风对应的预测浓度比偏北风高 {south[2] - north[2]:.2f} μg/m³。"
    )

    section("3.3 线性混合效应模型解读")
    figure(6, "12 站点 LMM 随机截距森林图与空间偏离地理分布（按 exp(u₀)−1 换算百分比）")
    focus = lmm_ar1[
        lmm_ar1.feature.isin(
            ["time_year", "heating_season", "RH", "WSPM", "wind_v", "PRES", "TEMP", "log_rain"]
        )
    ]
    table(
        ["核心协变量", "LMM β", "LMM SE", "AR(1) β", "AR(1) SE", "SE 放大比"],
        [
            [
                FEAT_CN.get(r.feature, r.feature),
                f"{r.beta_lmm:+.4f}",
                f"{r.se_lmm:.4f}",
                f"{r.beta_lmm_ar1:+.4f}",
                f"{r.se_lmm_ar1:.4f}",
                f"{r.se_inflation_ratio:.2f}×",
            ]
            for r in focus.itertuples()
        ],
        "表 3　随机截距混合模型（LMM）与 Prais–Winsten AR(1) 校正后的固定效应参数估计",
        [1.84, 0.94, 0.87, 0.94, 0.87, 0.90],
    )
    para(
        f"在线性混合效应模型中引入站点随机截距后，组内相关系数（ICC，表示方差中由站点间基线差异解释的比例）在控制气象与时间项后为 {diag['conditional_ICC']:.2%}（未控制协变量时为 {diag['unconditional_ICC']:.2%}）。"
        f"图 6 按百分比换算展示了各站剥离全市共性气象后的局地偏离：城区东四（{stations['东四']:+.2f}%）、农展馆（{stations['农展馆']:+.2f}%）和万寿西宫（{stations['万寿西宫']:+.2f}%）高于全网均值，而东北部怀柔（{stations['怀柔']:+.2f}%）和北部定陵（{stations['定陵']:+.2f}%）明显偏低。"
        f"进一步按估计的一阶自相关系数 ρ̂ = {diag['AR1_rho_hat']:.3f} 做分站点 Prais–Winsten 变换后，站内残差一阶自相关由 0.411 降至 {diag['AR1_post_ACF1']:.3f}（DW 升至 {diag['AR1_post_DW']:.3f}），序列相关基本消除。"
    )
    para(
        f"表 3 汇总了自相关校正前后的固定效应参数（连续气象变量均按训练集标准化）。长期时间趋势系数为 {beta_time.beta_lmm_ar1:+.4f}/年，在标准误放大 {beta_time.se_inflation_ratio:.2f} 倍后依然显著（p < 10⁻²⁰），说明控制气象和季节项后，1+PM2.5 的条件几何均值每年下降 {-expm1(beta_time.beta_lmm_ar1):.2%}。"
        f"集中供暖季虚拟变量系数为 {beta_heat.beta_lmm_ar1:+.4f}（p = 1.54×10⁻⁴），对应供暖期条件浓度比非供暖期高 {expm1(beta_heat.beta_lmm_ar1):.2%}。"
        f"在主要气象因子中，相对湿度每升高 1 个标准差，对数响应增加 {beta_rh.beta_lmm_ar1:+.4f}；南北风分量每增加 1 个标准差（偏南风增强），条件浓度上升 {expm1(beta_wv.beta_lmm_ar1):.2%}；对数降水量每增加 1 个标准差，条件浓度下降 {-expm1(beta_rain.beta_lmm_ar1):.2%}。"
    )

    section("3.4 历史气象归一化分解")
    para(
        "为了区分 2016–2017 年度浓度回升中天气因素与非天气因素各自的比重，回顾性归因使用四年全部有效记录拟合全期广义加性模型，再在原浓度尺度上对历史经验气象分布求平均，同时参照 Grange 等人 [3] 的做法，用随机森林对每条观测随机抽取 200 组历史气象条件取均值作为对照。"
        "计算时采用两套气候基准：全年气候基准同时对气象项和季节项在四年全部日期上取平均，用来估计剔除季节和天气起伏后的月度长期斜率；"
        "同月气候基准则只把每个观测日的气象条件替换为四年同历月的经验天气分布，由此将每年的实测均值 O 拆分为同月标准天气预测值 N、气象条件贡献项（实际天气拟合均值 F 减去 N）以及模型未解释残差（O 减去 F）三部分。"
    )
    figure(7, "全年气候基准下的月度气象归一化趋势（左）与同月气候基准下的年度同比三项分解（右）")
    table(
        [
            "观测年度",
            "实测均值 O",
            "实际天气拟合 F",
            "同月标准天气 N",
            "气象贡献 F−N",
            "未解释残差 O−F",
        ],
        [
            [
                r.obs_year,
                *[
                    f"{v:.2f}"
                    for v in (
                        r.pm25_obs,
                        r.fitted,
                        r.pm25_gam_seasonal_norm,
                        r.weather,
                        r.unexplained,
                    )
                ],
            ]
            for r in ann_df.itertuples()
        ],
        "表 4　同月气候基准下的年度 PM2.5 均值与三项归因分解（单位：μg/m³）",
        [1.10, 0.92, 1.12, 1.15, 1.05, 1.05],
        3,
    )
    para(
        f"图 7(a) 显示，原始月均浓度的 Theil–Sen 年斜率为 {tr_obs['theil_sen_slope_ug_per_yr']:+.2f} μg/m³/年，经过广义加性模型全年气象归一化后的年斜率为 {tr_gam['slope']:+.2f} μg/m³/年（随机森林对照为 {tr_rf['theil_sen_slope_ug_per_yr']:+.2f} μg/m³/年）。"
        f"表 4 与图 7(b) 给出了同月气候基准下的年度分解：2016–2017 年度实测均值较上一年上升 {year.pm25_obs_yoy:+.3f} μg/m³，其中气象条件贡献项同比增加 {year.weather_yoy:+.3f} μg/m³（占同比增量的 {year.weather_yoy / year.pm25_obs_yoy:.1%}），同月标准天气下的预测变化为 {year.pm25_gam_seasonal_norm_yoy:+.3f} μg/m³，未解释残差变化为 {year.unexplained_yoy:+.3f} μg/m³；若与首年（2013–2014）相比，第四年实测均值累计下降 {-year.pm25_obs_vs_Y1:.2f} μg/m³。"
        "需要说明的是，表 4 中四年的气象贡献项水平值均为负，这是因为对数加性模型取指数还原为乘积形式后，同历月非气象基线项与气象乘子之间存在负经验协方差（逐月样本加权协方差为 -4.954 μg/m³，与全期平均气象项相等），因此跨年对比应看相邻年度的差值 Δ(F−N) 而非单年符号。"
    )

    section("3.5 敏感性检验")
    checks = pd.read_csv(METRICS_DIR / "gam_basis_sensitivity.csv")
    sens_rows = []
    for k, g in checks.groupby("basis"):
        y = g.iloc[-1]
        changes = g[["standard", "weather", "unexplained"]].diff().iloc[-1]
        sens_rows.append(
            [
                f"df = {k}",
                f"{y.annual_slope:+.2f}",
                f"{y.month_range_detrended:.2f}",
                *[f"{z:+.2f}" for z in changes],
            ]
        )
    table(
        ["时间分块长度", "自助重抽次数", "斜率 2.5% 分位", "斜率 97.5% 分位"],
        [
            [
                f"{r['block_days']} 日连续块",
                str(r["replicates"]),
                *[f"{v:+.3f}" for v in r["percentile_95"]],
            ]
            for r in tr_gam["sensitivity"]
        ],
        "表 4a　保留同日跨站与时间依赖结构的分块野生自助法（Block Wild Bootstrap）年斜率区间（μg/m³/年）",
        [1.3, 1.1, 1.3, 1.3],
        1,
    )
    table(
        [
            "时间样条自由度",
            "Theil–Sen 年斜率",
            "去趋势历月极差",
            "末年 Δ标准天气",
            "末年 Δ气象项",
            "末年 Δ残差",
        ],
        sens_rows,
        "表 4b　GAM 时间样条基函数个数敏感性对比（后四列单位：μg/m³）",
        [1.10, 1.05, 1.08, 1.05, 0.95, 0.92],
        1,
    )
    rf_check = pd.read_csv(METRICS_DIR / "rf_retransform_holdout.csv")
    table(
        ["RF 反变换方式", "Smearing 因子", "留出年预测均值", "平均偏差 (预测−实测)", "留出年 MAE"],
        [
            [n, f"{r.factor:.4f}", f"{r.predicted_mean:.2f}", f"{r.bias:+.2f}", f"{r.mae:.2f}"]
            for n, r in zip(
                ["直接指数还原 (Naive)", "训练集残差校正", "独立校准年残差校正"],
                rf_check.itertuples(),
            )
        ],
        "表 4c　随机森林对数反变换偏差独立样本外诊断（单位：μg/m³）",
        [1.55, 0.95, 1.15, 1.25, 0.95],
    )
    rf_train = rf_check.set_index("method").loc["training"]
    rf_cal = rf_check.set_index("method").loc["calibration"]
    para(
        f"表 4a 至表 4c 从抽样不确定性、基函数设定和反变换偏差三个方面核查了上述结论。按 14 日、30 日和 60 日连续时间块执行分块野生自助法重估系数与涂抹因子时（保留同日跨站相关和时间序列相关），归一化年斜率的 95% 经验置信区间上限均低于 -2.60 μg/m³/年，整体处于负区间。"
        f"将广义加性模型的时间样条自由度在 8、10、12 之间调整时，年斜率介于 -5.40 至 -4.38 μg/m³/年，第四年气象项同比增量介于 +2.99 至 +3.31 μg/m³，不同平滑设定下的残差分配有所变动，但气象项为末年回升主要分量的方向一致 [10]。"
        f"表 4c 的样本外检查还表明，随机森林在训练集上的残差偏小，按训练集残差计算的涂抹因子为 {rf_train.factor:.4f}（留出年平均偏差 {rf_train.bias:+.2f} μg/m³，MAE 为 {rf_train.mae:.2f} μg/m³），改用独立校准年残差校正后因子为 {rf_cal.factor:.4f}（MAE 为 {rf_cal.mae:.2f} μg/m³），这也说明主归因分析采用参数结构更透明的广义加性模型更为稳妥。"
    )

    # ==========================================================
    # 第 4 章：次日分类预警与非对称代价优化
    # ==========================================================
    chapter("4. 次日空气质量分类预警", page_break=True)
    section("4.1 次日重污染二分类预警")
    auc = s4["auc_comparison"]
    para(
        f"次日重污染预警在 t 日观测结束后预测同一站点 t+1 日 PM2.5 是否高于 150 μg/m³。样本严格按目标日期以 2016 年 3 月 1 日为界切分，"
        f"训练集共 {s4['train_n']:,} 条有效记录（最晚目标日期为 {s4['train_last_target']}），跨年独立测试集共 {s4['test_n']:,} 条（重污染占比 {s4['test_heavy_rate_pct']:.2f}%）。"
        "模型对比覆盖课程基础分类器（二元 Logistic 回归、线性判别分析 LDA、二次判别分析 QDA）、L1 正则化逻辑回归（LASSO-Logistic）、广义加性逻辑回归（GAM-Logit）以及随机森林和直方图梯度提升树。"
    )
    table(
        ["分类模型", "准确率", "精确率", "召回率", "ROC-AUC", "AP", "Brier", "校准斜率"],
        [
            [
                r.model.split(" (")[0],
                f"{r.Accuracy_05:.2%}",
                f"{r.Precision_05:.2%}",
                f"{r.Recall_05:.2%}",
                f"{r.ROC_AUC:.4f}",
                f"{r.PR_AUC:.4f}",
                f"{r.Brier:.4f}",
                f"{r.Cal_Slope:.3f}",
            ]
            for r in bin_comp.itertuples()
        ],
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
        f"表 5 与图 8 汇总了各模型在跨年留出集上的区分度与概率校准指标，其中平均精确率（AP）反映高概率预警的命中纯度，布莱尔分数（Brier）衡量预测概率与真实 0–1 标签的均方误差（越小越好）。"
        f"结果显示，两类逻辑回归的 ROC-AUC 均高于两类树模型：广义加性逻辑回归的 ROC-AUC 为 {gam_auc:.4f}、校准斜率为 {gam_cal:.3f}（越接近 1 表示概率校准越准），"
        f"普通二元 Logistic 回归的 ROC-AUC 为 0.9207，且平均精确率（0.6305）略高、布莱尔分数（0.0675）略低。"
        f"按 7 日日历块配对自助重抽 {auc['replicates']:,} 次后，两者 ROC-AUC 之差为 {auc['difference']:+.5f}，95% 区间为 [{auc['interval'][0]:+.4f}, {auc['interval'][1]:+.4f}]（跨越零点），说明经过对数浓度与风矢量变换后，普通二元 Logistic 回归与加入样条的扩展版本排序能力接近。"
    )
    para(
        f"在 16 项标准化输入上采用 7 日异方差与自相关稳健标准误（HAC）估计的二元 Logistic 回归，可以通过优势比（OR，即某变量每增加 1 个标准差时次日重污染几率的变化倍数）说明主要影响因子。"
        f"其余条件固定时，当日对数 PM2.5 每升高 1 个标准差，次日重污染的优势比为 {or_pm.OR_per_SD:.2f}（95% 区间 [{or_pm.OR_ci_low:.2f}, {or_pm.OR_ci_high:.2f}]，p < 10⁻²⁰），污染持续性是最强的预测信号。"
        f"气象条件中，当日平均风速每增加 1 个标准差，次日重污染优势比降至 {or_ws.OR_per_SD:.2f}（[{or_ws.OR_ci_low:.2f}, {or_ws.OR_ci_high:.2f}]，对应超标几率下降 {(1 - or_ws.OR_per_SD) * 100:.1f}%），对数降水量的优势比为 {or_rn.OR_per_SD:.2f}（[{or_rn.OR_ci_low:.2f}, {or_rn.OR_ci_high:.2f}]）；"
        f"相反，偏南风分量（OR = {or_wv.OR_per_SD:.2f}，[{or_wv.OR_ci_low:.2f}, {or_wv.OR_ci_high:.2f}]）与海平面气压（OR = {or_pr.OR_per_SD:.2f}，[{or_pr.OR_ci_low:.2f}, {or_pr.OR_ci_high:.2f}]）升高均对应更高的次日重污染几率。"
    )

    section("4.2 四档序次等级预测")
    para(
        "对于优（≤35）、良（35–75]、轻中度（75–150] 和重度及以上（>150 μg/m³）四档等级预报，有序逻辑回归（Ordinal Logit）默认协变量在跨越三个累积门槛时斜率相同，即平行线假设。"
        "参照 Brant (1990) 的检验思路 [6]，我们分别拟合三个累积二元逻辑回归，将各模型的观测得分影响函数按日期聚合，构造保留跨门槛协方差并经 7 日 Bartlett 核自相关修正的联合 Wald 检验。"
    )
    table(
        ["四档分类模型", "模型层级", "准确率", "宏 F1", "宏 AUC", "等级 MAE", "RPS"],
        [
            [
                r.model.split(" (")[0],
                r.tier,
                f"{r.Accuracy:.3f}",
                f"{r.Macro_F1:.3f}",
                f"{r.Macro_AUC:.3f}",
                f"{r.Ordinal_MAE:.3f}",
                f"{r.RPS:.3f}",
            ]
            for r in ord_comp.itertuples()
        ],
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
        f"联合 Wald 检验统计量为 W = {wald['wald']:.2f}（自由度 {wald['df']}，p = {wald['p_value']:.2e}），经过 Bonferroni 多重校正后仍有 {wald['n_adjusted']}/{wald['features']} 项输入特征拒绝平行线假设。"
        f"以当日对数浓度为例，其在有序回归中的共同优势比为 {term.OR_per_SD:.3f}，但分门槛拟合显示斜率随门槛提高由 {b['beta_ge1']:.3f} 增至 {b['beta_ge2']:.3f} 和 {b['beta_ge3']:.3f}（图 9b），表明高浓度滞后对重污染门槛的影响强于优良边界。"
        f"这也与表 6 的四档分类结果一致：表 6 同时列出等级概率评分（RPS，衡量预测累积分布与实际档位的平方差，越小越好）。在完全相同的 16 项无惩罚输入下，放宽平行斜率限制使多项 Logistic 回归的宏 F1 从有序模型的 0.416 提高到 {mn.Macro_F1:.3f}，并取得全表最高的宏 AUC（{mn.Macro_AUC:.3f}），RPS 降至 {mn.RPS:.3f}。"
        f"为排除特征数量不同的干扰，表 6 末两行将判别分析同样限制在该 16 项输入上，此时同特征线性判别分析取得最高的准确率（{lda16.Accuracy:.1%}）、宏 F1（{lda16.Macro_F1:.3f}）和最低的 RPS（{lda16.RPS:.3f}），与全特征线性判别分析基准（准确率 {lda.Accuracy:.2%}）表现接近。"
    )

    subsection("共线性下的有序回归系数稳定性检验")
    effects = pd.read_csv(METRICS_DIR / "ordinal_sensitivity.csv").pivot(
        index="specification", columns="feature", values="beta"
    )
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
        [
            [
                label,
                *[
                    f"{v:+.3f}" if pd.notna(v) else "—"
                    for v in effects.loc[key, ["WSPM", "calm_ratio", "CO"]]
                ],
            ]
            for key, label in names.items()
        ],
        "表 6a　逐步删减共线输入变量时的有序 Logit 标准化斜率漂移诊断",
        [2.55, 1.15, 1.15, 1.25],
        0,
    )
    para(
        f"表 6a 检查了相关输入并存时的条件系数符号变化。在完整 16 项模型中，平均风速与静风小时占比的系数均为负；剔除平均风速后，静风占比的斜率转为正值（{effects.loc['no_speed', 'calm_ratio']:+.3f}），与静风不利扩散的物理规律相符。"
        f"类似地，一氧化碳在控制当日 PM2.5 浓度时系数为负（{effects.loc['full', 'CO']:+.3f}），剔除当日 PM2.5 后则转为正值（{effects.loc['no_current_PM', 'CO']:+.3f}）。这说明多元回归中的条件系数反映的是固定其他污染物后的偏效应，不能脱离变量组合单独按符号做因果外推。"
    )

    section("4.3 非对称代价阈值优化")
    para(
        "在重污染预警中，漏报一次重污染事件的代价通常高于一次误报后的复核代价。设漏报与误报的代价比为 r（误报代价记为 1），按贝叶斯最小期望风险准则，当预测重污染概率 p 满足 rp ≥ 1 − p 时应触发预警，对应的最优概率阈值为 p* = 1 / (1 + r) [7]。表 7 与图 10 给出了广义加性逻辑回归在 r 取 1 至 10 时的留出年评估结果。"
    )
    table(
        ["代价比 r", "最优阈值 p*", "漏报数", "误报数", "召回率", "精确率", "报警天数", "代价降幅"],
        [
            [
                str(r.cost_ratio_FN_to_FP),
                f"{r.bayes_optimal_threshold:.4f}",
                str(int(r.FN)),
                str(int(r.FP)),
                f"{r.opt_recall:.2%}",
                f"{r.opt_precision:.2%}",
                f"{int(r.alert_days)} 天",
                f"{r.cost_reduction_pct:.2f}%",
            ]
            for r in cost_df.itertuples()
        ],
        "表 7　基于 GAM-Logit 概率的非对称代价敏感阈值优化与值班报警天数（基准阈值 0.50，留出年共 363 个有效日）",
        [0.62, 0.82, 0.65, 0.65, 0.82, 0.82, 0.78, 0.88],
        4,
    )
    figure(10, "次日重污染预警决策曲线分析（DCA，左）与非对称代价阈值优化效果（右）")
    default = cost_df.iloc[0]
    para(
        f"采用默认阈值 0.50（对应 r = 1）时，留出年全部 542 个实际重污染站点日中有 {int(default.FN)} 次漏报，召回率为 {r5.default_05_recall:.2%}。"
        f"将代价比设为 r = 5（最优阈值 p* = 1/6 ≈ 0.1667）后，漏报降至 {int(r5.FN)} 次，召回率升至 {r5.opt_recall:.2%}（精确率 {r5.opt_precision:.2%}），总加权期望损失（5×漏报数 + 误报数）从 {int(5 * default.FN + default.FP)} 降至 {int(5 * r5.FN + r5.FP)}，降幅为 {r5.cost_reduction_pct:.2f}%。"
        f"图 10(a) 的决策曲线分析（DCA，用于比较不同阈值下使用模型预警相对于“全部预警”和“均不预警”的净获益）显示，在阈值位于 0.05 至 0.55 区间内，广义加性逻辑回归与普通二元 Logistic 回归的净获益均高于两条基线。"
        f"按实际值班量折算，阈值下调至 1/6 后，留出年至少有 1 个站点触发预警的日期由 {int(default.alert_days)} 天增至 {int(r5.alert_days)} 天，其中 {int(r5.six_station_days)} 天有至少 6 个站点同时报警。"
    )
    dec_r5 = dec_comp[dec_comp.ratio == 5].set_index("model")
    para(
        f"在覆盖 {int(r5.target_days)} 个有效目标日期的 {s4['test_n']:,} 条站点日样本上对三类模型做配对比较：r = 5 时，二元 Logistic 回归（漏报 {int(dec_r5.loc['Logistic', 'FN'])} 次、加权损失 {int(dec_r5.loc['Logistic', 'loss'])}）与广义加性逻辑回归（漏报 {int(dec_r5.loc['GAM-Logit', 'FN'])} 次、加权损失 {int(dec_r5.loc['GAM-Logit', 'loss'])}）损失接近，"
        f"两者加权损失均低于岭回归经验分布预警（漏报 {int(dec_r5.loc['Ridge', 'FN'])} 次、加权损失 {int(dec_r5.loc['Ridge', 'loss'])}，与广义加性逻辑回归存在 {int(dec_r5.loc['Ridge', 'disagree_gam'])} 个站点日判定不一致）。上述数字描述留出样本上的损失差异，未做统计显著性检验。"
    )

    # ==========================================================
    # 第 5 章：次日浓度预报与原型系统应用
    # ==========================================================
    chapter("5. 次日浓度预报及原型系统", page_break=True)
    section("5.1 次日连续浓度区间校准")
    linear, ridge, tree = s3["task_r2_nextday_forecast"]
    para(
        f"交互原型需要同时给出次日浓度点预测、分位数区间与四档概率，且三者来自同一概率分布。为此，次日连续浓度模型按四阶段时间协议训练与校准："
        f"先以第一年（2013 年 3 月至 2014 年 2 月）为初始训练集，在第二年按四个季度依次向前扩窗验证并选出验证误差最小的模型；将入选模型在前两年（共 {interval['n_fit']:,} 条记录）上重新拟合后，"
        f"用第三年（2015 年 3 月至 2016 年 2 月，共 {interval['n_calibration']:,} 条记录）的样本外对数预测残差构造非参数经验误差分布；所有模型权重与残差分位点在进入第四年独立测试期前全部冻结。"
    )
    table(
        ["次日浓度候选模型", "第二年四折验证 MAE", "留出年原尺度 R²", "留出年 RMSE", "留出年 MAE"],
        [
            [
                r["model"],
                f"{r['validation_MAE']:.2f}",
                f"{r['R2_orig']:.4f}",
                f"{r['RMSE_orig']:.2f}",
                f"{r['MAE_orig']:.2f}",
            ]
            for r in s3["task_r2_nextday_forecast"]
        ],
        f"表 7a　次日 PM2.5 浓度预报模型验证与留出年对比（单位：μg/m³；直接沿用当日浓度的持续性基线 MAE 为 {interval['persistence_mae']:.2f}）",
        [1.95, 1.25, 1.05, 1.05, 1.05],
        next(i for i, r in enumerate(s3["task_r2_nextday_forecast"]) if r["selected"]),
    )
    iv_groups = [
        ("all", "全部留出站点日"),
        ("heavy", "实际重污染日 (>150)"),
        ("spring", "春季 (3–5 月)"),
        ("summer", "夏季 (6–8 月)"),
        ("autumn", "秋季 (9–11 月)"),
        ("winter", "冬季 (12–2 月)"),
    ]
    table(
        [
            "目标日评估分组",
            "站点日数",
            "全局区间覆盖率",
            "12 组分层覆盖率",
            "均宽 (全局→分层)",
            "Winkler 评分 (全局→分层)",
        ],
        [
            [
                label,
                str(int(iv_comp.loc[("pooled", k), "n"])),
                f"{iv_comp.loc[('pooled', k), 'coverage']:.2%}",
                f"{iv_comp.loc[('stratified', k), 'coverage']:.2%}",
                f"{iv_comp.loc[('pooled', k), 'width']:.1f} → {iv_comp.loc[('stratified', k), 'width']:.1f}",
                f"{iv_comp.loc[('pooled', k), 'score']:.1f} → {iv_comp.loc[('stratified', k), 'score']:.1f}",
            ]
            for k, label in iv_groups
        ],
        "表 7b　基于第三年残差校准的第 10–90 分位（80%）预测区间：全局同方差 vs 季节×预测水平 12 组分层校准（均宽与 Winkler 评分单位：μg/m³）",
        [1.45, 0.72, 1.00, 1.02, 1.15, 1.25],
        1,
    )
    p_all, s_all = iv_comp.loc[("pooled", "all")], iv_comp.loc[("stratified", "all")]
    p_hv, s_hv = iv_comp.loc[("pooled", "heavy")], iv_comp.loc[("stratified", "heavy")]
    p_wi, s_wi = iv_comp.loc[("pooled", "winter")], iv_comp.loc[("stratified", "winter")]
    p_sp, s_sp = iv_comp.loc[("pooled", "spring")], iv_comp.loc[("stratified", "spring")]
    para(
        f"表 7a 显示，{ridge['model']} 在第二年四季度滚动验证中的 MAE 最低（{ridge['validation_MAE']:.2f} μg/m³），其在留出年上的 MAE（{ridge['MAE_orig']:.2f} μg/m³）以及普通最小二乘基准的 MAE（{linear['MAE_orig']:.2f} μg/m³）均低于直接沿用当日浓度的持续性基线（{interval['persistence_mae']:.2f} μg/m³）和直方图梯度提升树（{tree['MAE_orig']:.2f} μg/m³）。"
        f"表 7b 对比了两种基于第三年样本外残差的第 10–90 分位（名义 80%）预测区间校准方案，并给出温克勒评分（Winkler 评分，同时衡量区间宽度与未覆盖惩罚，越小越好）。"
        f"全局同方差区间在全样本上的覆盖率为 {p_all.coverage:.2%}，但在冬季（{p_wi.coverage:.2%}）和实际重污染日（{p_hv.coverage:.2%}）覆盖明显偏低；"
        f"改按“目标季节（4 季）× 岭回归预测水平三分位（3 档）”分 12 组校准后，实际重污染日覆盖率升至 {s_hv.coverage:.2%}（仍低于名义 80%），冬季覆盖率升至 {s_wi.coverage:.2%}，全样本平均区间宽度由 {p_all.width:.2f} 缩窄至 {s_all.width:.2f} μg/m³，温克勒评分由 {p_all.score:.2f} 降至 {s_all.score:.2f}。"
        f"不过受单个校准年份分组样本量限制，春季覆盖率由 {p_sp.coverage:.2%} 降至 {s_sp.coverage:.2%}，因此原型界面将全局与分层两套区间并列展示供对照。"
    )

    section("5.2 交互原型历史回放")
    cases = pd.read_csv(METRICS_DIR / "scenario_replay.csv")
    cn = st_stats.set_index("station").station_cn
    para(
        "配套开发的《北京空气质量分析与次日预警》Streamlit 交互原型包含五个视图：空间总览与监测网、数据清洗与模型诊断、气象归一化与年度变化、次日预警与代价决策、历史回放与情景模拟。"
        "在历史回放模块中，系统按气象与浓度条件定义了四类典型天气预设（按站点和日期排序自动抽取首条满足条件的有效留出记录），展示岭回归经验分布输出的点预测、全局与 12 组分层区间及四档概率，并在页面底部并列列出同一站点日的广义加性逻辑回归与普通二元 Logistic 预警概率，用户也可以拖动滑块修改气象条件做假设模拟。"
    )
    table(
        ["典型天气情景", "代表站点", "预测目标日", "预测均值", "次日实测", "次日重污染概率"],
        [
            [
                r.scenario,
                cn[r.station],
                r.target_date,
                f"{r.prediction:.2f}",
                f"{r.PM25_next:.2f}",
                f"{r.p3:.2%}",
            ]
            for r in cases.itertuples()
        ],
        "表 7c　交互原型四类典型历史天气过程次日预报回放明细（浓度单位：μg/m³）",
        [1.55, 0.90, 1.15, 0.80, 0.80, 1.05],
    )
    winter, wind = cases.iloc[0], cases.iloc[1]
    para(
        f"表 7c 列出了四类预设案例的回放结果。在“冬季静稳高湿雾霾”案例中，{cn[winter.station]}站于 {winter.date} 实测 PM2.5 为 {winter.PM25:.2f} μg/m³，次日四档概率中最高的一档为轻中度污染（75–150 μg/m³），但重度污染概率达到 {winter.p3:.2%}，超过 r = 5 对应的 16.7% 预警线，因此系统触发预警；次日冷空气提前进入，实测浓度降至 {winter.PM25_next:.2f} μg/m³，属于污染转折期的预防性误报。"
        f"在“西北强风”案例中（目标日 {wind.target_date}），模型预测均值为 {wind.prediction:.2f} μg/m³，与次日实测 {wind.PM25_next:.2f} μg/m³ 仅差 {wind.abs_error:.2f} μg/m³。"
        "当用户在界面上手动改动风速、风向或温湿度参数时，系统会同步重算风矢量分量并切换为不显示实测评分的假设模拟模式，避免将反事实推演与历史回测结果混淆。"
    )

    section("5.3 应用建议")
    para(
        f"结合上述空间归因、气象归一化与代价敏感决策结果，日常管理与预警可落到三项具体做法：空间排查方面，混合效应模型剥离全市共性气象后，东四（{stations['东四']:+.2f}%）、农展馆（{stations['农展馆']:+.2f}%）和天坛（{stations['天坛']:+.2f}%）等城区站点仍偏高，可将局地交通、扬尘与面源巡查重点放在这些片区；"
        "次日预警方面，宜以基于漏报代价的阈值（如 r = 5 对应 1/6）替代固定 0.50 阈值，并将单日至少 6 站同时触发预警作为启动跨区会商的参考线；"
        "年度评估方面，建议并行报告原始均值与同月气象归一化浓度，将 2016–2017 年冬季等不利天气引起的短期回升与中长期趋势分开观察。"
    )
    para("系统演示视频见提交包 demo.mp4")
    from docx.opc.constants import RELATIONSHIP_TYPE as RT

    for label, url in [
        ("项目代码仓库链接", PROJECT),
    ]:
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
    loc_total = count_script_lines(
        [
            "01_data_prep.py",
            "02_eda_diagnostics.py",
            "protocol.py",
            "team.py",
            "03_regression_models.py",
            "normalisation.py",
            "04_classification_models.py",
            "forecast.py",
            "validation.py",
            "app.py",
            "05_generate_figures.py",
            "06_build_report.py",
            "07_build_ppt.py",
            "08_record_demo.py",
            "talk.py",
            "release.py",
            "run_all.py",
            "tests/test_pipeline.py",
        ]
    )
    para(
        f"本项目由{GROUP}四位成员协同完成，全员共同参与选题讨论、口径核对、文档整理及现场答辩，按任务模块分为数据整理、同日回归、次日预警和原型集成四个方向推进（表 8）。"
        f"整个项目共交付 18 份代码脚本（累计 {loc_total:,} 行）、31 份结构化指标文件、10 张统计图、5 视图交互原型系统以及 16 项自动化测试。"
    )
    team_rows = [[f"{n}（{sid}）", role, task, "25%"] for n, sid, role, task, _ in TEAM]
    table(
        ["成员（学号）", "主要分工方向", "参与工作内容", "贡献度"],
        team_rows,
        "表 8　第 15 组成员分工概览",
        [1.45, 1.35, 3.10, 0.65],
    )
    para(
        "在过程管理上，小组按“数据整理—回归归因—次日预警—原型集成”四个阶段依次推进，并在阶段衔接处以统一脚本和数据切分规范核对指标口径（表 9）。各阶段产出均以仓库实际运行结果和自动化测试作为验收依据。"
    )
    milestone_rows = [
        [
            "阶段一：数据整理及诊断",
            "确定国标日均有效性筛选、缺失值因果插补及三类任务的时间边界。",
            f"聚合 {s1['total_hourly_rows']:,} 条小时观测为 {s1['total_daily_rows']:,} 个站点日，筛选 {s1['valid_target_days']:,} 个有效日；剔除露点后最大 VIF 由 {max(s2['vif_with_dewp'].values()):.2f} 降至 {max(s2['vif_selected'].values()):.2f}。",
        ],
        [
            "阶段二：同日回归及归因",
            "完成线性基准、广义加性模型、混合效应 AR(1) 校正及历史气象归一化分解。",
            f"完成 8 个同日回归模型对比（GAM 原尺度 R² = {gam_r2_orig:.4f}），站内一阶残差自相关降至 {diag['AR1_post_ACF1']:.3f}，并完成三组块长自助法检验。",
        ],
        [
            "阶段三：次日预报及预警",
            "按目标日期切分留出年，完成二分类预警、四档分类、平行线检验及区间校准。",
            f"锁定 {s4['test_n']:,} 条无泄漏留出样本；r = 5 下加权损失降低 {r5.cost_reduction_pct:.2f}%，12 组分层校准将重污染日覆盖率升至 {iv_comp.loc[('stratified', 'heavy'), 'coverage']:.2%}。",
        ],
        [
            "阶段四：原型集成及核验",
            "集成 Streamlit 五视图原型，生成统计图、报告、答辩 PPT 及演示视频。",
            "通过 16 项自动化测试，核对报告、PPT、视频字幕与指标汇总表中的关键数据一致。",
        ],
    ]
    table(
        ["推进阶段", "主要任务", "客观数据及验收结果"],
        milestone_rows,
        "表 9　项目四阶段推进过程及量化验收记录",
        [1.55, 2.25, 2.75],
    )

    # ==========================================================
    # 第 7 章：总结、改进方向及 AI 工具说明
    # ==========================================================
    chapter("7. 项目总结、改进方向及 AI 工具说明", page_break=True)
    section("7.1 总结及不足")
    para(
        f"基于北京 12 个国控站点四年的面板观测，本项目完成了假设诊断、同日归因、气象归一化与次日预警四个环节的统计建模。"
        f"结果显示，针对 PM2.5 数据的右偏厚尾、变量共线与站内序列相关问题，采用对数变换、Duan Smearing 还原、二维风场加性模型与一阶自回归混合效应模型，既把同日原尺度 R² 提高到 {gam_r2_orig:.4f}，也修正了普通最小二乘对标准误的低估。"
        f"同月气象归一化分解表明，2016–2017 年度实测均值同比上升 {year.pm25_obs_yoy:+.2f} μg/m³ 中，气象项贡献 {year.weather_yoy:+.2f} μg/m³，而全期气象归一化月均斜率为 {tr_gam['slope']:+.2f} μg/m³/年。"
        f"在次日预警任务中，严格按目标日期切分留出年后的对照实验表明，加入合理滞后特征的普通二元 Logistic 回归与岭回归表现稳定、概率校准良好，且结合非对称漏报代价调整决策阈值比只追求默认阈值准确率更贴合预警需要。"
    )
    para(
        "当前分析仍有三方面局限。首先，留出评估只覆盖单个观测年度（2016 年 3 月至 2017 年 2 月），且缺少逐日污染源排放清单和大气边界层高度垂直观测，因此气象归一化后的标准天气趋势仍可能混入部分未观测到的气象共变。"
        f"其次，在次日浓度区间预报中，全局同方差经验区间在实际重污染日（>150 μg/m³）的覆盖率仅为 {coverage['above150']['coverage']:.2%}；按季节和预测水平分 12 组校准后虽提升至 {iv_comp.loc[('stratified', 'heavy'), 'coverage']:.2%}（冬季升至 {iv_comp.loc[('stratified', 'winter'), 'coverage']:.2%}），但仍低于名义 80%，且由于单个校准年每组样本有限，春季覆盖率出现回落。"
        "最后，当前四档分类只面向单一污染物 PM2.5，尚未纳入夏季常见的臭氧（O₃）等其他空气质量分指数。"
    )

    section("7.2 后续改进方向")
    para(
        "针对上述局限，后续可以在三个方向继续完善。对于区间覆盖不足与分箱小样本波动问题，可在拥有多年份数据时改用滚动校准窗口下的自适应共形预测或平滑分位数广义加性模型，减少离散分组带来的方差。"
        "对于天气突变导致的次日转折误差，可在原型中接入数值天气预报（NWP，即基于大气物理方程计算的未来气象预报）接口，将未来 24 小时风场、逆温层与边界层高度预报作为输入，替代仅依赖当日实测的纯滞后预报。"
        "对于多污染物与区域协同问题，可将模型扩展为 PM2.5 与臭氧联合分层混合模型，并在预警决策中考虑邻近站点联动损失。"
    )

    section("7.3 AI 工具使用说明")
    para(
        "项目开发过程中，团队在工程实现与文档制作环节借助了生成式 AI 工具（包括 Codex、Antigravity）。"
        "AI 工具的辅助范围包括 Streamlit 交互页面样式与 Plotly 图表代码、Matplotlib 多子图排版脚本、Word 与 PPT 自动生成模板、Playwright 录屏脚本、自动化测试脚手架编写，以及交叉审查问题定位和报告、讲稿初稿的文字润色。"
        "项目选题、GB 3095—2012 有效日筛选与因果插补规则、三类任务时间切分边界（包括交叉复核发现并修正跨年目标日切分错误）、基准与扩展模型选型以及统计参数的物理和业务解读由团队成员自主确定、核验。"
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
            [
                executable,
                f"-env:UserInstallation={profile}",
                "--headless",
                "--convert-to",
                "pdf",
                "--outdir",
                tmp,
                str(docx_path),
            ],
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
