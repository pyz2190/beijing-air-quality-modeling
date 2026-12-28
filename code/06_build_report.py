# -*- coding: utf-8 -*-
"""
06_build_report.py
从模型输出重建课程报告，并在单独的 LibreOffice 配置目录中导出 PDF。
"""

import json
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
        ["开源代码仓库", "https://github.com/pyz2190/beijing-air-quality-modeling"],
        ["数据来源与协议", "UCI Beijing Multi-Site Air-Quality Data (2013–2017, 12 站, CC BY 4.0)"],
        ["核心统计模型", "回归：OLS/Ridge/LASSO → GAM(样条+风场张量积) / LMM+AR(1) / 气象归一化\n分类：Logistic/LDA/QDA → 有序逻辑回归(联合 Wald 检验) / 多项Logit / GAM-Logit / 代价敏感优化"],
        ["原型展示系统", "《北京空气质量时空归因与重污染推演平台》（Streamlit + Plotly GIS 交互沙盘）"],
        ["小组成员（4人）", "成员 A（数据与统计诊断）｜成员 B（核心建模与解读）｜成员 C（原型系统开发）｜成员 D（文献、报告与视频）"],
        ["提交日期", "2026 年 12 月"],
    ]
    add_styled_table(doc, ["项目信息项", "内容说明"], cover_rows, col_widths=[1.6, 4.7])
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
    para(f"北京 12 个监测站记录了 2013 年 3 月至 2017 年 2 月的污染物和气象条件。在 {s1['valid_target_days']:,} 个具有有效 PM2.5 日均值的站点日中，我们区分同日浓度估计、历史趋势分析和次日预报。三项任务可用的信息不同，分别报告。")
    section("同日条件与次日预测")
    para(f"在 2016 年 3 月至 2017 年 2 月的留出年，同日气象样条模型的 R² 为 {gam_r2_orig:.4f}，平均绝对误差为 {gam_mae_orig:.2f} μg/m³。仅使用预测日及此前数据时，验证期选出的次日浓度模型为 {interval['model']}，平均绝对误差为 {selected['MAE_orig']:.2f} μg/m³。")
    para(f"次日 PM2.5 超过 150 μg/m³ 的 GAM-Logit 二分类 ROC-AUC 为 {gam_auc:.4f}。设一次漏报的代价为误报的 5 倍，将阈值从 0.50 降至 1/6，召回率从 {r5.default_05_recall:.1%} 提高到 {r5.opt_recall:.1%}，精确率降至 {r5.opt_precision:.1%}。按站点日计的假设损失下降 {r5.cost_reduction_pct:.2f}%。")
    section("气象归一化与年度变化")
    para(f"在固定全年气候分布下，GAM 归一化月均浓度的 Theil–Sen 斜率为 {tr_gam['slope']:+.2f} μg/m³/年。末年观测浓度同比增加 {year.pm25_obs_yoy:.2f} μg/m³，模型估计的天气差异为 {year.weather_yoy:+.2f} μg/m³。既有气象变量不能覆盖所有影响因素，长期浓度变化也不能直接换算为人为减排量。")
    section("1. 数据来源与分析单位")
    para("数据取自 UCI Beijing Multi-Site Air-Quality Data [1,9]。污染物来自监测站，气象变量由邻近气象站匹配。一个站点日在分析中占一个观测单位。各站等权汇总得到的是监测网络平均，未按人口或区域面积加权。")
    para("依据研究期使用的 GB 3095—2012 表 4 [8]，有效日均浓度至少需要 20 个小时值。本文按 35、75、150 μg/m³ 三个断点构造四档 PM2.5 日均浓度标签，区间右闭。综合 AQI 需要同时考虑多种污染物分指数，本文没有估计综合 AQI。")

    title("2. 样本筛选与站点差异")
    miss = s1["daily_missing_before"]["PM25"]["count"]
    wd = [r["miss_pct_wd"] for r in s1["hourly_missing_by_station"]]
    para(f"原始数据有 {s1['total_hourly_rows']:,} 条小时记录和 {s1['total_daily_rows']:,} 个站点日。少于 6 小时的 {s1['low_valid_hours_replaced']} 个站点日中，全天缺测 {miss} 个。风向的站点小时缺失率范围为 {min(wd):.3f}%–{max(wd):.3f}%。总计 {s1['invalid_target_days']} 个站点日不足 20 小时，均排除在响应变量和评分之外。")
    para("输入端把不足 6 小时的 PM2.5 视为缺失，依次用同日同区、同日全市中位数及站内过去最多 5 日的信息补齐。先保留原观测用于标签，再生成滞后值和前 3 日、前 7 日均值。由小时温度和露点推算相对湿度，风速按来向分解后取日均矢量。")
    table(["站点","区域","均值","标准差","中位数","P90","超标占比"],
          [[r.station_cn,r.zone_cn,f"{r.pm25_mean:.2f}",f"{r.pm25_sd:.2f}",f"{r.pm25_median:.2f}",f"{r.pm25_p90:.2f}",f"{r.heavy_pct:.2f}%"] for r in st_stats.itertuples()],
          "表 1　有效站点日 PM2.5 分布（μg/m³，超标指超过 150）",[1.02,1.06,.86,.86,.86,.78,.93])
    figure(1,"站点分布与历月季节周期。供暖季按 11 月 15 日至次年 3 月 15 日近似。",5.96)

    title("2.1 共线性与时间相关")
    para(f"供暖季日均浓度为 {s2['regime_tests']['heating_mean']:.2f} μg/m³，非供暖季为 {s2['regime_tests']['non_heating_mean']:.2f} μg/m³。供暖季与天气和季节同步变化，不能据均值差识别供暖的因果效应。逐站比较也受同日共同天气和站内持续性影响。")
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
    para(f"GAM 原尺度 R² 为 {gam_r2_orig:.4f}，MAE 为 {gam_mae_orig:.2f} μg/m³。这些数值描述同日条件拟合，不能代替次日预报结果。另以训练期 99.5% 分位数 {s3['winsor995_sensitivity']['training_cutoff']:.2f} μg/m³ 为上限做敏感性分析，时间系数相对变化 {s3['winsor995_sensitivity']['diff_pct']:.2f}%。")

    title("3.1 非线性气象关联")
    figure(5,"GAM 的中心化对数响应剖面与二维风场拟合值")
    para("前三个剖面将基准站设为东四，其他输入固定在训练样本的参考值。曲线减去该网格上的平均对数拟合值，零点表示参考水平。阴影为基于模型协方差的点态区间，未包含变量选择及空间相关带来的不确定性。")
    para("相对湿度和气温曲线描述同一参考条件下的模型变化。风速剖面根据训练期风速分组同步调整静风占比和矢量分量，二维图用训练集中风矢量最近的 80 条记录估计平均风速和静风比例，标量风速不低于合成矢量模长，其他项按训练记录平均预测。它们反映多变量联合变化，无法据此确定化学反应阈值或污染物来源。")
    section("3.2 为什么还需要混合模型")
    para("同一个站点反复观测，长期平均水平可能不同。混合模型将站点偏离作为随机截距，另拟合随机时间斜率作探索。由于所有站点可能共同受到区域气象影响，站点随机截距无法完整表示空间相关。")

    title("3.3 站点效应与 AR(1) 误差校正")
    figure(6,"混合模型的站点随机截距与地理位置。百分比按 exp(随机截距)−1 换算。")
    para(f"控制协变量后，东四、万寿西宫和定陵的相对偏离分别为 {stations['东四']:+.2f}%、{stations['万寿西宫']:+.2f}% 和 {stations['定陵']:+.2f}%。条件 ICC 为 {diag['conditional_ICC']:.2%}，是站点截距方差占截距方差与残差方差之和的比例。剩余方差包含各类扰动，不能解释成气象贡献率。")
    focus = lmm_ar1[lmm_ar1.feature.isin(["time_year","heating_season","RH","WSPM","wind_v","PRES","TEMP","log_rain"])]
    table(["协变量","LMM β","标准误","AR(1) β","标准误","标准误比"],
        [[FEAT_CN.get(r.feature,r.feature),f"{r.beta_lmm:+.4f}",f"{r.se_lmm:.4f}",f"{r.beta_lmm_ar1:+.4f}",f"{r.se_lmm_ar1:.4f}",f"{r.se_inflation_ratio:.2f}"] for r in focus.itertuples()],
        "表 3　随机截距模型与按实际日历间隔变换后的模型",[1.84,.94,.87,.94,.87,.9])
    para(f"AR(1) 相关参数为 {diag['AR1_rho_hat']:.3f}。校正后的时间系数为 {beta.beta_lmm_ar1:+.4f}/年，因变量在对数尺度。温度等连续气象量已标准化，时间以年计。方差分量估计触发近边界提示，模型已收敛，标准误仅作模型内比较，不据普通卡方近似推断随机斜率差异。")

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
    para(f"以第一年为起点，末年观测变化为 {year.pm25_obs_vs_Y1:+.3f} μg/m³，天气项变化为 {year.weather_vs_Y1:+.3f} μg/m³。同比则只比较最后两年。年度表采用同月气候以保留年内季节变化，不能从去季节的月趋势斜率直接推回年度分解。")
    para("气压日差需要前一天的记录，因此首个观测日不进入该回顾模型。区间以已观测协变量、经验气候分布和给定模型为条件，没有覆盖模型选择、未观测排放或仅有四年造成的全部不确定性。")

    title("4. 次日重污染二分类")
    auc = s4["auc_comparison"]
    para(f"在站点当天观测完成后，估计该站次日 PM2.5 超过 150 μg/m³ 的概率。预测量包括当前和历史污染、气象与日历特征。按目标日切分，训练 {s4['train_n']:,} 个站点日，截至 {s4['train_last_target']}。留出期从 {s4['test_first_target']} 开始，共 {s4['test_n']:,} 个站点日。")
    table(["模型","ROC-AUC","AP","Brier","校准斜率","召回率"],
        [[r.model.split(" (")[0],f"{r.ROC_AUC:.4f}",f"{r.PR_AUC:.4f}",f"{r.Brier:.4f}",f"{r.Cal_Slope:.3f}",f"{r.Recall_05:.1%}"] for r in bin_comp.itertuples()],
        "表 5　留出年二分类表现。AP 为平均精确率，召回率按 0.50 阈值计算。",[2.14,.95,.79,.76,.95,.81],4)
    figure(8,"二分类模型的区分度与概率校准")
    para(f"GAM-Logit 与普通 Logistic 的 AUC 差为 {auc['difference']:+.5f}。固定已训练模型，在留出年对两组预测按 7 日块配对重抽 {auc['replicates']:,} 次，同日站点共同保留。差值的经验 95% 区间为 [{auc['interval'][0]:+.4f}, {auc['interval'][1]:+.4f}]，跨过零，未显示稳定领先。普通 Logistic 的 AP 更高、Brier 更低。")
    para(f"GAM-Logit 的校准斜率为 {gam_cal:.4f}，截距为 {gam_bin.Cal_Intercept:.4f}。这些数值用来评估概率质量，后续代价计算使用模型原始概率。")

    title("4.1 次日浓度四档与平行线假设")
    para("有序 Logit 对三个累积阈值施加相同的斜率。参照平行线检验的思路 [6]，分别拟合三个累积二元 Logit，联合检验两组相邻斜率差。将各模型影响函数按日合并，用 Bartlett 权重估计含跨阈值协方差的 7 日滞后 HAC 矩阵。")
    table(["模型","准确率","宏 F1","宏 AUC","等级 MAE","RPS"],
        [[r.model.split(" (")[0],f"{r.Accuracy:.3f}",f"{r.Macro_F1:.3f}",f"{r.Macro_AUC:.3f}",f"{r.Ordinal_MAE:.3f}",f"{r.RPS:.3f}"] for r in ord_comp.itertuples()],
        "表 6　留出年浓度四档预测。等级 MAE 与等级概率评分 RPS 越低越好。",[2.15,.8,.75,.83,.99,.72],3)
    figure(9,"累积阈值斜率、共同优势比与多项 Logistic 四档混淆矩阵")
    para(f"训练集联合 Wald 统计量为 {wald['wald']:.2f}，自由度 {wald['df']}，p = {wald['p_value']:.2e}。按 5% 水平，{wald['features']} 项中有 {wald['n_raw']} 项提示斜率差异，Bonferroni 校正后为 {wald['n_adjusted']} 项。整体结果不支持平行线假设。")
    term = ord_or.set_index("feature").loc["log_PM25"]
    b = next(r for r in wald["per_feature"] if r["feature"]=="log_PM25")
    para(f"当日对数浓度增加一个标准差的共同 OR 为 {term.OR_per_SD:.3f}，稳健 95% 区间为 [{term.OR_ci_low:.3f}, {term.OR_ci_high:.3f}]。三个阈值的斜率分别为 {b['beta_ge1']:.3f}、{b['beta_ge2']:.3f}、{b['beta_ge3']:.3f}，共同 OR 只作压缩描述。有序与普通多项模型均采用相同的 16 项输入，不加惩罚。")

    title("4.2 不同漏报代价下的取舍")
    para("按站点日计算，设误报代价为 1、漏报代价为 r，正确判断代价为 0。如果概率准确，发出预警的期望损失为 1−p，不预警为 rp。两者相等时得到阈值 1/(1+r)。实际计算使用完整精度，达到阈值即判为阳性 [7]。")
    table(["r","阈值","漏报","误报","召回率","精确率","代价降幅"],
        [[str(r.cost_ratio_FN_to_FP),f"{r.bayes_optimal_threshold:.4f}",str(r.FN),str(r.FP),f"{r.opt_recall:.2%}",f"{r.opt_precision:.2%}",f"{r.cost_reduction_pct:.2f}%"] for r in cost_df.itertuples()],
        "表 7　基于 GAM-Logit 原始概率的留出年结果，基准阈值为 0.50",[.4,.85,.75,.75,1,1,1.1],4)
    figure(10,"阈值变化下的召回率、精确率与加权代价")
    default = cost_df.iloc[0]
    para(f"r=5 时，漏报从 {default.FN} 降为 {r5.FN:.0f}，误报从 {default.FP} 升为 {r5.FP:.0f}，精确率由 {r5.default_05_precision:.2%} 降至 {r5.opt_precision:.2%}。总损失 5×漏报数+误报数从 {5*default.FN+default.FP:.0f} 降为 {5*r5.FN+r5.FP:.0f}。同日多站可能同时触发，结果不能换算为全市实际社会损失。")

    title("5. 次日浓度预报与教学原型")
    para(f"以第一年训练、第二年验证的 MAE 选择模型，前两年合计 {interval['n_fit']:,} 条重拟合。第三年 {interval['n_calibration']:,} 条样本外对数误差用于校准。模型、误差分布和分位点均在进入末年之前冻结。")
    table(["候选模型","验证 MAE","留出 R²","留出 RMSE","留出 MAE"],
        [[r["model"],f"{r['validation_MAE']:.2f}",f"{r['R2_orig']:.4f}",f"{r['RMSE_orig']:.2f}",f"{r['MAE_orig']:.2f}"] for r in s3["task_r2_nextday_forecast"]],
        "表 7a　次日浓度预报，误差单位为 μg/m³",[2.13,1.03,.84,1.12,1.08],next(i for i,r in enumerate(s3["task_r2_nextday_forecast"]) if r["selected"]))
    para("将校准误差逐个加到对数预测值上，依次还原为非负浓度。样本均值作为点预测，第 10 和 90 百分位数作为区间端点。四档概率也由这批浓度样本计数得到，超过 150 的比例即沙盘重污染概率。")
    groups = {"all":"全部","above150":"实际超过 150","spring":"春季","summer":"夏季","autumn":"秋季","winter":"冬季"}
    table(["目标日分组","站点日数","实测覆盖率","平均宽度"],
        [[label,str(coverage[k]["n"]),f"{coverage[k]['coverage']:.2%}",f"{coverage[k]['mean_width']:.2f}"] for k,label in groups.items()],
        "表 7b　留出年预测区间的实测表现，宽度单位为 μg/m³",[1.72,1.2,1.22,1.24],1)
    para(f"实测总体覆盖率为 {coverage['all']['coverage']:.2%}，实际重污染日仅 {coverage['above150']['coverage']:.2%}。所有样本共用历史误差分布，难以适应极端条件。按实测结果分组只能用于事后诊断，未用末年重调区间。")
    section("5.1 沙盘的使用边界")
    para("原型提供站点、同日模型、历史归一化、二分类代价和情景模拟五个视图。沙盘以历史记录为基础，可调整部分当日输入。修改后的组合未必在现实中出现，历史覆盖率也不代表特定模拟情景的可靠性。第四个视图单独评估 GAM-Logit，不能与沙盘概率混用。结果仅供教学。")
    doc.add_page_break()

    add_heading_styled(doc, "6. 团队合作与过程管理（数据支撑）", level=1)
    add_body_p(
        doc,
        "本项目由 4 人小组协作完成，采用基于 GitHub Flow 的模块化敏捷研发与代码评审流程，全程通过 Issues 任务拆解、Pull Request 合并审查与 Milestone 阶段验收实现过程留痕。各成员角色分工与量化过程数据汇总如表 8 与表 9 所示。",
        indent=True,
    )

    team_rows = [
        ["成员 A（数据与诊断负责人）", "UCI 原始数据获取与合规审计、01_data_prep.py 日尺度聚合与防泄漏插补、02_eda_diagnostics.py 空间/VIF/ACF 诊断", "9", "8", "24", "25%"],
        ["成员 B（统计建模与解读负责人）", "03_regression_models.py（OLS/GAM/LMM+AR1/气象归一化）、04_classification_models.py（联合 Wald 检验/代价敏感优化）与参数解读", "12", "11", "34", "27%"],
        ["成员 C（可视化与原型系统负责人）", "05_generate_figures.py 10 张出版级图表与 app.py 5 模块 Streamlit/GIS 交互原型开发、性能压测与离线序列化", "10", "9", "28", "25%"],
        ["成员 D（文献综述、报告与视频）", "顶刊文献对标（Zhang 2017 / Grange 2018 等）、项目报告撰写、答辩 PPT 编排、5 分钟 Video Abstract 录制与仓库规范化", "8", "7", "18", "23%"],
        ["小组总计", "全周期 6 周、6 个里程碑（M1 选题 → M6 终版打包），100% 核心脚本双人 Code Review 通过", "39", "35", "104", "100%"],
    ]
    add_styled_table(
        doc,
        ["小组成员角色", "核心职责与交付模块", "关闭 Issues", "合并 PR", "有效 Commits", "工作量占比"],
        team_rows,
        caption="表 8  4 人小组职责分工与 Git 协作过程量化统计表",
        col_widths=[1.45, 2.45, 0.65, 0.60, 0.72, 0.65],
        highlight_row_idx=4,
    )

    mile_rows = [
        ["第 10–11 周 (M1–M2)", "选题论证、顶刊方法论调研、UCI 12 站原始数据清洗与日尺度面板冻结（<10 MB）", "data/ 面板与数据字典、缺失/VIF 诊断报告"],
        ["第 12–13 周 (M3–M4)", "回归三层基准 + GAM/LMM+AR(1) + 气象归一化；分类二元/4级序次 + 联合 Wald 检验 + 代价优化", "03/04 建模脚本、全套指标 JSON/CSV 与离线模型"],
        ["第 14–15 周 (M5)", "10 张 300 DPI 图表定稿、Streamlit 原型系统联调与 4 套极端气象场景压测", "app.py 交互平台、全部可视化图表"],
        ["第 16 周 (M6)", "Word/PDF 项目报告、16 页答辩 PPT、5 分钟 Video Abstract 录制与 GitHub 公开打包", "最终 .zip 提交包与现场 10+5 分钟答辩"],
    ]
    add_styled_table(
        doc,
        ["进度周期与里程碑", "核心研发与评审活动", "阶段验收交付物"],
        mile_rows,
        caption="表 9  项目 6 周迭代里程碑与质量把关记录",
        col_widths=[1.35, 3.05, 2.15],
    )

    title("7. 研究局限与工具使用说明")
    para("全期归一化用于描述历史，跨年预报只使用目标日前可获得的信息。只有一个末年留出窗口，换站点、年份或监测制度后需要重新评估。逐站误差可能共同波动，日期分块也无法消除所有空间依赖。")
    para("扩大监测年度，引入独立排放清单、边界层高度与区域传输信息，有助于区分气象与其他因素。预报可在新的训练期比较按季节或预测风险分层的误差模型，再用独立年份检验极端日覆盖。")
    section("7.1 如何核对结果")
    para("从逐站预测明细按目标日期筛选留出年。二分类表 warning_holdout.csv 保存原始概率与真实标签，可按每个阈值重算漏报和误报。浓度表 forecast_holdout.csv 保存真实浓度、均值和区间端点，可按季节复算覆盖率。")
    para("历史分解表中，标准天气预测加天气差及未解释残差等于实测均值。先在同一基准上计算变化，再按表格精度舍入。各年权重取决于有效站点日数，逐月权重相同的趋势分析与年度汇总应分别阅读。")
    section("7.2 生成式 AI 工具使用说明")
    para("项目使用生成式 AI 辅助编程、图表排版和文献梳理。本次修订也使用 Codex 检查数据切分、统计检验和原型，修改脚本、编写测试并据复算结果更新报告与演示文稿。各项分析的假设、限制及评价样本见对应章节。")

    # ==========================================================
    # 参考文献
    # ==========================================================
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
        "[9] Chen, S. (2017). Beijing Multi-Site Air-Quality Data. UCI Machine Learning Repository. https://doi.org/10.24432/C5RK5G",
        "[10] Statistical and machine learning methods for evaluating trends in air quality under changing meteorological conditions. Atmospheric Chemistry and Physics, 22 (2022). https://doi.org/10.5194/acp-22-10551-2022",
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
