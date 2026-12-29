"""从本次运行的汇总结果生成 README 数据区，校验并打包项目。"""
import csv
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from team import GROUP, TEAM, PROJECT, VIDEO

ROOT = Path(__file__).resolve().parents[1]
MET = ROOT/"outputs"/"metrics"
PACKAGE = ROOT/"第15组_北京空气质量_期末提交.zip"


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
    logistic = next(r for r in s4["binary_models"] if r["model"].startswith("二元 Logistic"))
    with (MET/"gam_basis_sensitivity.csv").open(encoding="utf-8-sig") as f:
        slopes = {r["basis"]: float(r["annual_slope"]) for r in csv.DictReader(f)}
    auc = s4["auc_comparison"]
    r = next(x for x in s4["cost_sensitive_table"] if x["cost_ratio_FN_to_FP"]==5)
    trend = s3["meteorological_normalisation_trends"]["gam_normalised"]
    w = s4["parallel_wald"]
    lo, hi = next(b["percentile_95"] for b in trend["sensitivity"] if b["block_days"]==30)
    with (MET/"interval_comparison.csv").open(encoding="utf-8-sig") as f:
        intervals = {(r["method"],r["subset"]): r for r in csv.DictReader(f)}
    with (MET/"decision_comparison.csv").open(encoding="utf-8-sig") as f:
        policies = {r["model"]:r for r in csv.DictReader(f) if r["ratio"]=="5"}
    return f"""共 {s1['total_daily_rows']:,} 个站点日，其中 {s1['valid_target_days']:,} 个满足日均要求。次日分类训练 {s4['train_n']:,} 条，留出年评分 {s4['test_n']:,} 条。

| 任务 | 结果 | 解读 |
|---|---|---|
| 同日 GAM | 原尺度 R² {gam['R2_orig']:.4f}，MAE {gam['MAE_orig']:.2f} µg/m³ | 使用同日气象 |
| 次日 {forecast['model']} | MAE {forecast['MAE_orig']:.2f} µg/m³ | 第 10–90 分位区间实测覆盖 {c['all']['coverage']:.2%}，实际重污染日仅 {c['above150']['coverage']:.2%} |
| 次日超过 150 µg/m³ | GAM-Logit ROC-AUC {cls['ROC_AUC']:.4f}，AP {cls['PR_AUC']:.4f} | 对普通 Logistic 的 AUC 差为 {auc['difference']:+.5f}，按 7 日配对重抽的 95% 区间 [{auc['interval'][0]:+.4f}, {auc['interval'][1]:+.4f}] |
| 代价比 r=5 | 召回率 {r['default_05_recall']:.2%} → {r['opt_recall']:.2%}，精确率 {r['default_05_precision']:.2%} → {r['opt_precision']:.2%} | 漏报 {r['FN']}，误报 {r['FP']}，相对阈值 0.5 的加权代价降幅 {r['cost_reduction_pct']:.2f}% |
| 浓度四档 | 联合 Wald {w['wald']:.2f}，自由度 {w['df']} | 多重校正后 {w['n_adjusted']}/{w['features']} 项有斜率差异 |
| 全年气候基准 | GAM 年斜率 {trend['slope']:+.2f} µg/m³ | 固定设计、30 日分块重拟合的 95% 经验区间 [{lo:+.2f}, {hi:+.2f}] |

以 0.50 为起点，将阈值调至 1/6，至少一站触发预警的天数从 {s4['cost_sensitive_table'][0]['alert_days']} 天增至 {r['alert_days']} 天。共 {r['target_days']} 天有可评估的观测，其中 {r['six_station_days']} 天至少六站同时报警。[按代价比查看复核量](outputs/metrics/cost_sensitive_thresholds.csv)。

同样在 r=5 时，[普通 Logistic、GAM-Logit、岭回归的加权损失](outputs/metrics/decision_comparison.csv)分别为 {policies['Logistic']['loss']}、{policies['GAM-Logit']['loss']}、{policies['Ridge']['loss']}。按目标日和站点逐条核对，岭回归与 GAM-Logit 有 {policies['Ridge']['disagree_gam']} 次判断不同。

[分组区间试验](outputs/metrics/interval_comparison.csv)按目标季节和预报水平校准。重污染日覆盖率从 {c['above150']['coverage']:.2%} 提至 {float(intervals['stratified','heavy']['coverage']):.2%}，春季却从 {c['spring']['coverage']:.2%} 降至 {float(intervals['stratified','spring']['coverage']):.2%}。这一比较用的是同一个留出年。历史回放以原区间为主，并列出分组结果供对照。

普通 Logistic 的 AP 为 {logistic['PR_AUC']:.4f}，Brier 分数为 {logistic['Brier']:.4f}，GAM-Logit 对应为 {cls['PR_AUC']:.4f} 和 {cls['Brier']:.4f}。前者在这两项上表现更好。ROC-AUC 差值区间包含 0，无法据此判定扩展模型整体更优。

时间样条取 {'、'.join(slopes)} 个基函数时，年斜率依次为 {'、'.join(f'{s:+.2f}' for s in slopes.values())} µg/m³。不同设定下的[剩余季节波动与年度分解](outputs/metrics/gam_basis_sensitivity.csv)有明显差异。

次日预报采用同一套输入、四折验证和独立校准期。[逐条比较](outputs/metrics/forecast_comparison.csv)中，直接沿用当日浓度的 MAE 为 {s3['forecast_interval']['persistence_mae']:.2f}，普通最小二乘为 {s3['task_r2_nextday_forecast'][0]['MAE_orig']:.2f}，岭回归为 {s3['task_r2_nextday_forecast'][1]['MAE_orig']:.2f} µg/m³。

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
    if len(deck.slides) != 17 or len(report.inline_shapes) != 10:
        raise ValueError("答辩稿页数或报告插图数有误")
    from offline import OUTPUT, payload
    embedded = OUTPUT.read_text(encoding="utf8").split('id="payload">',1)[1].split("</script>",1)[0]
    if json.loads(embedded) != payload():
        raise ValueError("离线演示与配对数据不一致")
    if not doc.with_suffix(".pdf").read_bytes().startswith(b"%PDF"):
        raise ValueError("报告未正确导出为 PDF")
    source = read_summary("03")
    selected, = [m for m in source["task_r2_nextday_forecast"] if m["selected"]]
    coverage = source["forecast_interval"]["coverage_by_group"]
    keys = [f"{selected['MAE_orig']:.2f}",f"{coverage['all']['coverage']:.2%}",
            f"{coverage['above150']['coverage']:.2%}",f"{read_summary('04')['parallel_wald']['wald']:.2f}"]
    keys.extend([GROUP] + [v for name, sid, *_ in TEAM for v in (name, sid)])
    if any(not s.has_notes_slide or not s.notes_slide.notes_text_frame.text.strip() for s in deck.slides):
        raise ValueError("缺少逐页答辩备注")
    script = (ROOT/"ppt/四人答辩讲稿.md").read_text(encoding="utf8")
    captions = (ROOT/"video/demo.srt").read_text(encoding="utf8")
    if any(name not in script or sid not in script for name, sid, *_ in TEAM):
        raise ValueError("讲稿中的成员信息不完整")
    with (MET/"scenario_replay.csv").open(encoding="utf-8-sig") as f:
        replay = list(csv.DictReader(f))
    if not all(k in captions for k in keys[:3]) or any(
        f"{float(row[k]):.2f}" not in captions for row in replay for k in ("prediction", "PM25_next")
    ):
        raise ValueError("字幕与当前模型不一致，请重新录制演示")
    with (ROOT/"video/demo.mp4").open("rb") as f:
        if f.read(8)[4:] != b"ftyp":
            raise ValueError("缺少可识别的 MP4 视频")
    with (MET/"interval_comparison.csv").open(encoding="utf-8-sig") as f:
        grouped = {r["subset"]:r for r in csv.DictReader(f) if r["method"] == "stratified"}
    heavy = f"{float(grouped['heavy']['coverage']):.2%}"
    if heavy not in captions or "预警回放.html" not in script:
        raise ValueError("字幕或离线演示路径未更新")
    keys.extend([heavy, f"{float(grouped['spring']['coverage']):.2%}"])
    keys.extend([f"{source['task_r2_nextday_forecast'][0]['MAE_orig']:.2f}", "AI", "Codex", "4,368"])
    for path in [doc, slides]:
        with ZipFile(path) as z:
            body = " ".join(z.read(k).decode("utf-8") for k in z.namelist()
                            if k=="word/document.xml" or (k.startswith("ppt/slides/slide") and k.endswith(".xml")))
            links = " ".join(z.read(k).decode("utf-8") for k in z.namelist() if k.endswith(".rels"))
            if PROJECT not in links or VIDEO not in links:
                raise ValueError(f"项目或视频链接有误: {path.name}")
            missing = [v for v in keys if v not in body]
            if missing:
                raise ValueError(f"{path.name} 缺少应展示的内容: {', '.join(missing)}")
    if metrics_text() not in (ROOT/"README.md").read_text(encoding="utf-8"):
        raise ValueError("请先刷新 README 的指标部分")


def package():
    verify_materials()
    paths = [ROOT/file for file in ["README.md","requirements.txt","LICENSE","项目记录.md",
                                   ".gitignore",".streamlit/config.toml","requirements-video.txt",
                                   "ppt/四人答辩讲稿.md","code/replay.html","ppt/预警回放.html","video/demo.mp4","video/demo.srt","video/replay.png"]]
    for pattern in ["code/*.py","code/tests/*.py","data/*.csv","data/*.xz","data/*.md","outputs/figures/fig*.png",
                    "outputs/models/*.joblib","outputs/metrics/*.csv","outputs/metrics/*.json"]:
        paths.extend(sorted(ROOT.glob(pattern)))
    for pattern in ["report/项目报告*.docx","report/项目报告*.pdf","ppt/答辩PPT*.pptx"]:
        doc, = ROOT.glob(pattern)
        paths.append(doc)
    if sum(p.stat().st_size for p in paths if p.parent == ROOT/"data") > 10_000_000:
        raise ValueError("超过数据大小限制")
    if set((ROOT/"code").rglob("*.py")) - set(paths):
        raise ValueError("提交包缺少源文件")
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
