"""第 15 组课程材料的分工、报告和视频入口。"""
GROUP = "第 15 组"
BRANCH = "fix/air-quality-validation"
REPO = "https://github.com/pyz2190/beijing-air-quality-modeling"
PROJECT = f"{REPO}/tree/{BRANCH}"
VIDEO = f"{REPO}/blob/{BRANCH}/video/demo.mp4"

# 姓名、学号、责任领域、任务和复核文件。职责分配不作个人贡献量统计。
TEAM = [
    ("彭奕尊","2453417","项目统筹与数据质量","组织数据复现，检查站点日聚合、缺失标记、预测日期和训练边界，汇总提交材料。","01_data_prep.py、02_eda_diagnostics.py、protocol.py"),
    ("徐佳咏","2450313","同日建模与气象分析","比较线性、样条和混合模型，核查风场曲面、年际分解与趋势敏感性。","03_regression_models.py、normalisation.py"),
    ("刘梓涵","2454156","次日预测与分类检验","负责预报选型、区间校准、四档比较和联合检验，复核十档代价及误报。","forecast.py、04_classification_models.py"),
    ("唐独彪","2456179","原型与成果展示","负责交互回放和图表，整合报告与演示文稿，核对视频字幕及系统演示。","app.py、05 至 07 生成脚本、video/demo.mp4"),
]
