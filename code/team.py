"""第 15 组课程材料的分工、报告和视频入口。"""
from datetime import datetime, timezone

GROUP = "第 15 组"
BRANCH = "main"
REPO = "https://github.com/pyz2190/beijing-air-quality-modeling"
PROJECT = REPO
VIDEO = f"{REPO}/blob/{BRANCH}/video/demo.mp4"

# 负责人、学号、分工、任务和对应文件。
TEAM = [
    ("彭奕尊","2453417","项目统筹与数据质量","组织数据复现，检查站点日聚合、缺失标记、预测日期和训练边界，汇总提交材料。","01_data_prep.py、02_eda_diagnostics.py、protocol.py"),
    ("徐佳咏","2450313","同日建模与气象分析","比较线性、样条和混合模型，核查风场曲面、年际分解与趋势敏感性。","03_regression_models.py、normalisation.py"),
    ("刘梓涵","2454156","次日预测与分类检验","负责预报选型、区间校准、四档比较和联合检验，核对三种预警方法的十档代价。","forecast.py、04_classification_models.py、validation.py"),
    ("唐独彪","2456179","原型与成果展示","负责原型、离线回放和图表，整合报告与答辩稿，检查字幕和页面操作。","app.py、offline.py、05 至 08 脚本、tests/test_pipeline.py"),
]


def set_properties(document, kind):
    meta = document.core_properties
    meta.title = "北京多站点空气质量建模、气象归一化与次日预警"
    meta.subject = f"2026 年《统计分析与建模》{GROUP}{kind}"
    meta.author = GROUP
    meta.last_modified_by = GROUP
    meta.comments = "北京 12 个监测站，2013 年 3 月至 2017 年 2 月"
    meta.created = meta.modified = datetime.now(timezone.utc).replace(tzinfo=None)


def wind_examples(summary):
    """风场曲面上东西分量最接近 0、南北分量接近正负 1 m/s 的两个网格点。"""
    surface = summary["wind_tensor_surface"]
    u,v = surface["u_grid"],surface["v_grid"]
    x = min(range(len(u)),key=lambda i:abs(u[i]))
    rows = [min(range(len(v)),key=lambda j:abs(v[j]-k)) for k in (-1,1)]
    return [(u[x],v[y],surface["pm25_grid"][y][x]) for y in rows]
