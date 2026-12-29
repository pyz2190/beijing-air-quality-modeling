"""四人讲稿与每页备注使用同一份文本。"""
import json
import pandas as pd
from team import GROUP, TEAM, PROJECT, VIDEO


def write_talk(prs, root):
    folder = root/"outputs"/"metrics"
    def summary(prefix):
        path, = folder.glob(prefix+"_*.json")
        return json.loads(path.read_text(encoding="utf-8"))
    def data(name):
        return pd.read_csv(folder/(name+".csv"))
    prep, eda, reg, cls = map(summary,["01","02","03","04"])
    year = data("annual_weather_emission_decomposition").iloc[-1]
    gam = next(a for a in reg["task_r1_attribution_models"] if a["model"].startswith("GAM"))
    win = next(a for a in reg["task_r2_nextday_forecast"] if a["selected"])
    coverage = reg["forecast_interval"]["coverage_by_group"]
    trend = reg["meteorological_normalisation_trends"]["gam_normalised"]
    wald = cls["parallel_wald"]
    lda, _, ordinal, multi = cls["ordinal_models"][:4]
    lr, *others = cls["binary_models"]
    warning = next(row for row in others if row["model"].startswith("GAM-Logit"))
    cost = data("cost_sensitive_thresholds").set_index("cost_ratio_FN_to_FP")
    default, alt, six = [cost.loc[r] for r in (1,5,6)]
    a,b,c,d = data("scenario_replay").itertuples()
    station = data("lmm_station_random_effects").set_index("station_cn")
    vignette = station.pct_effect_vs_avg
    diag = reg["lmm_diagnostics"]
    notes = [
        (0,20,"研究问题","各位老师好，我们是第 15 组。假设今天北京的细颗粒物浓度很高，明天要不要发出预警？如果某一年全市平均浓度回升，又有多少可以用天气解释？我们用同一组监测资料回答这两个问题。"),
        (0,23,"三种任务","第一步用当天气象估计当天浓度，研究天气和站点差异。第二步固定天气分布，回看四年的变化。第三步只用预报当日和更早的记录预测次日。时间边界决定了每个模型能够回答什么。"),
        (0,35,"样本边界",f"北京十二个监测站从 2013 年 3 月开始连续记录四年。我们把 {prep['total_hourly_rows']:,} 条小时记录聚合成 {prep['total_daily_rows']:,} 个站点日。日均浓度至少要有二十小时有效观测才可作目标，插补只用在输入端。比如 2016 年 2 月 29 日预测 3 月 1 日，标签已经进入测试年度，因此这条记录不能用于训练。最终有 {cls['test_n']:,} 条次日测试记录。"),
        (0,21,"站点与季节",f"左图每个点是一座站的观测均值。右图显示，近似采暖季的日均浓度是 {eda['regime_tests']['heating_mean']:.1f}，其他时段是 {eda['regime_tests']['non_heating_mean']:.1f}，单位都是微克每立方米。气温、风和湿度也会变化，不能把全部差异都归因于采暖。"),
        (0,19,"共线性",f"我们按完整回归公式检查共线性。移除露点后，最大方差膨胀因子仍有 {max(eda['vif_selected'].values()):.2f}。一个原因是温度和季节同时变化，所以要谨慎解释单项系数。"),
        (0,22,"时间相关",f"相邻两天的空气质量往往相关。我们按站点和真实日历间隔处理残差。图中变换后的一阶相关降至 {diag['AR1_post_ACF1']:.3f}。其他滞后阶数也需要检查。下面由{TEAM[1][0]}介绍同日模型和长期趋势。"),
        (1,32,"同日估计",f"左图横轴是对数尺度上的拟合表现。还原到浓度尺度后，样条模型的留出年决定系数为 {gam['R2_orig']:.3f}，平均绝对误差是 {gam['MAE_orig']:.2f} 微克每立方米。由于这里使用了当天气象，它不能代表提前一天预报的水平。右图的两次扩窗验证均在训练期以内进行。"),
        (1,31,"风场与样条","左上和左下图展示固定参考条件后的湿度和气温关联。右上图中，平均风速和风向分量、静风占比会共同变化。右下图按训练记录平均其他输入的影响，再用相近风矢量估计风速和静风比例。颜色差异可以用来读模型预测，不能独立识别污染物来自哪里。"),
        (1,27,"站点偏离",f"现在比较相同气象条件下的站点。东四相对偏离 {vignette['东四']:+.2f}%，怀柔为 {vignette['怀柔']:+.2f}%。这是随机截距折算的相对差异，和前面的原始均值含义不同。条件组内相关系数为 {diag['conditional_ICC']:.2%}，剩余方差无法笼统归到天气。"),
        (1,50,"长期趋势",f"固定全年气候分布后，样条模型的年斜率为 {trend['slope']:+.2f} 微克每立方米。不同平滑设定下方向一致，幅度和剩余季节波动有差异。看右边最后一年，同月气候基准下观测均值同比增加 {year.pm25_obs_yoy:.2f}，其中标准天气预测变化 {year.pm25_gam_seasonal_norm_yoy:+.2f}，天气差 {year.weather_yoy:+.2f}，另有 {year.unexplained_yoy:+.2f} 没有被解释。即使校正了观测天气，仍有未测因素。下面由{TEAM[2][0]}讲次日分类。"),
        (2,35,"重污染概率",f"留出年有 {cls['test_heavy_rate_pct']:.2f}% 的站点日超过一百五十。样条逻辑回归的 AUC 是 {warning['ROC_AUC']:.4f}，普通逻辑回归是 {lr['ROC_AUC']:.4f}。按七日块配对重抽，两者差值区间跨过零。普通模型的平均精确率更高、Brier 分数更低，因此没有足够证据称样条模型在所有指标上领先。"),
        (2,44,"四档比较",f"有序模型要求跨越三个阈值时使用相同斜率。我们保留跨阈值协方差，按日合并各站得分，并考虑时间相关。校正后有 {wald['n_adjusted']} 项提示斜率差异。在相同十六项输入下，多项模型的宏 F1 是 {multi['Macro_F1']:.3f}，有序模型是 {ordinal['Macro_F1']:.3f}。使用更广特征的线性判别分析达到 {lda['Macro_F1']:.3f}，但多项模型的等级概率评分更好。所以选型要看任务关注分类准确性还是概率质量。"),
        (2,46,"代价取舍",f"假设漏报一次的代价是误报的五倍。概率准确时，只要超过六分之一，发出预警的期望损失更低。与零点五阈值相比，漏报从 {default.FN:.0f} 降为 {alt.FN:.0f}，误报从 {default.FP:.0f} 增为 {alt.FP:.0f}。加权损失减少 {alt.cost_reduction_pct:.2f}%，这是按站点日计的假设损失。演示时把滑块调到六，召回率成为 {six.opt_recall:.1%}，精确率为 {six.opt_precision:.1%}。接下来由{TEAM[3][0]}演示历史回放。"),
        (3,70,"系统回放",f"次日浓度模型用第二年四个季度扩窗选型，第三年校准误差。选中的岭回归在末年的平均绝对误差为 {win['MAE_orig']:.2f}。打开沙盘，选择冬季静稳高湿。图里是 {a.target_date} 的预测。均值为 {a.prediction:.2f}，超过一百五十的概率为 {a.p3:.1%}，高于六分之一，所以触发预警。实测只有 {a.PM25_next:.2f}，这是一次误报。再选西北强风，预测 {b.prediction:.2f}，实测 {b.PM25_next:.2f}。四档概率、均值和区间来自同一组预测样本。手动修改天气后系统隐藏实测评分，因为历史并没有发生在这些假设条件下。"),
        (3,25,"分工与复核","我们分别负责数据和统筹、同日回归与趋势、次日分类与预测、原型和展示。代码修改、测试、字幕和文字整理使用了生成式 AI。逐条预测表可以复算错误数量，年度表可以检查三个分量是否相加等于观测变化。"),
        (3,30,"结论",f"最后强调三个限制。同日误差和次日误差不能混用，气象归一化不能直接识别政策效果，减少漏报也会带来更多误报。尤其要注意，实际重污染日的区间覆盖率只有 {coverage['above150']['coverage']:.2%}。现阶段适合用于教学，后续应在独立年份检验分层校准。感谢各位老师，欢迎提问。"),
    ]
    assert len(prs.slides)==len(notes)
    def clock(s):
        return f"{s//60:02d}:{s%60:02d}"
    lines = ["# "+GROUP+" · 北京空气质量建模答辩讲稿","",
             "全程约 8 分 50 秒，预留 70 秒切换页面和处理现场操作。讲稿页码与 PPT 一致。","",
             f"[项目代码]({PROJECT}) · [字幕演示]({VIDEO})","",
             "演示前在项目根目录运行 `python -m streamlit run code/app.py`。预先打开代价页和沙盘，离线备份为 video/demo.mp4。"]
    elapsed, previous = 0,-1
    for i,(slide,(speaker,duration,theme,body)) in enumerate(zip(prs.slides,notes),1):
        name,sid,role,*_ = TEAM[speaker]
        if previous != speaker:
            lines.extend(["",f"## {name} · {sid} · {role}"])
            previous = speaker
        title = f"{clock(elapsed)}–{clock(elapsed+duration)}　P{i}　{theme}"
        elapsed += duration
        slide.notes_slide.notes_text_frame.text = f"{name}　{title}\n{body}"
        lines.extend(["",f"### {title}","",body])
    lines[2] = f"按页计时共 {clock(elapsed)}，十分钟内另留 {600-elapsed} 秒切换页面与现场操作。每页讲稿也收录在答辩稿备注中。"
    lines.extend(["","## 五分钟问答备忘","",
        "- **为什么没有选树模型？** 浓度模型比较第二年四个季度合并的原尺度 MAE，留出年只评分。详见 forecast_rolling_cv.csv。",
        "- **为什么天气项可以连续四年为负？** 标准化将同月天气重新组合，实际天气与其他项相关。逐月经验协方差可核对平均差额。",
        "- **概率最高一档没有超标，为什么仍报警？** 四档取概率最大的类别，预警则只看第四档概率是否达到代价阈值。",
        "- **为什么没有按测试覆盖率把区间加宽？** 这样会消耗独立测试年。下一轮需在新的训练期校准，再以未来数据评分。"])
    (root/"ppt"/"四人答辩讲稿.md").write_text("\n".join(lines)+"\n",encoding="utf8")
