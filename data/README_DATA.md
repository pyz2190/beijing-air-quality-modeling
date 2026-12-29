# 北京多站日均数据说明

原始资料为 Chen, S. (2017). [Beijing Multi-Site Air Quality](https://doi.org/10.24432/C5RK5G). UCI Machine Learning Repository. 依照 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 共享。日聚合、派生变量、输入插补和标签构造均由本项目完成。监测期为 2013-03-01 至 2017-02-28。

## 文件

- `hourly.tar.xz` 原样保存 UCI 的 12 份站点小时 CSV，仅更换压缩方式。[预处理脚本](../code/01_data_prep.py) 逐站读取，无需手工解压。两张日表也使用 XZ 无损压缩，可在项目根目录用 `pandas.read_csv('data/beijing_daily_modeling.csv.xz')` 直接读取。

- `beijing_daily_panel_raw.csv.xz` 按站点与日历日汇总小时观测，保留每日 PM₂.₅ 有效小时数及插补前均值。
- `beijing_daily_modeling.csv.xz` 每个站点日一条，含日历、污染、天气、历史输入、有效性标记和次日标签。先在未舍入浓度上分档，再将浓度导出到小数点后两位，变换量保留两至三位。原始日表的浮点格式化与建模表舍入在半分位处可能相差 0.01。
- `stations_metadata.csv` 提供站点中文名、近似经纬度、项目使用的功能区与距离。站点分区用于展示和插补。底图上的距离圈为示意。

## 时间和标签

| 字段 | 定义 |
|---|---|
| station, date, obs_year, split | 站点和日期构成唯一键，3 月起算年度。split 仅为同日任务划分输入日。 |
| PM25_valid_hrs, PM25_imputed | 当天非缺失小时数，以及是否按少于 6 小时的输入补值规则处理。6–19 小时的日均值允许作为输入。 |
| PM25, log_PM25 | 输入浓度及 ln(1+浓度)。用于同日响应和统计时必须筛选有效观测。 |
| target_date, target_hours | 同站次日的日期和有效小时数。末日没有次日标签。 |
| PM25_next, log_PM25_next | 同站下一日原始日均值及其 ln(1+浓度)。不足 20 个小时则留空。 |
| grade, grade_next | 当日、次日 PM₂.₅ 四档。0 为 ≤35，1 为 (35,75]，2 为 (75,150]，3 为 >150 µg/m³。无效目标留空。 |
| heavy_poll, heavy_poll_next | 当日、次日 PM₂.₅ 是否 >150 µg/m³。缺失不能当成阴性。 |

按研究期的 [GB 3095—2012 表 4](https://www.mee.gov.cn/ywgz/fgbz/bz/bzwb/dqhjbh/dqhjzlbz/201203/W020250407403788086276.pdf#page=10) 采用 20 小时有效性要求。单一污染物四档不代表[综合 AQI](https://www.mee.gov.cn/ywgz/fgbz/bz/bzwb/jcffbz/201203/W020250407406362045613.pdf#page=7)。按目标日切分次日任务，2016-02-29 的输入用于预测 2016-03-01，属于留出年。不得把 target_* 或 *_next 列用作输入。

## 特征

- PM25、PM10、SO2、NO2、CO、O3 的单位为 µg/m³。PM25_max 是当日小时最大值。少于 6 个小时的 PM25 输入依次用同日同区中位数、同日全市中位数、站内向前填充（最多 5 日）。原始响应单独保留。
- TEMP、TEMP_range、DEWP、DEWP_DEP 分别为气温、温差、露点和温度露点差，单位为 °C。PRES 为 hPa，RH 为相对湿度百分数，RAIN 为日累计降水量（mm），log_rain 为 ln(1+RAIN)。
- WSPM 为平均风速（m/s）。wind_u、wind_v 是按小时气象来向分解后平均的东、北向分量。wind_vec_speed 和 wind_angle_deg 为合成风速和来向角，wd_dominant 为主要来向，calm_ratio 为有效风速不超过 1 m/s 的比例。
- PM25_lag1 至 lag3 表示同站前 1 至 3 日输入值。roll3 和 roll7 不含当日，期初至少使用一个历史值。diff_1d 与 change_1d 为当日减前一日。首次差分无值，需由具体模型筛除。
- time_year 为连续年数。sin_doy、cos_doy 及二次谐波表示季节项。heating_season 按 11 月 15 日至次年 3 月 15 日近似。

各阶段的样本数、缺失比例和诊断见 [预处理摘要](../outputs/metrics/01_data_prep_summary.json) 及 [EDA 摘要](../outputs/metrics/02_eda_summary.json)。
