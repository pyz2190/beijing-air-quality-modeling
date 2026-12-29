# -*- coding: utf-8 -*-
"""
06_build_report.py
从模型输出重建课程报告，并在单独的 LibreOffice 配置目录中导出 PDF。
"""

import json
from math import expm1
from team import TEAM, PROJECT, VIDEO, GROUP, set_properties, wind_examples
import subprocess
from pathlib import Path
import os
import shutil
import tempfile
import pandas as pd
from docx import Document
from docx.shared import Inches, Pt, RGBColor, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn

BASE_DIR = Path(__file__).resolve().parent.parent
METRICS_DIR = BASE_DIR / "outputs" / "metrics"
FIG_DIR = BASE_DIR / "outputs" / "figures"
REPORT_DIR = BASE_DIR / "report"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

NAVY = RGBColor(0x1E, 0x3A, 0x5F)
TEAL = RGBColor(0x0D, 0x94, 0x88)
SLATE = RGBColor(0x47, 0x55, 0x69)
DARK = RGBColor(0x0F, 0x17, 0x2A)
CORAL = RGBColor(0xC0, 0x39, 0x2B)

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


def set_cell_margins(cell, top=80, bottom=80, left=110, right=110):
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


def set_run_font(run, font_name="Microsoft YaHei", size_pt=10.5, bold=False, italic=False, color=DARK):
    run.font.name = font_name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = color


def add_heading_styled(doc, text, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.keep_with_next = True
    if level == 1:
        p.paragraph_format.space_before = Pt(16)
        p.paragraph_format.space_after = Pt(7)
        # 添加底部细线增强学术层次感
        pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="3" w:color="1E3A5F"/></w:pBdr>')
        p._p.get_or_add_pPr().append(pBdr)
        r = p.add_run(text)
        set_run_font(r, size_pt=14.5, bold=True, color=NAVY)
    elif level == 2:
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(5)
        r = p.add_run(text)
        set_run_font(r, size_pt=12.0, bold=True, color=TEAL)
    else:
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(3)
        r = p.add_run(text)
        set_run_font(r, size_pt=10.8, bold=True, color=NAVY)
    return p


def add_body_p(doc, text, bold_prefix=None, space_after=5.5, indent=False):
    p = doc.add_paragraph()
    p.paragraph_format.line_spacing = 1.38
    p.paragraph_format.space_after = Pt(space_after)
    if indent:
        p.paragraph_format.first_line_indent = Cm(0.74)
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        set_run_font(rb, size_pt=10.2, bold=True, color=NAVY)
    r = p.add_run(text)
    set_run_font(r, size_pt=10.2, bold=False, color=DARK)
    return p


def add_bullet(doc, bold_prefix, text):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.line_spacing = 1.32
    p.paragraph_format.space_after = Pt(3.5)
    rb = p.add_run(bold_prefix)
    set_run_font(rb, size_pt=10.0, bold=True, color=NAVY)
    r = p.add_run(text)
    set_run_font(r, size_pt=10.0, bold=False, color=DARK)
    return p


def add_callout_box(doc, title, lines, bg_hex="F1F5F9", border_hex="1E3A5F"):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    set_cell_shading(cell, bg_hex)
    set_cell_margins(cell, top=120, bottom=120, left=180, right=160)
    tcPr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:left w:val="single" w:sz="24" w:space="0" w:color="{border_hex}"/>'
        f'<w:top w:val="none"/><w:right w:val="none"/><w:bottom w:val="none"/>'
        f'</w:tcBorders>'
    )
    tcPr.append(borders)
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(4)
    rt = p.add_run(title)
    set_run_font(rt, size_pt=10.5, bold=True, color=NAVY)
    for idx, line in enumerate(lines):
        pl = cell.add_paragraph()
        pl.paragraph_format.line_spacing = 1.3
        pl.paragraph_format.space_after = Pt(2 if idx < len(lines) - 1 else 0)
        rl = pl.add_run(line)
        set_run_font(rl, size_pt=9.6, color=DARK)
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_after = Pt(4)


def add_styled_table(doc, headers, rows, caption=None, col_widths=None, highlight_row_idx=None):
    if caption:
        pc = doc.add_paragraph()
        pc.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pc.paragraph_format.space_before = Pt(6)
        pc.paragraph_format.space_after = Pt(4)
        pc.paragraph_format.keep_with_next = True
        rc = pc.add_run(caption)
        set_run_font(rc, size_pt=9.5, bold=True, color=NAVY)

    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)

    # 表头
    hdr_cells = tbl.rows[0].cells
    trPr = tbl.rows[0]._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    for j, h in enumerate(headers):
        c = hdr_cells[j]
        set_cell_shading(c, "1E3A5F")
        set_cell_margins(c, top=75, bottom=75, left=80, right=80)
        c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = c.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(str(h))
        set_run_font(r, size_pt=8.8, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))

    # 数据行
    for i, row in enumerate(rows):
        cells = tbl.rows[i + 1].cells
        bg = "E6F4F1" if (highlight_row_idx is not None and i == highlight_row_idx) else ("F8FAFC" if i % 2 == 1 else "FFFFFF")
        is_hl = (highlight_row_idx is not None and i == highlight_row_idx)
        for j, val in enumerate(row):
            c = cells[j]
            set_cell_shading(c, bg)
            set_cell_margins(c, top=55, bottom=55, left=75, right=75)
            c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(0)
            r = p.add_run(str(val))
            set_run_font(r, size_pt=8.6, bold=is_hl, color=NAVY if is_hl else DARK)

    for row in tbl.rows:
        row._tr.get_or_add_trPr().append(OxmlElement("w:cantSplit"))
        for cell in row.cells:
            cell.paragraphs[0].paragraph_format.line_spacing = 1.0
    if col_widths:
        tbl.autofit = False
        for j, w in enumerate(col_widths):
            width = Inches(w*6.35/sum(col_widths))
            tbl.columns[j].width = width
            for cell in tbl.columns[j].cells:
                cell.width = width
    sp = doc.add_paragraph()
    sp.paragraph_format.line_spacing = Pt(5)
    sp.paragraph_format.space_after = Pt(0)
    return tbl


def add_figure_block(doc, fig_name, caption, width_in=6.2):
    fig_path = FIG_DIR / fig_name
    p_img = doc.add_paragraph()
    p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_img.paragraph_format.space_before = Pt(6)
    p_img.paragraph_format.space_after = Pt(3)
    p_img.paragraph_format.keep_with_next = True
    run = p_img.add_run()
    run.add_picture(str(fig_path), width=Inches(width_in))

    p_cap = doc.add_paragraph()
    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_cap.paragraph_format.space_after = Pt(7)
    rc = p_cap.add_run(caption)
    set_run_font(rc, size_pt=9.2, bold=True, color=SLATE)


