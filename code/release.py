"""从本次运行的汇总结果生成 README 数据区，校验并打包项目。"""
import csv
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
MET = ROOT/"outputs"/"metrics"
PACKAGE = ROOT/"北京空气质量时空混合建模与气象归一化归因预警系统_期末提交.zip"


def read_summary(prefix):
    path, = MET.glob(f"{prefix}_*.json")
    return json.loads(path.read_text(encoding="utf-8"))


def metrics_text():
    s1, s3, s4 = (read_summary(k) for k in ("01","03","04"))
    with (MET/"annual_weather_emission_decomposition.csv").open(encoding="utf-8-sig") as f:
        last = list(csv.DictReader(f))[-1]
    gam = next(r for r in s3["task_r1_attribution_models"] if r["model"].startswith("GAM"))
    forecast, = [r for r in s3["task_r2_nextday_forecast"] if r["selected"]]
    c = s3["forecast_interval"]["coverage_by_group"]
    cls = next(r for r in s4["binary_models"] if r["model"].startswith("GAM-Logit"))
    auc = s4["auc_comparison"]
    r = next(x for x in s4["cost_sensitive_table"] if x["cost_ratio_FN_to_FP"]==5)
    trend = s3["meteorological_normalisation_trends"]["gam_normalised"]
    w = s4["parallel_wald"]
    lo, hi = next(b["percentile_95"] for b in trend["sensitivity"] if b["block_days"]==30)
    return f"""共 {s1['total_daily_rows']:,} 个站点日，其中 {s1['valid_target_days']:,} 个满足日均要求。次日分类训练 {s4['train_n']:,} 条，留出年评分 {s4['test_n']:,} 条。

| 任务 | 结果 | 解读 |
|---|---|---|
| 同日 GAM | 原尺度 R² {gam['R2_orig']:.4f}，MAE {gam['MAE_orig']:.2f} µg/m³ | 使用同日气象 |
| 次日 {forecast['model']} | MAE {forecast['MAE_orig']:.2f} µg/m³ | 第 10–90 分位区间实测覆盖 {c['all']['coverage']:.2%}，实际重污染日仅 {c['above150']['coverage']:.2%} |
| 次日超过 150 µg/m³ | GAM-Logit ROC-AUC {cls['ROC_AUC']:.4f}，AP {cls['PR_AUC']:.4f} | 对普通 Logistic 的 AUC 差为 {auc['difference']:+.5f}，按 7 日配对重抽的 95% 区间 [{auc['interval'][0]:+.4f}, {auc['interval'][1]:+.4f}] |
| 代价比 r=5 | 召回率 {r['default_05_recall']:.2%} → {r['opt_recall']:.2%}，精确率 {r['default_05_precision']:.2%} → {r['opt_precision']:.2%} | 漏报 {r['FN']}，误报 {r['FP']}，相对阈值 0.5 的加权代价降幅 {r['cost_reduction_pct']:.2f}% |
| 浓度四档 | 联合 Wald {w['wald']:.2f}，自由度 {w['df']} | 多重校正后 {w['n_adjusted']}/{w['features']} 项有斜率差异 |
| 全年气候基准 | GAM 年斜率 {trend['slope']:+.2f} µg/m³ | 固定设计、30 日分块重拟合的 95% 经验区间 [{lo:+.2f}, {hi:+.2f}] |

末年**同比**观测变化为 {float(last['pm25_obs_yoy']):+.3f} µg/m³，分为同月标准天气下预测变化 {float(last['pm25_gam_seasonal_norm_yoy']):+.3f}、模型天气项 {float(last['weather_yoy']):+.3f} 和未解释残差 {float(last['unexplained_yoy']):+.3f} µg/m³。"""


def update_readme():
    path = ROOT/"README.md"
    first, middle = path.read_text(encoding="utf-8").split("<!-- metrics:start -->")
    _, last = middle.split("<!-- metrics:end -->")
    path.write_text(first+"<!-- metrics:start -->\n"+metrics_text()+"\n<!-- metrics:end -->"+last,encoding="utf-8")


def verify_materials():
    """在打包前核对 Office 文档中的预测数据和幻灯片数量。"""
    from docx import Document
    from pptx import Presentation
    doc, = (ROOT/"report").glob("项目报告*.docx")
    slides, = (ROOT/"ppt").glob("答辩PPT*.pptx")
    deck = Presentation(str(slides))
    report = Document(str(doc))
    if len(deck.slides) != 16 or len(report.inline_shapes) != 10:
        raise ValueError("答辩稿页数或报告插图数有误")
    if not doc.with_suffix(".pdf").read_bytes().startswith(b"%PDF"):
        raise ValueError("报告未正确导出为 PDF")
    source = read_summary("03")
    selected, = [m for m in source["task_r2_nextday_forecast"] if m["selected"]]
    coverage = source["forecast_interval"]["coverage_by_group"]
    keys = [f"{selected['MAE_orig']:.2f}",f"{coverage['all']['coverage']:.2%}",
            f"{coverage['above150']['coverage']:.2%}",f"{read_summary('04')['parallel_wald']['wald']:.2f}"]
    for path in [doc, slides]:
        with ZipFile(path) as z:
            body = " ".join(z.read(k).decode("utf-8") for k in z.namelist()
                            if k=="word/document.xml" or (k.startswith("ppt/slides/slide") and k.endswith(".xml")))
            if not all(v in body for v in keys):
                raise ValueError(f"关键数字与实验结果不一致: {path.name}")
    if metrics_text() not in (ROOT/"README.md").read_text(encoding="utf-8"):
        raise ValueError("请先刷新 README 的指标部分")


def package():
    verify_materials()
    paths = [ROOT/file for file in ["README.md","requirements.txt","LICENSE","AGENT_GUIDE.md",
                                   ".gitignore",".streamlit/config.toml"]]
    for pattern in ["code/*.py","tests/*.py","data/*.csv","data/*.md","outputs/figures/fig*.png",
                    "outputs/models/*.joblib","outputs/metrics/*.csv","outputs/metrics/*.json"]:
        paths.extend(sorted(ROOT.glob(pattern)))
    for pattern in ["report/项目报告*.docx","report/项目报告*.pdf","ppt/答辩PPT*.pptx"]:
        doc, = ROOT.glob(pattern)
        paths.append(doc)
    tmp = PACKAGE.with_suffix(".zip.tmp")
    with ZipFile(tmp,"w",compression=ZIP_DEFLATED,compresslevel=6) as archive:
        for path in paths:
            archive.write(path,path.relative_to(ROOT).as_posix())
    with ZipFile(tmp) as archive:
        if archive.testzip() or len(archive.namelist())!=len(paths):
            raise RuntimeError("ZIP integrity check failed")
        for path in paths:
            if archive.read(path.relative_to(ROOT).as_posix())!=path.read_bytes():
                raise RuntimeError(f"ZIP mismatch: {path.name}")
    tmp.replace(PACKAGE)
    print(f"Verified {len(paths)} files in {PACKAGE.name}")
