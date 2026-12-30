"""第 15 组课程项目成员分工、开源仓库与文档元数据配置。"""
from datetime import datetime, timezone

GROUP = "第 15 组"
BRANCH = "main"
REPO = "https://github.com/pyz2190/beijing-air-quality-modeling"
PROJECT = REPO
VIDEO = f"{REPO}/blob/{BRANCH}/video/demo.mp4"

# 姓名、学号、负责模块、核心职责、对应代码与交付文件
TEAM = [
    ("彭奕尊", "2453417", "项目统筹与数据工程", "统筹项目进度与数据规范，参与 12 站小时数据日聚合、因果分层插补、有效日筛选及共线性/自相关诊断。", "01_data_prep.py、02_eda_diagnostics.py、protocol.py"),
    ("徐佳咏", "2450313", "同日回归与气象归因", "参与线性基准、广义加性模型、混合效应 AR(1) 校正及历史气象归一化分解与自助法检验。", "03_regression_models.py、normalisation.py"),
    ("刘梓涵", "2454156", "次日预测与分类检验", "参与次日滚动选模、分组区间校准、二分类与四档对比、平行线联合检验及代价阈值评估。", "forecast.py、04_classification_models.py、validation.py"),
    ("唐独彪", "2456179", "交互原型与成果集成", "参与 Streamlit 五视图原型、统计图表、项目报告、答辩 PPT、演示视频及自动化测试整理。", "app.py、05 至 08 脚本、code/tests/test_pipeline.py"),
]


def set_properties(document, kind: str):
    meta = document.core_properties
    meta.title = "北京多站点空气质量时空建模、气象归一化与次日预警"
    meta.subject = f"2026 年《统计分析与建模》{GROUP}{kind}"
    meta.author = GROUP
    meta.last_modified_by = GROUP
    meta.comments = "北京 12 国控监测站，2013 年 3 月至 2017 年 2 月"
    meta.created = meta.modified = datetime.now(timezone.utc).replace(tzinfo=None)


def wind_examples(summary: dict):
    """提取二维风场曲面上东西分量最接近 0、南北分量接近 -1 与 +1 m/s 的两个网格点预测值。"""
    surface = summary["wind_tensor_surface"]
    u, v = surface["u_grid"], surface["v_grid"]
    x = min(range(len(u)), key=lambda i: abs(u[i]))
    rows = [min(range(len(v)), key=lambda j: abs(v[j] - k)) for k in (-1, 1)]
    return [(u[x], v[y], surface["pm25_grid"][y][x]) for y in rows]