def build_report():
    # 加载所有动态实验结果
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
    ord_comp = pd.read_csv(METRICS_DIR / "ordinal_classification_comparison.csv")
    cost_df = pd.read_csv(METRICS_DIR / "cost_sensitive_thresholds.csv")
    ord_or = pd.read_csv(METRICS_DIR / "ordinal_logit_params.csv")

    doc = Document()
    set_properties(doc,"项目报告")

    # 页面边距与页眉页脚设置
    sec = doc.sections[0]
    sec.page_height = Cm(29.7)
    sec.page_width = Cm(21)
    sec.top_margin = Cm(2)
    sec.bottom_margin = Cm(1.9)
    sec.left_margin = Cm(2.3)
    sec.right_margin = Cm(2.3)
    sec.different_first_page_header_footer = True

    hdr = sec.header.paragraphs[0]
    hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    rh = hdr.add_run("《统计分析与建模》2026 期末项目报告 ｜ 北京空气质量时空建模、气象归一化与次日预警")
    set_run_font(rh, size_pt=8.2, color=SLATE)
    add_page_number_footer(sec)

    # ==========================================================
    # 封面页
    # ==========================================================
    p_top = doc.add_paragraph()
    p_top.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_top.paragraph_format.space_before = Pt(36)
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
    p_sub.paragraph_format.space_after = Pt(28)
    rt2 = p_sub.add_run("Spatio-Temporal Mixed Modeling, Meteorological Normalisation,\nand Next-Day Forecasts for Beijing PM2.5 (2013–2017)")
    set_run_font(rt2, size_pt=10.5, italic=True, color=SLATE)

    # 封面元数据表格
    cover_rows = [
        ["项目选题领域", "环境统计与公共治理决策"],
        ["项目仓库", PROJECT],
        ["演示视频", VIDEO],
        ["数据来源与协议", "UCI Beijing Multi-Site Air Quality (2013–2017, 12 站, CC BY 4.0)"],
        ["核心统计模型", "回归：OLS/Ridge/LASSO → GAM(样条+风场张量积) / LMM+AR(1) / 气象归一化\n分类：Logistic/LDA/QDA → 有序逻辑回归(联合 Wald 检验) / 多项Logit / GAM-Logit / 代价敏感优化"],
        ["原型展示系统", "《北京空气质量分析与次日预警》（Streamlit 与 Plotly）"],
        [GROUP + "　组员与学号", "\n".join(f"{name}　{sid}　{role}" for name,sid,role,_,_ in TEAM)],
        ["课程项目", "2026 年《统计分析与建模》"],
    ]
    add_styled_table(doc, ["项目信息", "内容说明"], cover_rows, col_widths=[1.6, 4.7])
    doc.add_page_break()

    tr_obs = s3["meteorological_normalisation_trends"]["observed"]
    tr_gam = s3["meteorological_normalisation_trends"]["gam_normalised"]
    tr_rf = s3["meteorological_normalisation_trends"]["rf_normalised"]
    gam_r2_orig = reg_comp.loc[reg_comp["model"].str.contains("GAM"), "R2_orig"].iloc[0]
    gam_mae_orig = reg_comp.loc[reg_comp["model"].str.contains("GAM"), "MAE_orig"].iloc[0]
    gam_auc = bin_comp.loc[bin_comp["model"].str.contains("GAM-Logit"), "ROC_AUC"].iloc[0]
    gam_cal = bin_comp.loc[bin_comp["model"].str.contains("GAM-Logit"), "Cal_Slope"].iloc[0]
    wald = s4["parallel_wald"]
    r5 = cost_df.set_index("cost_ratio_FN_to_FP").loc[5]
    year = ann_df.iloc[-1]
    interval = s3["forecast_interval"]
    coverage = interval["coverage_by_group"]
    selected = next(row for row in s3["task_r2_nextday_forecast"] if row["selected"])
    gam_bin = bin_comp[bin_comp.model.str.startswith("GAM-Logit")].iloc[0]
    beta = lmm_ar1.set_index("feature").loc["time_year"]
    stations = lmm_re.set_index("station_cn").pct_effect_vs_avg
    diag = s3["lmm_diagnostics"]
    ols = s3["ols_diagnostics"]
    def title(text):
        add_heading_styled(doc,text,1).paragraph_format.page_break_before = True
    def section(text):
        add_heading_styled(doc,text,2)
    def para(text):
        add_body_p(doc,text,indent=True)
    def figure(num,caption,width=6.22):
        name, = FIG_DIR.glob(f"fig{num:02d}_*.png")
        add_figure_block(doc,name.name,f"图 {num}　{caption}",width)
    def table(headers,rows,caption,widths=None,hi=None):
        add_styled_table(doc,headers,rows,caption,widths,hi)

    add_heading_styled(doc,"摘要与研究问题",1)
    para("监测人员在一天结束时面临一个取舍。怎样提前找出明天可能发生重污染的站点，同时控制误报带来的复核工作量？回看历年记录时，天气差异又能解释多少浓度变化？")
    para(f"北京 12 个监测站记录了 2013 年 3 月至 2017 年 2 月的污染物和气象条件。我们用 {s1['valid_target_days']:,} 个有效站点日比较同日气象条件，估计历史趋势，并用末年数据检验次日预报。")
    section("同日条件与次日预测")
    para(f"在 2016 年 3 月至 2017 年 2 月的留出年，同日气象样条模型的 R² 为 {gam_r2_orig:.4f}，平均绝对误差为 {gam_mae_orig:.2f} μg/m³。只使用目标日前的信息时，验证期选出的次日浓度模型为 {interval['model']}，平均绝对误差为 {selected['MAE_orig']:.2f} μg/m³。")
    para(f"次日 PM2.5 超过 150 μg/m³ 的 GAM-Logit 二分类 ROC-AUC 为 {gam_auc:.4f}。设一次漏报的代价为误报的 5 倍，将阈值从 0.50 降至 1/6，召回率从 {r5.default_05_recall:.1%} 提高到 {r5.opt_recall:.1%}，精确率降至 {r5.opt_precision:.1%}。按站点日计的假设损失下降 {r5.cost_reduction_pct:.2f}%。")
    section("气象归一化与年度变化")
    para(f"在固定全年气候分布下，GAM 归一化月均浓度的 Theil–Sen 斜率为 {tr_gam['slope']:+.2f} μg/m³/年。末年观测浓度同比增加 {year.pm25_obs_yoy:.2f} μg/m³，模型估计的天气差异为 {year.weather_yoy:+.2f} μg/m³。既有气象变量不能覆盖所有影响因素，长期浓度变化也不能直接换算为人为减排量。")
    section("1. 数据来源与分析单位")
    para("数据取自 UCI Beijing Multi-Site Air Quality [1,9]。污染物来自监测站，气象变量由邻近气象站匹配。一个站点日在分析中占一个观测单位。每个有效站点日权重相同，缺测较多的站点贡献较少。全网均值描述监测站观测水平，人口暴露还需居民分布等资料。")
    para("依据研究期使用的 GB 3095—2012 表 4 [8]，有效日均浓度至少需要 20 个小时值。本文按 35、75、150 μg/m³ 三个断点构造四档 PM2.5 日均浓度标签，区间右闭。综合 AQI 需要同时考虑多种污染物分指数，本文没有估计综合 AQI。")

    title("2. 样本筛选与站点差异")
    miss = s1["daily_missing_before"]["PM25"]["count"]
    wd = [r["miss_pct_wd"] for r in s1["hourly_missing_by_station"]]
    para(f"原始数据有 {s1['total_hourly_rows']:,} 条小时记录和 {s1['total_daily_rows']:,} 个站点日。少于 6 小时的 {s1['low_valid_hours_replaced']} 个站点日中，全天缺测 {miss} 个。风向的站点小时缺失率范围为 {min(wd):.3f}%–{max(wd):.3f}%。总计 {s1['invalid_target_days']} 个站点日不足 20 小时，均排除在响应变量和评分之外。")
    para("输入端把不足 6 小时的 PM2.5 视为缺失，依次用同日同区、同日全市中位数及站内过去最多 5 日的信息补齐。先保留原观测用于标签，再生成滞后值和前 3 日、前 7 日均值。由小时温度和露点推算相对湿度，风速按来向分解后取日均矢量。")
    table(["站点","区域","均值","标准差","中位数","P90","超标占比"],
          [[r.station_cn,r.zone_cn,f"{r.pm25_mean:.2f}",f"{r.pm25_sd:.2f}",f"{r.pm25_median:.2f}",f"{r.pm25_p90:.2f}",f"{r.heavy_pct:.2f}%"] for r in st_stats.itertuples()],
          "表 1　有效站点日 PM2.5 分布（μg/m³，超标指超过 150）",[1.02,1.06,.86,.86,.86,.78,.93])
    figure(1,"站点分布与历月季节周期。箱线图省略离群点，供暖季按 11 月 15 日至次年 3 月 15 日近似。",5.88)

    title("2.1 共线性与时间相关")
    para(f"供暖季日均浓度为 {s2['regime_tests']['heating_mean']:.2f} μg/m³，非供暖季为 {s2['regime_tests']['non_heating_mean']:.2f} μg/m³。供暖季与天气和季节同步变化，不能据均值差识别供暖的因果效应。逐站比较也受同日共同天气和站内持续性影响。")
    outliers = s1["outlier_summary"]
    para(f"以上四分位数加 1.5 倍四分位距为界，{outliers['count_above_IQR_fence']} 个站点日超过 {outliers['IQR_upper_fence']:.2f} μg/m³。高值日正是预警关注的对象，主分析保留这些观测。")
    figure(2,"训练集主回归设计的 VIF 与全期站点日秩相关矩阵")
    para(f"VIF 比较使用相同训练样本、站点固定效应和季节谐波。去掉露点后，最大 VIF 从 {max(s2['vif_with_dewp'].values()):.2f} 降至 {max(s2['vif_selected'].values()):.2f}。气温和年周期余弦项分别为 {s2['vif_selected']['TEMP']:.2f}、{s2['vif_selected']['cos_doy']:.2f}，仍存在共线性，单个系数的方向和幅度需谨慎解释。")
    figure(3,"有效日浓度的偏度、站内残差相关及标准误比较")
    para(f"各站按日历日对齐，缺测日不与其前后两日拼接。OLS 的一阶残差相关均值为 {ols['Residual_ACF1_mean_station']:.3f}，LMM 经 AR(1) 变换后为 {diag['AR1_post_ACF1']:.3f}。二至七阶相关见图 3。相关减弱仍不足以认定残差为白噪声。")

    title("3. 同日 PM2.5 浓度估计")
    para(f"同日模型输入当天实测气象、日历和站点信息。分析以 3 月为年度起点，训练 {s3['sample_sizes']['train']:,} 个站点日，末年留出 {s3['sample_sizes']['test']:,} 个。以 2014 年 3 月和 2015 年 3 月为两次验证起点，在训练期逐年扩窗，预处理和正则化参数只在折内学习。")
    para("响应为 ln(1+PM2.5)。线性模型采用站点固定效应，GAM 使用中心化自然样条、年内周期样条和二维风矢量张量积 [4]。用训练残差的指数均值作 Duan 还原校正 [5]。误差和 R² 分别在对数与浓度尺度计算。AIC 仅描述训练拟合。")
    table(["模型","对数 R²","原尺度 R²","RMSE","MAE","训练 AIC"],
          [[r.model.split(" (")[0],f"{r.R2_log:.4f}",f"{r.R2_orig:.4f}",f"{r.RMSE_orig:.2f}",f"{r.MAE_orig:.2f}",f"{r.AIC:.1f}" if pd.notna(r.AIC) else "—"] for r in reg_comp.itertuples()],
          "表 2　留出年同日估计（RMSE、MAE 单位均为 μg/m³）",[2.15,.85,.95,.78,.74,.9],3)
    figure(4,"同日模型留出年表现与训练期两折扩窗验证")
    para(f"同日 GAM 比 OLS 的原尺度 MAE 低 {s3['task_r1_attribution_models'][0]['MAE_orig']-gam_mae_orig:.2f} μg/m³。另以训练期 99.5% 分位数 {s3['winsor995_sensitivity']['training_cutoff']:.2f} μg/m³ 为上限做敏感性分析，时间系数相对变化 {s3['winsor995_sensitivity']['diff_pct']:.2f}%。")

    title("3.1 非线性气象关联")
    figure(5,"GAM 的中心化对数响应剖面与二维风场拟合值")
    para("前三个剖面将基准站设为东四，其他输入固定在训练样本的参考值。曲线减去该网格上的平均对数拟合值，零点表示参考水平。阴影为基于模型协方差的点态区间，未包含变量选择及空间相关带来的不确定性。")
    para("相对湿度和气温曲线描述同一参考条件下的模型变化。风速剖面根据训练期风速分组同步调整静风占比和矢量分量，二维图用训练集中风矢量最近的 80 条记录估计平均风速和静风比例，标量风速不低于合成矢量模长，其他项按训练记录平均预测。它们反映多变量联合变化，无法据此确定化学反应阈值或污染物来源。")
    north,south = wind_examples(s3)
    para(f"图 5 右下角的曲面显示，偏南风一侧的拟合浓度较高。例如东西分量为 {north[0]:+.3f} m/s 时，南北分量为 {north[1]:+.3f} 和 {south[1]:+.3f} m/s 的网格点分别对应 {north[2]:.2f} 和 {south[2]:.2f} μg/m³，相差 {south[2]-north[2]:.2f} μg/m³。")
    section("3.2 为什么还需要混合模型")
    para("同一个站点反复观测，长期平均水平可能不同。混合模型将站点偏离作为随机截距，另拟合随机时间斜率作探索。由于所有站点可能共同受到区域气象影响，站点随机截距无法完整表示空间相关。")

    title("3.3 站点效应与 AR(1) 误差校正")
    figure(6,"混合模型的站点随机截距与地理位置。百分比按 exp(随机截距)−1 换算。")
    para(f"控制协变量后，东四、万寿西宫和定陵的相对偏离分别为 {stations['东四']:+.2f}%、{stations['万寿西宫']:+.2f}% 和 {stations['定陵']:+.2f}%。条件 ICC 为 {diag['conditional_ICC']:.2%}，是站点截距方差占截距方差与残差方差之和的比例。剩余方差包含各类扰动，不能解释成气象贡献率。")
    focus = lmm_ar1[lmm_ar1.feature.isin(["time_year","heating_season","RH","WSPM","wind_v","PRES","TEMP","log_rain"])]
    table(["协变量","LMM β","标准误","AR(1) β","标准误","标准误比"],
        [[FEAT_CN.get(r.feature,r.feature),f"{r.beta_lmm:+.4f}",f"{r.se_lmm:.4f}",f"{r.beta_lmm_ar1:+.4f}",f"{r.se_lmm_ar1:.4f}",f"{r.se_inflation_ratio:.2f}"] for r in focus.itertuples()],
        "表 3　随机截距模型与按实际日历间隔变换后的模型",[1.84,.94,.87,.94,.87,.9])
    para(f"AR(1) 相关参数为 {diag['AR1_rho_hat']:.3f}。固定气象、季节和站点效应，时间每增加一年，ln(1+PM2.5) 的预测值变化 {beta.beta_lmm_ar1:+.4f}，对应 1+PM2.5 的条件几何均值变化 {expm1(beta.beta_lmm_ar1):+.2%}。连续气象量按训练集标准化。模型已收敛，部分方差估计接近零，表中标准误按模型假设计算。")

    title("3.4 历史气象归一化与年度分解")
    para("回顾性分析单独使用全部四年有效记录。GAM 在浓度尺度对历史实际气象组合逐一求平均，全年基准同时平均季节项，同月基准只替换相同历月的天气。随机森林对照每月使用同一组 200 条全年联合抽样，并固定该月中点时间 [1,3]。")
    figure(7,"全年基准下的月均趋势与保留季节性的同比三项分解")
    table(["年度","观测 O","实际天气 F","标准天气 N","天气 F−N","残差 O−F"],
        [[r.obs_year,*[f"{v:.2f}" for v in (r.pm25_obs,r.fitted,r.pm25_gam_seasonal_norm,r.weather,r.unexplained)]] for r in ann_df.itertuples()],
        "表 4　同月气候基准下的年度均值与差额（μg/m³）",[1.11,.87,1.13,1.16,1.05,1.05],3)
    para(f"末年同比变化为 {year.pm25_obs_yoy:+.3f} μg/m³，包括标准天气下预测变化 {year.pm25_gam_seasonal_norm_yoy:+.3f}、模型内天气项 {year.weather_yoy:+.3f} 及未解释残差 {year.unexplained_yoy:+.3f}。观测年均以有效站点日加权，缺测结构也会影响年际比较。")
    para(f"原始、GAM 和 RF 月序列的年斜率分别为 {tr_obs['theil_sen_slope_ug_per_yr']:+.2f}、{tr_gam['slope']:+.2f} 和 {tr_rf['theil_sen_slope_ug_per_yr']:+.2f} μg/m³。模型对趋势大小的估计有差别。气象归一化后的浓度还会吸收未观测的变化，不能单凭它推断排放政策的净效应 [10]。")

    title("3.5 趋势估计的不确定性")
    para(f"全年气候基准下的 {tr_gam['months']} 个月均值来自同一个模型，一阶样本自相关为 {tr_gam['acf1']:.3f}，其中也可能包含长期趋势。为保留同日各站及相邻日期的依赖结构，对固定设计下的对数残差做分块野生自助法。")
    para("按连续日历日分块，每次随机平移块边界，各块独立抽取 +1 或 −1。把整块残差同乘该符号后加回拟合值，重新估计全部系数与反变换因子，重算全年气象基准和月均序列，再取月对之间的斜率中位数。")
    table(["块长","重复次数","2.5% 分位","97.5% 分位"],
          [[f"{r['block_days']} 日",str(r["replicates"]),*[f"{v:+.3f}" for v in r["percentile_95"]]] for r in tr_gam["sensitivity"]],
          "表 4a　不同块长下年斜率的条件分布（μg/m³/年）",[1,1,1.3,1.3],1)
    para(f"主分析使用 {tr_gam['time_df']} 个时间基函数，中心化时去掉一维常数。换用 8 和 12 个基函数，斜率分别为 {tr_gam['df_sensitivity']['8']:+.3f} 和 {tr_gam['df_sensitivity']['12']:+.3f} μg/m³/年。各设定下方向一致，幅度依赖平滑设定。")
    section("比较年度时如何选择基准")
    para(f"以第一年为起点，末年观测变化为 {year.pm25_obs_vs_Y1:+.3f} μg/m³，天气项变化为 {year.weather_vs_Y1:+.3f} μg/m³。同比则只比较最后两年。年度表采用同月气候以保留年内季节变化，不能从全年基准的月趋势斜率直接推回年度分解。")
    para("气压日差需要前一天的记录，因此首个观测日不进入该回顾模型。区间以已观测协变量、经验气候分布和给定模型为条件，没有覆盖模型选择、未观测排放或仅有四年造成的全部不确定性。")

    title("3.6 归一化结果对模型设定有多敏感")
    checks = pd.read_csv(METRICS_DIR/"gam_basis_sensitivity.csv")
    rows = []
    for k,g in checks.groupby("basis"):
        y = g.iloc[-1]
        changes = g[["standard","weather","unexplained"]].diff().iloc[-1]
        rows.append([str(k),f"{y.annual_slope:+.2f}",f"{y.month_range_detrended:.2f}",*[f"{z:+.2f}" for z in changes]])
    table(["基函数数","年斜率","历月极差","Δ标准浓度","Δ天气","Δ残差"],rows,
          "表 4b　时间样条敏感性。后三列为末年同比，浓度单位为 μg/m³。",[.94,.81,.99,1.1,.88,.85],1)
    para("对每条全年基准序列减去 Theil–Sen 线性趋势，再将同一历月的四个值求平均，取 12 个历月均值的极差。该指标描述剩余的年内波动，也可能含有其他时间变化。")
    para(f"时间基函数从 8 个增加到 12 个时，历月极差从 {rows[0][2]} 增至 {rows[-1][2]} μg/m³。不同设定下年斜率均为负，但曲线形状和同比残差对时间平滑敏感。主分析的 10 个基函数仍留下较强的季节波动。")
    section("为什么四年的天气项都为负")
    audit = pd.DataFrame(tr_gam["weather_audit"])
    weighted = (audit.n*audit["covariance"]).sum()/audit.n.sum()
    para("对每个历月，令 B 为站点、日期等非气象项的指数乘以反变换因子，M 为气象项的指数。实际拟合均值加 1 为 E(BM)，标准天气下为 E(B)E(M)。两者之差为经验协方差，按定义无须等于零。")
    para(f"逐月协方差按有效站点日加权后为 {weighted:+.3f} μg/m³，与全期平均天气项一致。四年拟合值均低于同月标准天气预测。要判断某一年天气是否有利，还需看相邻两年天气项的差。")
    section("随机森林的样本外反变换偏差")
    rf_check = pd.read_csv(METRICS_DIR/"rf_retransform_holdout.csv")
    table(["反变换方式","校正因子","预测均值","平均偏差","MAE"],
          [[n,f"{r.factor:.4f}",f"{r.predicted_mean:.2f}",f"{r.bias:+.2f}",f"{r.mae:.2f}"]
           for n,r in zip(["直接还原","训练残差","校准年残差"],rf_check.itertuples())],
          "表 4c　同日随机森林的独立诊断。偏差为预测减观测，单位 μg/m³。",[1.45,1,1.1,1.1,.88])
    para("仅以前两年训练随机森林，另用第三年估计校准因子，在末年真实天气下评分。训练残差校正没有缩小均值偏差。校准年残差法的绝对误差较小，但平均预测偏低。")

    title("4. 次日重污染二分类")
    auc = s4["auc_comparison"]
    para(f"在站点当天观测完成后，估计该站次日 PM2.5 超过 150 μg/m³ 的概率。预测量包括当前和历史污染、气象与日历特征。按目标日切分，训练 {s4['train_n']:,} 个站点日，截至 {s4['train_last_target']}。留出期从 {s4['test_first_target']} 开始，共 {s4['test_n']:,} 个站点日。")
    table(["模型","ROC-AUC","AP","Brier","校准斜率","召回率"],
        [[r.model.split(" (")[0],f"{r.ROC_AUC:.4f}",f"{r.PR_AUC:.4f}",f"{r.Brier:.4f}",f"{r.Cal_Slope:.3f}",f"{r.Recall_05:.1%}"] for r in bin_comp.itertuples()],
        "表 5　留出年二分类表现。AP 为平均精确率，召回率按 0.50 阈值计算。",[2.14,.95,.79,.76,.95,.81],4)
    figure(8,"二分类模型的区分度与概率校准")
    para(f"GAM-Logit 与普通 Logistic 的 AUC 差为 {auc['difference']:+.5f}。固定已训练模型，在留出年对两组预测按 7 日块配对重抽 {auc['replicates']:,} 次，同日站点共同保留。差值的经验 95% 区间为 [{auc['interval'][0]:+.4f}, {auc['interval'][1]:+.4f}]，跨过零，未显示稳定领先。重污染占比为 {s4['test_heavy_rate_pct']:.2f}%。普通 Logistic 的 AP 更高、Brier 更低。")
    para(f"GAM-Logit 的校准斜率为 {gam_cal:.4f}，截距为 {gam_bin.Cal_Intercept:.4f}。这些数值用来评估概率质量，后续代价计算使用模型原始概率。")

    link_or = pd.read_csv(METRICS_DIR/"binary_logit_odds_ratios.csv").set_index("feature").loc["log_PM25"]
    para(f"另拟合 16 项变量的二元 Logistic。其余变量固定时，当天 ln(1+PM2.5) 每升高一个训练标准差，次日超过 150 的优势 p/(1−p) 乘以 {link_or.OR_per_SD:.2f}，稳健 95% 区间为 [{link_or.OR_ci_low:.2f}, {link_or.OR_ci_high:.2f}]。")
    title("4.1 次日浓度四档与平行线假设")
    para("有序 Logit 对三个累积阈值施加相同的斜率。参照平行线检验的思路 [6]，分别拟合三个累积二元 Logit，联合检验两组相邻斜率差。将各模型影响函数按日合并，用 Bartlett 权重估计含跨阈值协方差的 7 日滞后 HAC 矩阵。")
    table(["模型","准确率","宏 F1","宏 AUC","等级 MAE","RPS"],
        [[r.model.split(" (")[0],f"{r.Accuracy:.3f}",f"{r.Macro_F1:.3f}",f"{r.Macro_AUC:.3f}",f"{r.Ordinal_MAE:.3f}",f"{r.RPS:.3f}"] for r in ord_comp.itertuples()],
        "表 6　四档预测。末两行与有序、多项 Logit 共用 16 项。等级 MAE 与 RPS 越低越好。",[2.15,.8,.75,.83,.99,.72],3)
    figure(9,"累积阈值斜率、共同优势比与多项 Logistic 四档混淆矩阵",5.92)
    para(f"训练集联合 Wald 统计量为 {wald['wald']:.2f}，自由度 {wald['df']}，p = {wald['p_value']:.2e}。按 5% 水平，{wald['features']} 项中有 {wald['n_raw']} 项提示斜率差异，Bonferroni 校正后为 {wald['n_adjusted']} 项。整体结果不支持平行线假设。")
    term = ord_or.set_index("feature").loc["log_PM25"]
    b = next(r for r in wald["per_feature"] if r["feature"]=="log_PM25")
    para(f"当日对数浓度增加一个标准差的共同 OR 为 {term.OR_per_SD:.3f}，稳健 95% 区间为 [{term.OR_ci_low:.3f}, {term.OR_ci_high:.3f}]。三个阈值的斜率分别为 {b['beta_ge1']:.3f}、{b['beta_ge2']:.3f}、{b['beta_ge3']:.3f}，共同 OR 只作压缩描述。有序与普通多项模型均采用相同的 16 项输入，不加惩罚。")

    title("4.2 四档模型比较与系数稳定性")
    lda = ord_comp[ord_comp.model=="LDA 同特征 (16 项)"].iloc[0]
    mn = ord_comp[ord_comp.model.str.startswith("多项 Logistic")].iloc[0]
    para(f"固定同一组 16 项输入后，线性判别分析（LDA）的准确率 {lda.Accuracy:.2%}、宏 F1 {lda.Macro_F1:.4f} 和二次加权 Kappa {lda.QWK:.4f} 均高于普通多项 Logistic 的 {mn.Accuracy:.2%}、{mn.Macro_F1:.4f} 和 {mn.QWK:.4f}。如果更重视每一档的识别，课程基准 LDA 值得保留。")
    para(f"多项 Logistic 的宏 AUC 为 {mn.Macro_AUC:.4f}，略高于 LDA 的 {lda.Macro_AUC:.4f}。若关注概率偏离真实等级的程度，LDA 的 RPS 为 {lda.RPS:.4f}，低于多项模型的 {mn.RPS:.4f}。表 6 前两行另使用较多气象变量和站点信息，末两行仅保留这 16 项。")
    rh = ord_or.set_index("feature").loc["RH"]
    para(f"有序模型中，相对湿度每增加一个标准差的共同 OR 为 {rh.OR_per_SD:.3f}，稳健 95% 区间为 [{rh.OR_ci_low:.3f}, {rh.OR_ci_high:.3f}]。当日湿度与当日浓度的秩相关无法替代调整其他变量后的次日关联。")
    section("删去相关输入后，哪些系数会改变方向")
    effects = pd.read_csv(METRICS_DIR/"ordinal_sensitivity.csv").pivot(index="specification",columns="feature",values="beta")
    names = {"full":"全部 16 项","no_calm":"去掉静风占比","no_speed":"去掉风速","no_vector":"去掉两项风矢量","no_NO2":"去掉二氧化氮","no_current_PM":"去掉当日对数浓度和日变化"}
    table(["有序模型设定","风速","静风占比","一氧化碳"],
          [[label,*[f"{v:+.3f}" if pd.notna(v) else "—" for v in effects.loc[key,["WSPM","calm_ratio","CO"]]]] for key,label in names.items()],
          "表 6a　保持训练样本与变量尺度一致的标准化斜率，横线表示已移除。",[2.5,.95,1.1,1.1],0)
    para("移除平均风速后，静风占比的斜率由负转正。移除当日对数浓度和日变化后，一氧化碳的斜率也改变方向。各模型调整的条件随之改变，不能据符号变化断言单一原因，也不宜把负系数解读为保护作用。")

    title("4.3 不同漏报代价下的取舍")
    para("按站点日计算，设误报代价为 1、漏报代价为 r，正确判断代价为 0。如果概率准确，发出预警的期望损失为 1−p，不预警为 rp。两者相等时得到阈值 1/(1+r)。实际计算使用完整精度，达到阈值即判为阳性 [7]。")
    table(["r","阈值","漏报","误报","召回率","精确率","代价降幅"],
        [[str(r.cost_ratio_FN_to_FP),f"{r.bayes_optimal_threshold:.4f}",str(r.FN),str(r.FP),f"{r.opt_recall:.2%}",f"{r.opt_precision:.2%}",f"{r.cost_reduction_pct:.2f}%"] for r in cost_df.itertuples()],
        "表 7　基于 GAM-Logit 原始概率的留出年结果，基准阈值为 0.50",[.4,.85,.75,.75,1,1,1.1],4)
    figure(10,"阈值变化下的召回率、精确率与加权代价")
    default = cost_df.iloc[0]
    para(f"r=5 时，漏报从 {default.FN:.0f} 降为 {r5.FN:.0f}，误报从 {default.FP:.0f} 升为 {r5.FP:.0f}，精确率由 {r5.default_05_precision:.2%} 降至 {r5.opt_precision:.2%}。总损失 5×漏报数+误报数从 {5*default.FN+default.FP:.0f} 降为 {5*r5.FN+r5.FP:.0f}。按值班日算，{r5.target_days:.0f} 个可评估日期中，至少一站报警的天数由 {default.alert_days:.0f} 天增至 {r5.alert_days:.0f} 天。")

    title("5. 次日浓度预报与系统应用")
    para(f"第一年为初始训练窗，第二年每季度向前扩窗一次，按四折合并 MAE 选模，前两年合计 {interval['n_fit']:,} 条重拟合。第三年 {interval['n_calibration']:,} 条样本外对数误差用于校准。模型、误差分布和分位点均在进入末年之前冻结。")
    table(["候选模型","验证 MAE","留出 R²","留出 RMSE","留出 MAE"],
        [[r["model"],f"{r['validation_MAE']:.2f}",f"{r['R2_orig']:.4f}",f"{r['RMSE_orig']:.2f}",f"{r['MAE_orig']:.2f}"] for r in s3["task_r2_nextday_forecast"]],
        "表 7a　次日浓度预报，误差单位为 μg/m³",[2.13,1.03,.84,1.12,1.08],next(i for i,r in enumerate(s3["task_r2_nextday_forecast"]) if r["selected"]))
    linear, ridge, tree = s3["task_r2_nextday_forecast"]
    para(f"三类模型使用相同输入。沿用当天浓度的 MAE 为 {interval['persistence_mae']:.2f} μg/m³。岭回归的验证 MAE 比 OLS 低 {linear['validation_MAE']-ridge['validation_MAE']:.2f}，留出年两者仅差约 {linear['MAE_orig']-ridge['MAE_orig']:.2f} μg/m³。")
    para("将第三年各条对数误差加到预测值上，还原到非负浓度。取样本均值作点预测，第 10 和 90 百分位作区间端点，落入各档的频率作预测概率。")
    groups = {"all":"全部","above150":"实际超过 150","spring":"春季","summer":"夏季","autumn":"秋季","winter":"冬季"}
    table(["目标日分组","站点日数","实测覆盖率","平均宽度"],
        [[label,str(coverage[k]["n"]),f"{coverage[k]['coverage']:.2%}",f"{coverage[k]['mean_width']:.2f}"] for k,label in groups.items()],
        "表 7b　留出年预测区间的实测表现，宽度单位为 μg/m³",[1.72,1.2,1.22,1.24],1)
    para(f"总体覆盖率为 {coverage['all']['coverage']:.2%}，实际重污染日仅 {coverage['above150']['coverage']:.2%}。所有样本共用一套历史误差分布，极端日的误差更容易落到区间外。")
    section("5.1 如何使用原型")
    para("值班人员先在预警页用 GAM-Logit 估计不同阈值的复核量，再在回放页查找具体站点日。回放页使用岭回归预测分布，同时给出浓度、区间和超标概率。")
    title("5.2 四个历史站点日的预报回放")
    cases = pd.read_csv(METRICS_DIR/"scenario_replay.csv")
    cn = st_stats.set_index("station").station_cn
    para("每项预设只依据输入日天气和浓度筛选，要求次日实测有效。按站点代码和输入日期依次排序，取首条记录。四种预设的首条记录恰好都在奥体中心。")
    table(["情景","站点","目标日","预测","实测","超标概率"],
          [[r.scenario,cn[r.station],r.target_date,f"{r.prediction:.2f}",f"{r.PM25_next:.2f}",f"{r.p3:.2%}"] for r in cases.itertuples()],
          "表 7c　预设回放。预测与实测均为目标日 PM2.5 日均浓度（μg/m³）。",[1.53,.9,1.18,.73,.74,.98])
    winter,wind = cases.iloc[0],cases.iloc[1]
    para(f"{cn[winter.station]}在 {winter.date} 测得 {winter.PM25:.2f} μg/m³。模型给出的次日超标概率为 {winter.p3:.2%}，超过 1/6，实际次日仅 {winter.PM25_next:.2f} μg/m³，形成一次误报。西北风案例的绝对误差为 {wind.abs_error:.2f} μg/m³。四个案例用于展示操作，整体性能仍以全体留出观测为准。")
    section("5.3 预警阈值和最可能档位")
    para("回放页用概率最大的档位标注浓度等级。预警决策只比较第四档概率和给定阈值。例如冬季案例中最可能的档位为 75 至 150 μg/m³，但更高一档的概率也足以触发模拟预警。因此，值班人员还要看重污染概率。")
    para("查看历史输入时可展开数据来源，核对前一日和前 3、7 日浓度。修改输入后，系统隐藏实测评分，因为改动后没有对应的真实结果。例如改动风速时，系统同步更新东西和南北风分量，其余污染物沿用所选日的值。")
    section("演示入口")
    para("项目视频展示了监测网、归一化、阈值调整和历史回放。离线播放请打开提交包中的 video/demo.mp4。")
    for label,url in [("查看项目代码和结果", PROJECT),("播放字幕演示视频", VIDEO)]:
        from docx.opc.constants import RELATIONSHIP_TYPE as RT
        link = OxmlElement("w:hyperlink")
        link.set(qn("r:id"),doc.part.relate_to(url,RT.HYPERLINK,is_external=True))
        p = doc.add_paragraph()
        run = p.add_run(label)
        set_run_font(run, size_pt=10.5, bold=True,color=TEAL)
        run.underline = True
        link.append(run._r)
        p._p.append(link)

    title("5.4 同一天，三种方法会作出相同判断吗？")
    choices = pd.read_csv(METRICS_DIR/"decision_comparison.csv").query("ratio == 5").set_index("model")
    logit, spline, dist = [choices.loc[k] for k in ("Logistic","GAM-Logit","Ridge")]
    para(f"在同样的 {s4['test_n']:,} 个站点日上，取代价比 5、阈值 1/6。两种逻辑回归直接估计超标概率，岭回归先预报浓度，再用校准年的误差分布计算超标概率。")
    table(["模型","漏报","误报","召回率","精确率","预警天数","损失"],
          [[key,f"{v.FN:.0f}",f"{v.FP:.0f}",f"{v.recall:.2%}",f"{v.precision:.2%}",f"{v.alert_days:.0f}",f"{v.loss:.0f}"] for key,v in choices.iterrows()],
          "表 7d　一次漏报计 5，一次误报计 1。预警天数按至少一站报警计算。",[1.30,.62,.62,.94,.94,.98,.75])
    para(f"与普通 Logistic 相比，GAM-Logit 少漏报 {logit.FN-spline.FN:.0f} 次，多误报 {spline.FP-logit.FP:.0f} 次，损失多 {spline.loss-logit.loss:.0f}。若优先减少漏报，可考虑 GAM-Logit。按本例的总损失比较，普通 Logistic 略低。")
    pairs = pd.read_csv(METRICS_DIR/"paired_holdout.csv")
    different = pairs[(pairs.probability>=1/6)!=(pairs.p_heavy>=1/6)].sort_values(["target_date","station"])
    first = different.iloc[0]
    para(f"岭回归和 GAM-Logit 有 {len(different)} 次判断不同。最早一例是 {first.target_date} 的{cn[first.station]}，两者分别给出 {first.p_heavy:.2%} 和 {first.probability:.2%}，实测 {first.PM25_next:.2f} μg/m³。可在离线回放中用“下一条分歧”逐例查看。")
    section("5.5 按季节和预报水平校准区间")
    intervals = pd.read_csv(METRICS_DIR/"interval_comparison.csv").set_index(["method","subset"])
    old = intervals.loc["pooled"]
    new = intervals.loc["stratified"]
    para("补充试验保留前两年拟合的岭回归。把第三年预测的对数浓度按三分位点分成三档，与目标日四季交叉为 12 组。各组用第三年误差的第 10 和 90 分位数构造区间，预报时只需知道目标月份和预测值。")
    table(["样本","原覆盖率","分组覆盖率","原宽度","分组宽度","原评分","分组评分"],
          [[label,f"{old.loc[key].coverage:.2%}",f"{new.loc[key].coverage:.2%}",f"{old.loc[key].width:.2f}",f"{new.loc[key].width:.2f}",f"{old.loc[key].score:.2f}",f"{new.loc[key].score:.2f}"] for key,label in [("all","全部"),("heavy","重污染"),("spring","春季"),("summer","夏季"),("autumn","秋季"),("winter","冬季")]],
          "表 7e　区间评分为宽度加上实测值到区间距离的 10 倍，越低越好。单位为 μg/m³。",[.79,.91,1.04,.82,.95,.82,.97])
    para(f"分组后，重污染日实测值超过区间上界的次数从 {old.loc['heavy'].above:.0f} 减至 {new.loc['heavy'].above:.0f}，但该组平均宽度增加 {new.loc['heavy'].width-old.loc['heavy'].width:.2f} μg/m³。春季覆盖率下降，整体评分有所改善。这是同一留出年上的后续分析，仍需用新年份验证。")

    title("6. 第 15 组分工与项目进度")
    para("日表按站点和日期连接。徐佳咏使用当日观测做气象分析，刘梓涵按目标日组织预报样本。唐独彪从两套结果表读取图表与回放数据，彭奕尊负责汇总和检查日期边界。")
    table(["姓名与学号","负责模块","任务与文件"],
          [[f"{n}\n{sid}",role,task+"\n"+files] for n,sid,role,task,files in TEAM],
          "表 8　组内分工",[1.03,1.37,3.92])
    section("从日表到站点回放")
    para("最初按输入日截断，2 月 29 日输入对应的 3 月 1 日标签进入了训练期。改按目标日切分后，跨年度的 12 条记录归入留出年。日均值另按有效小时筛选，处理记录见项目根目录《项目记录》。")
    table(["日期","版本","阶段结果"],
          [["12 月 28 日","8e56189","初版二分类测试表有 4,368 条记录，代价表含 6 档。"],
           ["12 月 28 日","e609dbd",f"目标日切分后保留 {s4['test_n']:,} 条。逐一计算 1 至 10 档代价。"],
           ["12 月 29 日","99fe261","逐季扩窗验证，导出四组站点回放并录制字幕演示。"],
           ["12 月 30 日","7272357",f"在 {s4['test_n']:,} 条记录上比较沿用当天浓度、OLS、岭回归和提升树。"],
           ["12 月 30 日","1366ace","固定 16 项输入比较四档模型，核对三种预警方法和两套区间。"]],
          "表 9　2026 年 12 月项目版本记录",[1.16,1.06,4.1])
    para("离线回放与原型共用站点日配对表。浏览器根据原始概率实时计数，测试程序按十档代价逐一核对误报、漏报、预警天数和加权损失。")

    title("7. 结论与改进方向")
    para(f"北京 12 站在最后一个观测年出现反弹，观测浓度同比增加 {year.pm25_obs_yoy:.2f} μg/m³。按相同历月的历史气象分布比较，天气项增加 {year.weather_yoy:.2f} μg/m³，约占这次增量的 {year.weather_yoy/year.pm25_obs_yoy:.0%}。分解结果还包含标准天气下的变化和模型残差。")
    section("7.1 值班人员要复核多少条预警")
    para(f"一次漏报按五次误报计，阈值从 0.5 降到 1/6 后，少漏报 {default.FN-r5.FN:.0f} 次，多误报 {r5.FP-default.FP:.0f} 次。站点预警总数从 {default.TP+default.FP:.0f} 条增加到 {r5.TP+r5.FP:.0f} 条，其中有 {r5.six_station_days:.0f} 天至少六站同时报警。安排值班时要同时考虑报警天数和同日多站复核量。")
    para("考虑一次区域污染过程可能同时影响多个站点，下一步可按同日相邻站点合并复核任务，记录每次处理的耗时，再用实际记录估计代价比。按站点日计算的加权损失只衡量给定代价下的决策取舍。")
    section("7.2 如何减少极端日的预报偏差")
    para(f"留出年中，实际重污染日的区间覆盖率只有 {coverage['above150']['coverage']:.2%}。回放中，冬季静稳后的浓度骤降和夏季降雨后的浓度回升都出现较大误差。按季节和预报水平分组后，重污染日覆盖率达到 {new.loc['heavy'].coverage:.2%}。春季还需检查不同年份的误差分布，尤其是浓度突升前后的风向变化。")
    para("目前只留出了一年，站点也集中在北京。后续可加入独立年份、边界层高度和区域输送指标，检验重污染转折日的误差。历史趋势分析还需配合排放清单和站点变迁记录，区分天气、排放和监测网络的影响 [2,10]。")
    section("7.3 AI 工具使用情况")
    para("项目使用 Codex 编写和调试分析脚本、交互页面与测试，整理文献和实验结果，并生成报告、幻灯片、讲稿及演示字幕。")

    title("8. 参考文献")
    refs = [
        "[1] Zhang, S., Guo, B., Dong, A., He, J., Xu, Z., & Chen, S. X. (2017). Cautionary tales on air-quality improvement in Beijing. Proceedings of the Royal Society A: Mathematical, Physical and Engineering Sciences, 473(2205), 20170457.",
        "[2] Liang, X., Zou, T., Guo, B., Li, S., Zhang, H., Zhang, S., Huang, H., & Chen, S. X. (2015). Assessing Beijing's PM2.5 pollution: severity, weather impact, APEC and winter heating. Proceedings of the Royal Society A, 471(2182), 20150257.",
        "[3] Grange, S. K., Carslaw, D. C., Lewis, A. C., Boleti, E., & Hueglin, C. (2018). Random forest meteorological normalisation models for Swiss PM10 trend analysis. Atmospheric Chemistry and Physics, 18(9), 6223–6239.",
        "[4] Wood, S. N. (2017). Generalized Additive Models: An Introduction with R (2nd ed.). Chapman and Hall/CRC.",
        "[5] Duan, N. (1983). Smearing estimate: A nonparametric retransformation method. Journal of the American Statistical Association (JASA), 78(383), 605–610.",
        "[6] Brant, R. (1990). Assessing proportionality in the proportional odds model for ordinal logistic regression. Biometrics, 46(4), 1171–1178.",
        "[7] Vickers, A. J., & Elkin, E. B. (2006). Decision curve analysis: a novel method for evaluating prediction models. Medical Decision Making, 26(6), 565–574.",
        "[8] 中华人民共和国环境保护部. (2012). 《环境空气质量标准》(GB 3095-2012) 与《环境空气质量指数（AQI）技术规定（试行）》(HJ 633-2012).",
        "[9] Chen, S. (2017). Beijing Multi-Site Air Quality [Dataset]. UCI Machine Learning Repository. https://doi.org/10.24432/C5RK5G",
        "[10] Qiu, M., Zigler, C., & Selin, N. E. (2022). Statistical and machine learning methods for evaluating trends in air quality under changing meteorological conditions. Atmospheric Chemistry and Physics, 22, 10551–10566. https://doi.org/10.5194/acp-22-10551-2022",
    ]
    for ref in refs:
        p = doc.add_paragraph()
        p.paragraph_format.line_spacing = 1.25
        p.paragraph_format.space_after = Pt(3.5)
        p.paragraph_format.left_indent = Cm(0.6)
        p.paragraph_format.first_line_indent = Cm(-0.6)
        r = p.add_run(ref)
        set_run_font(r, size_pt=9.2, color=DARK)

    docx_path = REPORT_DIR / "项目报告_北京空气质量时空混合建模与气象归一化归因预警系统.docx"
    doc.save(str(docx_path))
    print(f"Word report saved: {docx_path} ({docx_path.stat().st_size / 1024:.1f} KB)")

    executable = os.environ.get("SOFFICE") or shutil.which("soffice") or shutil.which("libreoffice")
    if not executable:
        paths = [Path(os.getenv("ProgramFiles", "C:/Program Files"))/"LibreOffice/program/soffice.exe",
                 Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")]
        executable = next((str(p) for p in paths if p.is_file()), None)
    if not executable:
        raise RuntimeError("导出 PDF 需要 LibreOffice，请安装或设置 SOFFICE 为可执行文件路径。")
    with tempfile.TemporaryDirectory() as tmp:
        profile = (Path(tmp).resolve()/"lo-profile").as_uri()
        subprocess.run([executable, f"-env:UserInstallation={profile}", "--headless",
                        "--convert-to", "pdf", "--outdir", tmp, str(docx_path)],
                       check=True, timeout=180)
        pdf = Path(tmp) / docx_path.with_suffix(".pdf").name
        if not pdf.is_file() or not pdf.stat().st_size:
            raise RuntimeError("本次运行未生成 PDF。")
        shutil.copyfile(pdf, REPORT_DIR/pdf.name)

if __name__ == "__main__":
    build_report()
