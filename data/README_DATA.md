# 数据集说明文档（Data Dictionary & Provenance）

## 1. 数据来源与开源合规性
* **数据集名称**：UCI Beijing Multi-Site Air-Quality Dataset
* **数据周期**：2013 年 3 月 1 日 — 2017 年 2 月 28 日（完整 4 个观测年度，共 1,461 天）
* **空间范围**：北京市 12 个国控空气质量监测站点（覆盖城区、城郊过渡、远郊城镇及北部对照背景站）
* **原始规模**：420,768 条小时级观测记录（12 站点 × 35,064 小时）
* **原始文献**：Zhang, S., Guo, B., Dong, A., He, J., Xu, Z., & Chen, S. X. (2017). *Cautionary tales on air-quality improvement in Beijing*. Proceedings of the Royal Society A, 473(2205), 20170457.
* **开源协议**：**CC BY 4.0**（允许完全公开、学术使用与再分发）
* **体积控制**：本 `data/` 目录下所有 CSV 文件总大小约 **7.93 MB**（严格满足课程 ≤ 10 MB 要求）。

## 2. 文件清单

| 文件名 | 行数 × 列数 | 大小 | 说明 |
| :--- | :---: | :---: | :--- |
| `stations_metadata.csv` | 12 × 7 | ~1 KB | 12 个监测站中英文名、经纬度、功能区分类及距市中心距离 |
| `beijing_daily_panel_raw.csv` | 17,532 × 25 | ~2.54 MB | 原始小时数据聚合而成的日尺度面板（保留原始缺失值，用于缺失模式诊断） |
| `beijing_daily_modeling.csv` | 17,532 × 59 | ~5.39 MB | 无时间泄漏插补与特征工程后的完整建模面板（含 `train`/`test` 严格时序划分） |

## 3. 核心变量字典（`beijing_daily_modeling.csv`）

| 变量名 | 类型 | 单位 / 取值 | 物理与统计含义 |
| :--- | :---: | :---: | :--- |
| `date` / `obs_year` / `split` | 字符 | 2013-03-01~2017-02-28 | 日期、观测年度（Y1–Y4）与严格时间划分（前 3 年 `train`，末 1 年 `test`） |
| `station` / `zone` | 类别 | 12 站 / 4 功能区 | 国控站点名称及功能区（Urban / Transition / Suburban / Background） |
| `time_year` | 连续 | 年（0~4） | 距 2013-03-01 的连续年数，用于捕捉长期人为减排趋势 |
| `heating_season` | 0/1 | 11 月 15 日—次年 3 月 15 日 | 北京市法定集中供暖季指示变量 |
| `sin_doy`, `cos_doy`, `sin_2doy`, `cos_2doy` | 连续 | $[-1, 1]$ | 年内傅里叶 1 阶与 2 阶季节谐波 |
| `PM25`, `log_PM25` | 连续 | $\mu\text{g/m}^3$ / $\ln(1+\text{PM}_{2.5})$ | 日均细颗粒物浓度及其对数变换（回归核心因变量） |
| `PM10`, `SO2`, `NO2`, `CO`, `O3` | 连续 | $\mu\text{g/m}^3$（CO 为 $\mu\text{g/m}^3$） | 其余 5 项常规大气污染物日均浓度 |
| `TEMP`, `TEMP_range` | 连续 | $^\circ\text{C}$ | 日均气温与日较差（反映边界层稳定度与逆温强度） |
| `PRES`, `PRES_change_1d` | 连续 | hPa | 日均海平面气压及 24 小时变压（冷锋过境信号） |
| `DEWP`, `DEWP_DEP`, `RH` | 连续 | $^\circ\text{C}$ / % | 露点温度、露点差（$T-T_d$）及由 Magnus-Tetens 公式反演的相对湿度 |
| `RAIN`, `log_rain`, `is_rain` | 连续 / 0-1 | mm | 日累计降水量（湿沉降清除效应） |
| `WSPM`, `wind_u`, `wind_v`, `calm_ratio` | 连续 | m/s / 比例 | 日均风速、东西/南北风矢量分量（$v>0$ 为南风输送，$v<0$ 为北风清除）与静风小时占比 |
| `PM25_lag1..3`, `PM25_roll3/7_mean` | 连续 | $\mu\text{g/m}^3$ | 严格过去滞后浓度与滚动均值（仅用于次日预测，不用于气象归一化） |
| `aqi_grade_next` | 序次 0–3 | 优/良/轻中度/重度+ | 次日空气质量 4 级序次预警标签（依据 GB 3095-2012 断点 35/75/150 $\mu\text{g/m}^3$） |
| `heavy_poll_next` | 0/1 | $>150\ \mu\text{g/m}^3$ | 次日重度及以上污染二分类预警标签 |
