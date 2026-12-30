# 北京多站点空气质量时空建模、气象归一化与次日预警

围绕北京市 12 个国控空气质量监测站 2013 年 3 月至 2017 年 2 月的连续观测数据，系统研究细颗粒物（PM₂.₅）的**同日气象归因、历史气象归一化趋势分解与次日分级预警决策**，并构建了基于 Streamlit 的交互式原型分析系统。

**第 15 组**　[项目开源仓库 (GitHub)](https://github.com/pyz2190/beijing-air-quality-modeling) · [演示视频（3 分 02 秒）](https://github.com/pyz2190/beijing-air-quality-modeling/blob/main/video/demo.mp4) · [四人答辩讲稿](ppt/四人答辩讲稿.md)

| 成员 | 学号 | 负责模块 | 核心代码与交付入口 |
|---|---|---|---|
| 彭奕尊 | 2453417 | 项目统筹与数据工程 | [日表聚合与插补](code/01_data_prep.py) · [统计诊断](code/02_eda_diagnostics.py) · [时间切分协议](code/protocol.py) |
| 徐佳咏 | 2450313 | 同日回归与气象归因 | [多层回归建模](code/03_regression_models.py) · [气象归一化与分解](code/normalisation.py) |
| 刘梓涵 | 2454156 | 次日预测与分类检验 | [滚动选模与校准](code/forecast.py) · [分类预警与联合检验](code/04_classification_models.py) · [配对与分组校准](code/validation.py) |
| 唐独彪 | 2456179 | 交互原型与成果集成 | [交互原型系统](code/app.py) · [统计图表](code/05_generate_figures.py) · [演示录制](code/08_record_demo.py) · [回归测试](code/tests/test_pipeline.py) |

## 核心统计口径与主要结论

按研究期现行《环境空气质量标准》（GB 3095—2012）执行日均值有效性判定：观测年度自每年 3 月 1 日起算，末年（2016-03-01 至 2017-02-28）按**预测目标日**整体留出作跨年独立评估；作为响应变量与评分标签的站点日须至少具备 20 小时有效 PM₂.₅ 实测，少于 6 小时的因果空间插补值仅用于构造历史输入特征。单一污染物 PM₂.₅ 日均浓度按 35、75、150 µg/m³ 划分为四档等级。

<!-- metrics:start -->
共 17,532 个站点日，其中 17,047 个满足日均要求。次日分类训练 12,772 条，留出年评分 4,251 条。

| 任务 | 结果 | 解读 |
|---|---|---|
| 同日 GAM | 原尺度 R² 0.6720，MAE 26.97 µg/m³ | 使用同日气象 |
| 次日 Ridge α=1000 | MAE 37.05 µg/m³ | 全局 10–90 分位区间总体覆盖 78.43%（重污染日 38.93%）；12 组分层校准后重污染日升至 53.32%、冬季升至 82.47% |
| 次日超过 150 µg/m³ | GAM-Logit ROC-AUC 0.9214，AP 0.6011 | 对普通 Logistic 的 AUC 差为 +0.00076，按 7 日配对重抽的 95% 区间 [-0.0066, +0.0097] |
| 代价比 r=5 | 召回率 47.05% → 83.39%，精确率 67.64% → 47.73% | 漏报 90，误报 495，相对阈值 0.5 的加权代价降幅 39.31% |
| 浓度四档 | 联合 Wald 226.43，自由度 32 | 多重校正后 4/16 项有斜率差异；相同 16 项输入下多项 Logit 与同特征 LDA 的宏 F1 均高于有序 Logit |
| 全年气候基准 | GAM 年斜率 -5.40 µg/m³ | 固定设计、30 日分块重拟合的 95% 经验区间 [-8.61, -3.01] |

普通 Logistic 的 AP 为 0.6305，Brier 分数为 0.0675，GAM-Logit 对应为 0.6011 和 0.0685。两类逻辑回归排序区分度相近（7 日配对重抽 95% 区间跨零），经典 Logistic 基准在精确率与概率校准上同样稳健。

时间样条取 8、10、12 个基函数时，年斜率依次为 -4.38、-5.40、-4.69 µg/m³。不同设定下的[剩余季节波动与年度分解](outputs/metrics/gam_basis_sensitivity.csv)有明显差异。

次日预报采用同一套输入、四折验证和独立校准期。[逐条比较](outputs/metrics/forecast_comparison.csv)中，直接沿用当日浓度的 MAE 为 44.42，普通最小二乘为 37.06，岭回归为 37.05 µg/m³。

末年**同比**观测变化为 +5.244 µg/m³，分为同月标准天气下预测变化 +0.944、模型天气项 +2.987 和未解释残差 +1.313 µg/m³。
<!-- metrics:end -->

- **同日条件回归与混合效应**：以课程线性模型（OLS、Ridge、LASSO）为基准，扩展构建包含二维风矢量张量积的广义加性模型（GAM）及校正站内时间自相关的线性混合效应模型（LMM + Prais–Winsten AR(1)），前三年内通过两折滚动扩窗验证评估稳定性，并采用 Duan (1983) Smearing 方法完成对数空间反变换纠偏。
- **回顾性气象归一化分解**：基于四年完整有效观测对经验气象分布积分，分别构建“全年气候基准”（度量长期趋势斜率，配以 14/30/60 日分块野生自助法区间与基函数敏感性分析）与“同月气候基准”（将年度同比变化精确分解为标准天气变化项、气象波动项与未解释残差项）。
- **次日浓度预报与分组区间校准**：以首年为初始训练集，第二年按四个季度滚动扩窗验证选模，前两年重拟合后利用第三年样本外残差经验分布统一生成次日浓度均值、第 10–90 分位预测区间及四档浓度概率，并在独立留出集上对比全局同方差区间与“季节 × 预测水平”12 组分层校准区间。
- **次日重污染预警与代价敏感决策**：对比二元 Logistic、LDA、QDA 基准与 LASSO-Logistic、GAM-Logit 及树模型对照；针对漏报代价为误报 $r$ 倍的非对称场景，依据贝叶斯决策阈值 $p^* = 1/(1+r)$、决策曲线分析（DCA）及跨模型同样本配对损失表量化漏报削减效果与值班日复核工作量。
- **四档序次分类与平行线检验**：在完全相同的 16 项标准化特征下受控对比有序逻辑回归、无惩罚多项逻辑回归与同特征判别分析（LDA/QDA），构造保留跨阈值协方差与 7 日 Bartlett HAC 稳健协方差的联合 Wald 统计量检验比例优势（平行线）假设。

## 快速启动交互原型

建议使用 Python 3.12 独立虚拟环境。以下为 Windows PowerShell 命令（macOS / Linux 将 `.venv/Scripts/python.exe` 替换为 `.venv/bin/python`）：

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r requirements.txt
.venv/Scripts/python.exe -m streamlit run code/app.py
```

仓库已附预训练模型与指标汇总表，启动后即可离线浏览全部五个分析视图（切换“在线街道底图”时需联网加载瓦片）。

## 全流程复算、测试与文档打包

```powershell
# 从 12 站原始小时观测完整复算日面板、模型、统计图表、README 指标区并运行自动化测试
.venv/Scripts/python.exe code/run_all.py

# 同时重新生成 Word/PDF 研究报告、16 页答辩 PPT、四人讲稿与期末提交 ZIP 包（PDF 导出需安装 LibreOffice）
.venv/Scripts/python.exe code/run_all.py --release

# 单独运行端到端数据边界、统计一致性与 Streamlit 交互控件单元测试
.venv/Scripts/python.exe -m unittest discover -s code/tests -v
```

预处理脚本默认直接读取 `data/hourly.tar.xz` 中的 12 站原始小时表，支持完全离线复算；仅当本地归档与缓存均不存在时才从 [UCI 官方数据源](https://archive.ics.uci.edu/static/public/501/beijing+multi+site+air+quality+data.zip) 下载。

## 原型演示与视频录制

现场演示建议路径：先在**“数据清洗与模型诊断”**查看日均值有效时长筛选、VIF 共线性与次日滚动选模；随后在**“次日预警与代价决策”**将漏报代价比从 5 调至 6 观察复核天数变化，并切换至**“预警对照与区间校准”**标签页核对三类模型配对损失与 12 组分层校准覆盖率；最后进入**“历史回放与情景模拟”**切换冬季静稳与西北强风预设，对照双模型预警概率并演示自定义气象推演。

离线演示视频位于 `video/demo.mp4`（内嵌中文字幕，同目录附 [demo.srt](video/demo.srt)）。如需重新录制视频，请先在本机 8501 端口启动 Streamlit 服务，再于录制环境中执行：

```powershell
python -m venv .videoenv
.videoenv/Scripts/python.exe -m pip install -r requirements-video.txt
.videoenv/Scripts/python.exe code/08_record_demo.py
```

## 目录结构导览

| 路径 | 说明 |
|---|---|
| [data/](data/README_DATA.md) | 12 站小时观测归档、原始日表、无泄漏建模日面板、站点地理元数据与字段字典 |
| [code/](code/) | `01`–`08` 主流程脚本、Streamlit 原型 `app.py`、时间切分协议、气象归一化与次日预测模块 |
| [code/tests/](code/tests/) | 数据无泄漏边界、模型分解恒等式、代价阈值与 Streamlit 全页面交互回归测试 |
| [outputs/metrics/](outputs/metrics/) | 实验汇总 JSON、各模型对比 CSV、逐条留出预测明细与敏感性诊断表 |
| [outputs/figures/](outputs/figures/) | 报告与答辩 PPT 共用的 10 张 300 DPI 统计可视化图表 |
| [report/](report/) · [ppt/](ppt/) · [video/](video/) | 项目研究报告（Word/PDF）、16 页答辩 PPT、四人分段讲稿与系统演示视频 |

代码采用 [MIT License](LICENSE) 开源；原始监测数据引自 Chen, S. (2017), *Beijing Multi-Site Air Quality* ([DOI: 10.24432/C5RK5G](https://doi.org/10.24432/C5RK5G), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/))。
