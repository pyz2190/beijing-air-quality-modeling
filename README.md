# 北京多站空气质量建模与气象归一化

以北京 12 个监测站 2013 年 3 月至 2017 年 2 月的小时观测为基础，研究 PM₂.₅ 的同日估计、历史气象归一化和次日预报。原型用历史回放回答两个问题。哪些气象条件下站点浓度更高？如果希望少漏报重污染，值班人员需要多复核多少条预警？

**第 15 组**　[项目代码与结果](https://github.com/pyz2190/beijing-air-quality-modeling) · [字幕视频（3 分 07 秒）](https://github.com/pyz2190/beijing-air-quality-modeling/blob/main/video/demo.mp4) · [项目进度](项目记录.md) · [四人答辩讲稿](ppt/四人答辩讲稿.md)

| 成员 | 学号 | 责任领域 | 复核入口 |
|---|---|---|---|
| 彭奕尊 | 2453417 | 项目统筹与数据质量 | [日表聚合](code/01_data_prep.py) · [统计诊断](code/02_eda_diagnostics.py) · [时间切分](code/protocol.py) |
| 徐佳咏 | 2450313 | 同日建模与气象分析 | [回归比较](code/03_regression_models.py) · [归一化](code/normalisation.py) |
| 刘梓涵 | 2454156 | 次日预测与分类检验 | [预报与校准](code/forecast.py) · [分类及联合检验](code/04_classification_models.py) · [分组校准](code/validation.py) |
| 唐独彪 | 2456179 | 原型与成果展示 | [交互页面](code/app.py) · [图表](outputs/figures/) · [演示录制](code/08_record_demo.py) · [离线回放](code/offline.py) · [测试](code/tests/test_pipeline.py) |

## 离线演示

解压后直接用浏览器打开 [ppt/预警回放.html](ppt/预警回放.html)，无需安装依赖。文件内含全部留出年站点日的模型输出。将漏报代价调至 6，再恢复到 5，点击“下一条分歧”，可以查看同一天不同模型的预警决定。页面下方列出原区间与分组区间的覆盖率。需要修改当日观测值时，请启动下方的 Streamlit 原型。

## 如何读结果

观测年从 3 月 1 日起算。末年按**目标日**留出 2016-03-01 至 2017-02-28。标签至少有 20 小时有效 PM₂.₅，缺测数据的插补值只作输入。四档使用 35、75、150 µg/m³ 三个右闭断点，仅描述单一污染物。全网均值按有效站点日等权计算。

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

以 0.50 为起点，将阈值调至 1/6，至少一站触发预警的天数从 57 天增至 112 天。共 363 天有可评估的观测，其中 85 天至少六站同时报警。[按代价比查看复核量](outputs/metrics/cost_sensitive_thresholds.csv)。

同样在 r=5 时，[普通 Logistic、GAM-Logit、岭回归的加权损失](outputs/metrics/decision_comparison.csv)分别为 939、945、1382。按目标日和站点逐条核对，岭回归与 GAM-Logit 有 525 次判断不同。

[分组区间试验](outputs/metrics/interval_comparison.csv)按目标季节和预报水平校准。重污染日覆盖率从 38.93% 提至 53.32%，春季却从 77.37% 降至 65.18%。这一比较用的是同一个留出年。历史回放以原区间为主，并列出分组结果供对照。

普通 Logistic 的 AP 为 0.6305，Brier 分数为 0.0675，GAM-Logit 对应为 0.6011 和 0.0685。前者在这两项上表现更好。ROC-AUC 差值区间包含 0，无法据此判定扩展模型整体更优。

时间样条取 8、10、12 个基函数时，年斜率依次为 -4.38、-5.40、-4.69 µg/m³。不同设定下的[剩余季节波动与年度分解](outputs/metrics/gam_basis_sensitivity.csv)有明显差异。

次日预报采用同一套输入、四折验证和独立校准期。[逐条比较](outputs/metrics/forecast_comparison.csv)中，直接沿用当日浓度的 MAE 为 44.42，普通最小二乘为 37.06，岭回归为 37.05 µg/m³。

末年**同比**观测变化为 +5.244 µg/m³，分为同月标准天气下预测变化 +0.944、模型天气项 +2.987 和未解释残差 +1.313 µg/m³。
<!-- metrics:end -->

- 同日 GAM 使用当日实测气象，前 3 年内做两折扩窗验证。正则化模型在每折内拟合特征变换。混合模型的条件 ICC 描述站点截距方差占比，其他方差来源未被识别。部分方差分量估计接近边界。
- 历史分析单独使用四年数据。GAM 对全期经验气象分布积分，分别以全年和同月天气为基准。趋势只对应全年基准，年度分解使用同月基准。标准天气下的变化仍会受到遗漏变量、平滑设定、季节与缺测结构影响，不能据此识别排放政策的净效应。参见[气象校正方法评估](https://doi.org/10.5194/acp-22-10551-2022)。
- 次日浓度模型以第一年为初始训练集，在第二年[逐季扩窗验证](outputs/metrics/forecast_rolling_cv.csv)，按验证样本加权 MAE 选择模型。用前两年重拟合，再用第三年的样本外误差校准。历史回放的均值、区间和四档概率共用一个经验分布。自定义情景保留所选站点的历史滞后量及其他污染物，页面只展示模拟值。
- 代价滑块使用 GAM-Logit 原始概率。“预警对照与区间校准”在同一阈值下另外比较普通 Logistic 和岭回归。假设每个站点日的漏报损失为 r、误报损失为 1，理论阈值为 1/(1+r)。总损失为 r × 漏报数 + 误报数。代价降幅取决于假设，不能换算为真实社会成本。CSV 中 PR_AUC 字段按平均精确率 AP 计算。
- 有序和普通多项 Logistic 使用相同的 16 项变量，均不加惩罚。[四档模型比较](outputs/metrics/ordinal_classification_comparison.csv)末两行是同样 16 项变量的 LDA 和 QDA，方便区分特征与模型的影响。平行线诊断对三个累积二元 Logit 的两组相邻斜率差做联合 Wald 检验，保留跨阈值协方差。得分按日汇总并使用 7 日 Bartlett HAC，逐变量结果作 Bonferroni 校正。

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

# 另导出 Word、PDF、17 页答辩稿和根目录期末 ZIP
.venv/Scripts/python.exe code/run_all.py --release

# 只检查已有结果和页面
.venv/Scripts/python.exe -m unittest discover -s code/tests -v
```

完整重建会覆盖相应生成物。默认直接读取随包的 `data/hourly.tar.xz`，无需联网下载数据。仅当小时表归档和缓存均缺失时才下载 [UCI 原包](https://archive.ics.uci.edu/static/public/501/beijing+multi+site+air+quality+data.zip)，也可预置于 `raw_cache/uci_beijing.zip`。绘图需中文字体，例如微软雅黑或 Noto Sans CJK SC。PDF 导出需要 LibreOffice，可将环境变量 `SOFFICE` 指向程序路径。导出失败将停止发布。不同平台的字体、分页和浮点数末位可能有差异。

## 演示与复核

| 视频位置 | 原型页面 | 可复核的内容 |
|---|---|---|
| 00:08 | 空间总览与 GIS 监测网 | 切换原始均值和随机截距，比较气象调整前后的站点差异 |
| 00:26 | 数据清洗与模型诊断 | 切换三档有效小时，检查插补值和评分资格。在“次日选模”中比较四季验证误差 |
| 01:02 | 气象归一化与年度变化 | 比较全年趋势、同月气象基准下的年度变化和剩余误差 |
| 01:20 | 次日预警与代价决策 | 把漏报代价从 5 调至 6，观察误报、漏报和需要复核的天数 |
| 01:46 | 预警对照与区间校准 | 比较 3 个模型的误报与漏报，查看两种区间的实际覆盖率 |
| 02:06 | 历史回放与情景模拟 | 先看冬季静稳误报，再切换至西北强风，展开数据来源。四种预设均取符合输入条件的首条有效记录，见[逐例回放](outputs/metrics/scenario_replay.csv) |

离线播放 `video/demo.mp4` 即可，画面含中文字幕，另附 [SRT](video/demo.srt)。发布命令会检查并打包已有视频。若需更新录屏，请先在端口 8501 启动原型，再在单独的录制环境中运行以下命令。

```powershell
python -m venv .videoenv
.videoenv/Scripts/python.exe -m pip install -r requirements-video.txt
.videoenv/Scripts/python.exe code/08_record_demo.py
```

默认使用 Windows 的 Chrome 与微软雅黑。可通过 `DEMO_CHROME`、`DEMO_FONT`、`DEMO_PORT` 指定浏览器文件、中文字体文件和本机端口。更新后请检查界面与字幕。

## 结果入口

| 路径 | 内容 |
|---|---|
| [数据说明](data/README_DATA.md) | 小时观测、原始日表、建模面板、站点元数据、标签和时间对齐 |
| [代码](code/) | 01 至 08、交互页面、时间协议、气象归一化和次日分布 |
| [模型与统计汇总](outputs/metrics/) | 严格 JSON、模型比较、区间和斜率敏感性 |
| [逐条浓度预测](outputs/metrics/forecast_holdout.csv) | 日期、目标日、观测、预测均值、区间和覆盖指示 |
| [逐条二分类概率](outputs/metrics/warning_holdout.csv) | 按阈值重算四格表和代价 |
| [配对预测](outputs/metrics/paired_holdout.csv) · [分组参数](outputs/metrics/calibration_groups.csv) | 三模型逐条概率、实际结果和两套区间。group 为从冬季开始的季节编号乘以 3 再加预测水平编号，两项编号从 0 起 |
| [区间和预警比较](code/validation.py) · [离线演示生成](code/offline.py) | 仅用第三年划预测值档位，再用末年检验。离线页面没有外部依赖 |
| [年度分解](outputs/metrics/annual_weather_emission_decomposition.csv) | yoy 为同比，vs_Y1 为相对首年 |
| [图表](outputs/figures/) · [报告](report/) · [答辩稿](ppt/) | 从上述结果生成 |
| [回归测试](code/tests/) | 标签、验证边界、模型分布、成本和 Streamlit 控件 |

代码见 [MIT LICENSE](LICENSE)。数据来自 Chen, S. (2017), [Beijing Multi-Site Air Quality](https://doi.org/10.24432/C5RK5G)，按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 使用，项目进行了日聚合、输入插补、派生变量与标签构造。
