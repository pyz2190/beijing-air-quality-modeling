# 北京多站空气质量建模与气象归一化

以北京 12 个监测站 2013 年 3 月至 2017 年 2 月的小时观测为基础，研究 PM₂.₅ 的同日估计、历史气象归一化和次日预报。交互页面用于课堂分析。模型没有验证在当前环境、未观测站点或实际预警业务中的适用性。

## 如何读结果

观测年从 3 月 1 日起算。末年按**目标日**留出 2016-03-01 至 2017-02-28。标签至少有 20 小时有效 PM₂.₅，缺测数据的插补值只作输入。四档使用 35、75、150 µg/m³ 三个右闭断点，仅描述单一污染物。各站等权，监测网络均值没有按人口加权。

<!-- metrics:start -->
共 17,532 个站点日，其中 17,047 个满足日均要求。次日分类训练 12,772 条，留出年评分 4,251 条。

| 任务 | 结果 | 解读 |
|---|---|---|
| 同日 GAM | 原尺度 R² 0.6720，MAE 26.97 µg/m³ | 使用同日气象 |
| 次日 Ridge α=1000 | MAE 37.05 µg/m³ | 第 10–90 分位区间实测覆盖 78.43%，实际重污染日仅 38.93% |
| 次日超过 150 µg/m³ | GAM-Logit ROC-AUC 0.9214，AP 0.6011 | 对普通 Logistic 的 AUC 差为 +0.00076，按 7 日配对重抽的 95% 区间 [-0.0066, +0.0097] |
| 代价比 r=5 | 召回率 47.05% → 83.39%，精确率 67.64% → 47.73% | 漏报 90，误报 495，相对阈值 0.5 的加权代价降幅 39.31% |
| 浓度四档 | 联合 Wald 226.43，自由度 32 | 多重校正后 4/16 项有斜率差异 |
| 全年气候基准 | GAM 年斜率 -5.40 µg/m³ | 固定设计、30 日分块重拟合的 95% 经验区间 [-8.61, -3.01] |

末年**同比**观测变化为 +5.244 µg/m³，分为同月标准天气下预测变化 +0.944、模型天气项 +2.987 和未解释残差 +1.313 µg/m³。
<!-- metrics:end -->

- 同日 GAM 使用当日实测气象，前 3 年内做两折扩窗验证。正则化模型在每折内拟合特征变换。混合模型的条件 ICC 描述站点截距方差占比，其他方差来源未被识别。部分方差分量估计接近边界。
- 历史分析单独使用四年数据。GAM 对全期经验气象分布积分，分别以全年和同月天气为基准。趋势只对应全年基准，年度分解使用同月基准。标准天气下的变化仍会受到遗漏变量、平滑设定、季节与缺测结构影响，不能据此识别排放政策的净效应。参见[气象校正方法评估](https://doi.org/10.5194/acp-22-10551-2022)。
- 次日浓度模型由第一年拟合、第二年比较 MAE，选定后用前两年重拟合，再用第三年的样本外误差校准。沙盘的均值、区间和四档概率共用一个经验分布。自定义情景保留历史基准的滞后量与其他污染物，不能用历史覆盖率保证单个情景。
- 二分类页单独使用 GAM-Logit 原始概率。假设每个站点日的漏报损失为 r、误报损失为 1，理论阈值为 1/(1+r)。总损失为 r × 漏报数 + 误报数。代价降幅取决于假设，不能换算为真实社会成本。CSV 中 PR_AUC 字段按平均精确率 AP 计算。
- 有序和普通多项 Logistic 使用相同的 16 项变量，均不加惩罚。平行线诊断对三个累积二元 Logit 的两组相邻斜率差做联合 Wald 检验，保留跨阈值协方差。得分按日汇总并使用 7 日 Bartlett HAC，逐变量结果作 Bonferroni 校正。

## 快速运行

在项目根目录使用 Python 3.12 的独立环境。以下为 Windows PowerShell 示例，其他平台将 `.venv/Scripts/python.exe` 换为 `.venv/bin/python`。已验证的直接依赖固定在 [requirements.txt](requirements.txt)。

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -m streamlit run code/app.py
```

如使用已附的可信模型，无需重新训练即可打开页面。地图底图可能需要联网。仅加载可信来源的 joblib 文件，或从原始数据自行重建。

## 复算与导出

```powershell
# 从小时观测重建数据、模型、图、README 结果区和测试
.venv/Scripts/python.exe code/run_all.py

# 另导出 Word、PDF、16 页答辩稿和根目录期末 ZIP
.venv/Scripts/python.exe code/run_all.py --release

# 只检查已有结果和页面
.venv/Scripts/python.exe -m unittest discover -s tests -v
```

完整重建会覆盖相应生成物。首次运行下载 [UCI 原包](https://archive.ics.uci.edu/static/public/501/beijing+multi+site+air+quality+data.zip)，也可预置于 `raw_cache/uci_beijing.zip`。绘图需中文字体，例如微软雅黑或 Noto Sans CJK SC。PDF 导出需要 LibreOffice，可将环境变量 `SOFFICE` 指向程序路径。导出失败将停止发布。不同平台的字体、分页和浮点数末位可能有差异。

## 结果入口

| 路径 | 内容 |
|---|---|
| [数据说明](data/README_DATA.md) | 原始日表、建模面板、站点元数据、标签和时间对齐 |
| [代码](code/) | 01 至 07、交互页面、时间协议、气象归一化和次日分布 |
| [模型与统计汇总](outputs/metrics/) | 严格 JSON、模型比较、区间和斜率敏感性 |
| [逐条浓度预测](outputs/metrics/forecast_holdout.csv) | 日期、目标日、观测、预测均值、区间和覆盖指示 |
| [逐条二分类概率](outputs/metrics/warning_holdout.csv) | 按阈值重算四格表和代价 |
| [年度分解](outputs/metrics/annual_weather_emission_decomposition.csv) | yoy 为同比，vs_Y1 为相对首年 |
| [图表](outputs/figures/) · [报告](report/) · [答辩稿](ppt/) | 从上述结果生成 |
| [回归测试](tests/) | 标签、验证边界、模型分布、成本和 Streamlit 控件 |

代码见 [MIT LICENSE](LICENSE)。数据来自 Chen, S. (2017), [Beijing Multi-Site Air Quality](https://doi.org/10.24432/C5RK5G)，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 使用，项目进行了日聚合、输入插补、派生变量与标签构造。
