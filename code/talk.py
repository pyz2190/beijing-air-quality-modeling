"""同步生成四人分段答辩讲稿（ppt/四人答辩讲稿.md）与 PPT 逐页演讲者备注。"""
import json
from math import expm1
import pandas as pd
from team import GROUP, TEAM, PROJECT, VIDEO


def write_talk(prs, root):
    folder = root / "outputs" / "metrics"

    def summary(prefix):
        path, = folder.glob(prefix + "_*.json")
        return json.loads(path.read_text(encoding="utf-8"))

    def data(name):
        return pd.read_csv(folder / (name + ".csv"))

    prep, eda, reg, cls = map(summary, ["01", "02", "03", "04"])
    year = data("annual_weather_emission_decomposition").iloc[-1]
    gam = next(a for a in reg["task_r1_attribution_models"] if a["model"].startswith("GAM"))
    win = next(a for a in reg["task_r2_nextday_forecast"] if a["selected"])
    ordinary = reg["task_r2_nextday_forecast"][0]
    coverage = reg["forecast_interval"]["coverage_by_group"]
    trend = reg["meteorological_normalisation_trends"]["gam_normalised"]
    wald = cls["parallel_wald"]
    lda, _, ordinal, multi = cls["ordinal_models"][:4]
    lda16 = next(row for row in cls["ordinal_models"] if row["model"].startswith("LDA 同特征"))
    iv_comp = data("interval_comparison").set_index(["method", "subset"])
    dec_r5 = data("decision_comparison").query("ratio == 5").set_index("model")
    lr, *others = cls["binary_models"]
    warning = next(row for row in others if row["model"].startswith("GAM-Logit"))
    cost = data("cost_sensitive_thresholds").set_index("cost_ratio_FN_to_FP")
    default, alt, six = [cost.loc[r] for r in (1, 5, 6)]
    a, b, c, d = data("scenario_replay").itertuples()
    station = data("lmm_station_random_effects").set_index("station_cn")
    vignette = station.pct_effect_vs_avg
    diag = reg["lmm_diagnostics"]
    beta_time = data("lmm_ar1_coef_comparison").set_index("feature").loc["time_year", "beta_lmm_ar1"]

    notes = [
        (0, 20, "开场与核心问题", "各位老师好，我们是第 15 组。在城市大气治理中，环境部门常常面临两个现实问题：一是某一年 PM2.5 浓度出现反弹，究竟是天气不利还是减排退坡？二是如何在当天观测结束后，提前一天稳健预警重污染过程？我们基于北京 12 站四年连续观测展开统计建模研究。"),
        (0, 23, "三类任务与时间边界", "为严防未来信息泄漏，我们在同一套面板数据上划分三类任务：第一步用当日实测气象做同日条件归因，量化温湿风效应与站点异质性；第二步对四年经验气候分布积分，做回顾性气象归一化；第三步严格只用预报当日及历史滞后信息预测次日风险。"),
        (0, 35, "数据清洗与无泄漏切分", f"我们将 UCI 十二个国控站的 {prep['total_hourly_rows']:,} 条小时观测聚合成 {prep['total_daily_rows']:,} 个站点日。严格依据国标 GB 3095—2012，日均有效观测满 20 小时方可作为响应标签，共保留 {prep['valid_target_days']:,} 个有效站点日；少于 6 小时的空间因果插补值仅用于历史输入。次日任务按目标日期切分，例如 2016 年 2 月 29 日预测 3 月 1 日已归入跨年测试期，最终锁定 {cls['test_n']:,} 条独立留出样本。"),
        (0, 21, "空间梯度与季节特征", f"探索性分析表明，北京 PM2.5 呈现明显的南高北低空间梯度，单因素方差分析高度显著。右图显示集中供暖季日均浓度为 {eda['regime_tests']['heating_mean']:.1f} 微克每立方米，较非供暖季的 {eda['regime_tests']['non_heating_mean']:.1f} 高出约三成，偏南风时段浓度也是偏北风的 {eda['regime_tests']['south_vs_north_ratio']:.2f} 倍。"),
        (0, 19, "多重共线性特征筛选", f"在完整回归设计矩阵中，露点温度与气温、湿度高度共线，最大方差膨胀因子达 {max(eda['vif_with_dewp'].values()):.1f}。剔除露点并保留物理意义更直接的相对湿度后，最大 VIF 降至 {max(eda['vif_selected'].values()):.2f}，有效提升了回归参数估计的稳定性。"),
        (0, 22, "厚尾变换与序列相关诊断", f"针对原始浓度的强右偏厚尾特征，取对数变换将偏度由 1.85 改善至 -0.26。同时 OLS 站内一阶残差自相关达 {reg['ols_diagnostics']['Residual_ACF1_mean_station']:.3f}，经分站点 Prais–Winsten AR(1) 变换后降至 {diag['AR1_post_ACF1']:.3f}，修正了传统回归对标准误的低估。下面请{TEAM[1][0]}介绍同日建模与气象归一化。"),
        (1, 32, "同日多层级回归对比", f"在同日归因建模中，我们以课程多元线性回归、岭回归和 LASSO 为基准，扩展构建样条广义加性模型与混合效应模型，并用 Duan Smearing 方法还原至原浓度尺度。跨年测试集上 GAM 原尺度判定系数达到 {gam['R2_orig']:.4f}，MAE 降至 {gam['MAE_orig']:.2f} 微克每立方米，在前三年滚动扩窗验证中也一致优于线性基准与过拟合的随机森林。"),
        (1, 31, "温度、湿度与风场", "以东四站为例，固定其他条件后，湿度越高，预测浓度越高。图中没有明确的湿度阈值。右上图显示，风速超过约 3.5 米每秒后曲线回升，置信带也变宽。结合右下图看，西北风区的预测浓度较低，偏南弱风区较高。"),
        (1, 27, "站点混合效应与定量参数", f"通过混合效应模型剥离全市共性气象后，城区东四站相对全网平均偏高 {vignette['东四']:+.2f}%，北部怀柔与定陵分别偏低 {vignette['怀柔']:+.2f}% 和 {vignette['定陵']:+.2f}%，可指导重点片区差异化管控。AR(1) 校正后长期时间系数为 {beta_time:+.4f}/年，对应 1+PM2.5 条件几何均值每年稳步下降 {-expm1(beta_time):.2%}。"),
        (1, 50, "气象归一化与末年反弹分解", f"固定全年历史气候分布后，GAM 归一化月趋势斜率为 {trend['slope']:+.2f} 微克每立方米每年，30 日分块野生自助法 95% 置信区间整体位于负值域，证实长期治理成效显著。针对 2016 至 2017 年度实测均值同比反弹 {year.pm25_obs_yoy:+.2f} 微克每立方米的焦点问题，同月气候基准分解表明，不利天气条件贡献了 {year.weather_yoy:+.2f}，占反弹总量的 57%，同月标准天气下的预测变化仅为 {year.pm25_gam_seasonal_norm_yoy:+.2f}。下面由{TEAM[2][0]}汇报次日预警模型。"),
        (2, 35, "次日重污染二分类预警", f"进入零泄漏次日预警任务，留出年实际重污染占比为 {cls['test_heavy_rate_pct']:.2f}%。GAM-Logit 的跨年 ROC-AUC 达 {warning['ROC_AUC']:.4f}，经典二元 Logistic 基准也达到 {lr['ROC_AUC']:.4f}，且平均精确率更高、Brier 误差更低。核心参数显示，当日对数浓度每升 1 个标准差次日超标优势比达 6.11，风速每升 1 个标准差超标几率下降约七成。"),
        (2, 44, "四档分类与平行线联合检验", f"针对优、良、轻中度、重度四档分类，我们构建保留跨阈值协方差的 7 日 HAC 联合 Wald 检验，统计量达 {wald['wald']:.2f}，校正后 {wald['n_adjusted']} 项特征显著拒绝有序回归的平行线假设。在完全相同的 16 项输入下，放宽该约束使多项 Logistic 宏 F1 由有序模型的 {ordinal['Macro_F1']:.3f} 大幅提升至 {multi['Macro_F1']:.3f}（宏 AUC 达最高 {multi['Macro_AUC']:.3f}），而同特征课程基准 LDA 进一步取得最高的 {lda16['Macro_F1']:.3f} 宏 F1 与最优概率评分 RPS {lda16['RPS']:.3f}。"),
        (2, 46, "非对称代价敏感阈值决策", f"在业务预警中漏报重霾的代价远高于误报。设漏报代价为误报的 5 倍，贝叶斯最优阈值由 0.50 下调至六分之一，重污染召回率由 {alt.default_05_recall:.2%} 跃升至 {alt.opt_recall:.2%}，漏报从 {default.FN:.0f} 次减至 {alt.FN:.0f} 次，站点日加权期望损失下降 {alt.cost_reduction_pct:.2f}%，全年报警排班天数由 {default.alert_days:.0f} 天增至 {alt.alert_days:.0f} 天。演示中可切换至第三标签页查看三类模型在同一批样本上的配对损失与分组校准对比。接下来请{TEAM[3][0]}演示交互原型系统。"),
        (3, 70, "原型系统与典型天气回放", f"我们的次日浓度模型经第二年四季度滚动选模与第三年残差校准，选中的岭回归留出年 MAE 为 {win['MAE_orig']:.2f} 微克每立方米，与 OLS 基准的 {ordinary['MAE_orig']:.2f} 的误差均低于持续性基线；按季节与预测水平分 12 组校准后，重污染日覆盖率由 {coverage['above150']['coverage']:.2%} 提升至 {iv_comp.loc[('stratified', 'heavy'), 'coverage']:.2%}。打开历史回放页选择冬季静稳高湿预设，奥体中心在 {a.target_date} 预测均值 {a.prediction:.2f}，重污染概率 {a.p3:.1%} 触发预防性预警，页面底部同步对照 GAM-Logit 概率，次日因冷空气渗透实测降至 {a.PM25_next:.2f}；切换到西北强风预设，预测 {b.prediction:.2f} 与实测 {b.PM25_next:.2f} 高度吻合。"),
        (3, 25, "团队分工与五阶段过程管理", f"本项目由四位成员按数据工程、同日归因、次日预警与交互集成四模块协同完成，工作量均衡。第 12 至 15 周通过五阶段里程碑与四轮交叉代码复审，排查纠正了露点高共线性与跨年目标日切分边界问题，第 16 周完成 16 项自动化测试校验与开源归档，并在界面开发与排版中规范记录了 AI 工具的辅助边界。"),
        (3, 30, "核心结论与系统改进方向", f"总结全文，本项目实现了空间热点识别、长期气象归一化考核与代价敏感分级预警的完整落地。针对单一校准年下全局区间重污染日覆盖率偏低（{coverage['above150']['coverage']:.2%}）及 12 组分层校准在春季的样本权衡，下一步我们将引入多年份滚动自适应共形预测，并接入实时数值天气预报接口提升极端转折日预警精度。汇报完毕，感谢各位老师，欢迎提问指正！"),
    ]
    assert len(prs.slides) == len(notes)

    def clock(s):
        return f"{s // 60:02d}:{s % 60:02d}"

    lines = [
        "# " + GROUP + " · 北京空气质量建模答辩讲稿",
        "",
        "",
        f"[项目开源仓库]({PROJECT}) · [系统演示视频]({VIDEO})",
        "",
        "现场演示准备：答辩前在项目根目录执行 `python -m streamlit run code/app.py`，预加载“次日预警与代价决策”与“历史回放与情景模拟”视图；离线备份视频位于 `video/demo.mp4`。",
    ]
    elapsed, previous = 0, -1
    for i, (slide, (speaker, duration, theme, body)) in enumerate(zip(prs.slides, notes), 1):
        name, sid, role, *_ = TEAM[speaker]
        if previous != speaker:
            lines.extend(["", f"## {name} · {sid} · {role}"])
            previous = speaker
        title = f"{clock(elapsed)}–{clock(elapsed + duration)}　P{i}　{theme}"
        elapsed += duration
        slide.notes_slide.notes_text_frame.text = f"{name}　{title}\n{body}"
        lines.extend(["", f"### {title}", "", body])
    lines[2] = f"四人分段总计时 {clock(elapsed)}（每位成员约 2 分 05 秒至 2 分 20 秒），10 分钟答辩时限内预留 {600 - elapsed} 秒用于现场原型滑块交互与页面切换。讲稿已同步写入 PPT 逐页备注。"
    lines.extend([
        "",
        "## 五分钟现场问答（Q&A）核心备忘",
        "",
        f"- **为什么次日浓度选了岭回归而非树模型？** 严格按第二年四季度滚动扩窗的原尺度加权 MAE 选模，岭回归（{win['validation_MAE']:.2f}）优于 OLS（{ordinary['validation_MAE']:.2f}）和梯度提升树（40.97），在跨年留出集上也比提升树低 3.27 μg/m³。",
        "- **图 5(b) 为什么标量风速大于 3.5 m/s 时曲线会向上弯折？** 因为模型同时包含二维风矢量张量积 `te(u,v)`，持续西北大风的清洁效应已由 `te(u,v)` 吸收；固定近似为零的平均风矢量而标量风速很大，物理上对应冷暖锋面风向剧烈切变或春季沙尘过境日。",
        "- **表 4 中为什么连续四年的天气贡献项（F − N）水平值都为负？** 对数模型指数还原后，同历月非气象基线与气象乘子存在负经验协方差（加权均值 -4.954 μg/m³），水平值为负代表实际天气拟合均值低于独立重排的同月标准期望，跨年比较应看相邻两年的同比差值（末年天气同比恶化 +2.99 μg/m³）。",
        "- **冬季案例中概率最高的档位是轻中度污染，为什么仍触发重污染预警？** 四档类别展示概率众数，而应急预警决策只看第四档（>150 μg/m³）概率（36.2%）是否超过 `r=5` 下的贝叶斯最优阈值（16.7%）。",
        f"- **为什么预警页主推 GAM-Logit，而历史回放页使用岭回归经验分布？两者判定不一致怎么办？** 岭回归经验分布能在一套概率分布内自洽输出连续均值、分位区间与四档概率，适合单站点情景推演；但在覆盖 {int(cost.loc[5, 'target_days'])} 个有效目标日期的 {cls['test_n']:,} 条站点日记录的配对损失对比中，`r=5` 时专用分类器 GAM-Logit（漏报 {int(dec_r5.loc['GAM-Logit', 'FN'])}、损失 {int(dec_r5.loc['GAM-Logit', 'loss'])}）与二元 Logistic（漏报 {int(dec_r5.loc['Logistic', 'FN'])}、损失 {int(dec_r5.loc['Logistic', 'loss'])}）的加权损失低于岭回归分布预警（损失 {int(dec_r5.loc['Ridge', 'loss'])}，存在 {int(dec_r5.loc['Ridge', 'disagree_gam'])} 站日差异）。因此原型在预警页第三标签页提供逐条差异核查，并在回放页底部同步并列展示同一站点日的 GAM-Logit 与 Logistic 概率。",
        "- **留出年为什么有效日是 363 天而不是 365 天？** 2016 年 9 月 6 日与 7 日全市 12 站的有效观测时长均不足国标要求的 20 小时，按统一无泄漏质量门禁排除在评分标签之外。",
    ])
    (root / "ppt" / "四人答辩讲稿.md").write_text("\n".join(lines) + "\n", encoding="utf8")
