"""四人讲稿与每页备注使用同一份文本。"""
import json
import pandas as pd
from team import GROUP, TEAM, PROJECT, VIDEO, wind_examples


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
    ordinary = reg["task_r2_nextday_forecast"][0]
    north,south = wind_examples(reg)
    same_lda = next(x for x in cls["ordinal_models"] if x["model"]=="LDA 同特征 (16 项)")
    decisions = data("decision_comparison").query("ratio == 5").set_index("model")
    plain, gl, ridge = [decisions.loc[k] for k in ("Logistic","GAM-Logit","Ridge")]
    strat = data("interval_comparison").query("method == 'stratified'").set_index("subset")
    notes = [
        (0,20,"研究问题","各位老师好，我们是第 15 组。假设今天北京的细颗粒物浓度很高，明天要不要发出预警？如果某一年全市平均浓度回升，又有多少可以用天气解释？我们用同一组监测资料回答这两个问题。"),
        (0,23,"三种任务","第一步用当天气象估计当天浓度，研究天气和站点差异。第二步固定天气分布，回看四年的变化。第三步只用预报当日和更早的记录预测次日。时间边界决定了每个模型能够回答什么。"),
        (0,35,"样本边界",f"北京十二个监测站从 2013 年 3 月开始连续记录四年。我们把 {prep['total_hourly_rows']:,} 条小时记录聚合成 {prep['total_daily_rows']:,} 个站点日。日均浓度至少要有二十小时有效观测才可作目标，插补只用在输入端。比如 2016 年 2 月 29 日预测 3 月 1 日，标签已经进入测试年度，因此这条记录不能用于训练。最终有 {cls['test_n']:,} 条次日测试记录。"),
        (0,21,"站点与季节",f"左图的黑点是各站均值，箱体是中间一半的观测。右图显示，近似采暖季的日均浓度是 {eda['regime_tests']['heating_mean']:.1f}，其他时段是 {eda['regime_tests']['non_heating_mean']:.1f}，单位都是微克每立方米。气温、风和湿度也会变化，不能把全部差异都归因于采暖。"),
        (0,19,"共线性",f"我们按完整回归公式检查共线性。移除露点后，最大方差膨胀因子仍有 {max(eda['vif_selected'].values()):.2f}。气温与季节同步变化，单看气温的系数容易高估它的独立作用。"),
        (0,22,"时间相关",f"相邻两天的空气质量往往相关。我们按站点和真实日历间隔处理残差。图中变换后的一阶相关降至 {diag['AR1_post_ACF1']:.3f}。其他滞后阶数也需要检查。下面由{TEAM[1][0]}介绍同日模型和长期趋势。"),
        (1,32,"同日估计",f"左图横轴是对数尺度上的拟合表现。还原到浓度尺度后，样条模型的留出年决定系数为 {gam['R2_orig']:.3f}，平均绝对误差是 {gam['MAE_orig']:.2f} 微克每立方米。由于这里使用了当天气象，它不能代表提前一天预报的水平。右图的两次扩窗验证均在训练期以内进行。"),
        (1,31,"风场与样条",f"左上和左下图展示固定参考条件后的湿度和气温关联。右上图中，平均风速和风向分量、静风占比会共同变化。右下图按训练记录平均其他输入的影响，再用相近风矢量估计风速和静风比例。看东西分量接近零的位置，南北分量从负一到正一附近，拟合浓度从 {north[2]:.2f} 变为 {south[2]:.2f} 微克每立方米。这个对比包含多种风场条件的共同变化。"),
        (1,27,"站点偏离",f"现在比较相同气象条件下的站点。东四相对偏离 {vignette['东四']:+.2f}%，怀柔为 {vignette['怀柔']:+.2f}%。这是随机截距折算的相对差异，和前面的原始均值含义不同。条件组内相关系数为 {diag['conditional_ICC']:.2%}，剩余方差无法笼统归到天气。"),
        (1,50,"长期趋势",f"固定全年气候分布后，样条模型的年斜率为 {trend['slope']:+.2f} 微克每立方米。不同平滑设定下方向一致，幅度和剩余季节波动有差异。看右边最后一年，同月气候基准下观测均值同比增加 {year.pm25_obs_yoy:.2f}，其中标准天气预测变化 {year.pm25_gam_seasonal_norm_yoy:+.2f}，天气差 {year.weather_yoy:+.2f}，另有 {year.unexplained_yoy:+.2f} 没有被解释。即使校正了观测天气，仍有未测因素。下面由{TEAM[2][0]}讲次日分类。"),
        (2,28,"重污染概率",f"留出年有 {cls['test_heavy_rate_pct']:.2f}% 的站点日超过一百五十。两种逻辑回归的 AUC 都在零点九二左右，差值区间跨过零。普通模型的平均精确率更高、Brier 分数更低。换成实际报警任务，结论还取决于我们能接受多少次误报。"),
        (2,34,"四档比较",f"有序模型要求跨越三个阈值时斜率相同。联合检验考虑各阈值之间及相邻日期的相关性，校正后有 {wald['n_adjusted']} 项提示差异。保持十六项输入一致，线性判别分析的宏 F1 是 {same_lda['Macro_F1']:.3f}，多项模型是 {multi['Macro_F1']:.3f}。判别分析的等级概率评分也更好，多项模型的宏 AUC 略高。"),
        (2,33,"代价取舍",f"假设一次漏报相当于五次误报，报警阈值就是六分之一。和零点五相比，样条模型少漏报 {default.FN-alt.FN:.0f} 次，但报警天数增至 {alt.alert_days:.0f} 天。把滑块调到六，漏报减至 {six.FN:.0f} 次，需要复核的日期增加到 {six.alert_days:.0f} 天。现在回到五，比较三种模型。"),
        (2,30,"同一阈值比较",f"同样的阈值，样条模型比普通逻辑回归少漏报 {plain.FN-gl.FN:.0f} 次，多误报 {gl.FP-plain.FP:.0f} 次，按五倍代价计算，损失反而多 {gl.loss-plain.loss:.0f}。岭回归从预测浓度分布推算概率，与样条模型有 {ridge.disagree_gam:.0f} 次判断不同。下面由{TEAM[3][0]}演示一个站点。"),
        (3,70,"系统回放",f"次日预报按第二年四个季度选型，第三年校准。岭回归末年平均绝对误差为 {win['MAE_orig']:.2f}，普通最小二乘为 {ordinary['MAE_orig']:.2f}。打开冬季预设，奥体中心 {a.target_date} 的预测均值为 {a.prediction:.2f}，低于一百五十，但超标概率是 {a.p3:.1%}，高于六分之一，仍然报警。实测 {a.PM25_next:.2f}，这是误报。再切换西北强风，预测 {b.prediction:.2f}，实测 {b.PM25_next:.2f}。看左边的表，按季节和预报水平分组后，重污染日覆盖率提高到 {strat.loc['heavy'].coverage:.2%}，但区间也变宽了。春季反而降至 {strat.loc['spring'].coverage:.2%}。"),
        (3,25,"分工与进度",f"彭奕尊负责数据与统筹，徐佳咏分析天气与趋势，刘梓涵负责预报和分类，我负责交互与展示。改用目标日切分后，留出集有 {cls['test_n']:,} 条记录。随后我们加入四折验证和四组回放。项目使用 Codex 编写程序和整理展示材料。"),
        (3,30,"结论",f"回到开头的问题，提前一天能识别多少重污染？在漏报代价为五倍的假设下，我们识别了 {alt.opt_recall:.1%}，代价是更多误报。重污染日的浓度区间覆盖率只有 {coverage['above150']['coverage']:.2%}。分组校准仍会漏掉不少高值。下一步用新年份检验春季覆盖率和极端日区间宽度。谢谢各位老师，欢迎提问。"),
    ]
    assert len(prs.slides)==len(notes)
    def clock(s):
        return f"{s//60:02d}:{s%60:02d}"
    lines = ["# "+GROUP+" · 北京空气质量建模答辩讲稿","",
             "全程约 8 分 50 秒，预留 70 秒切换页面和处理现场操作。讲稿页码与 PPT 一致。","",
             f"[项目代码]({PROJECT}) · [字幕演示]({VIDEO})","",
             "演示前在项目根目录运行 `python -m streamlit run code/app.py`。预先打开代价页和历史回放页。无 Python 时，直接打开 ppt/预警回放.html。若浏览器无法运行，视频 01:20 展示调阈值，01:46 比较模型，02:06 开始站点回放。"]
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
        f"- **为什么改用岭回归？** 验证 MAE 由普通最小二乘的 {ordinary['validation_MAE']:.2f} 降到 {win['validation_MAE']:.2f}。留出年只相差约 {ordinary['MAE_orig']-win['MAE_orig']:.2f}，两种方法表现接近。",
        "- **为什么全年只比较 363 天？** 2016 年 9 月 6 日和 7 日，12 站的有效小时数都不足 20，小组将这两天排除在评分之外。",
        "- **为什么没有选树模型？** 浓度模型比较第二年四个季度合并的原尺度 MAE，留出年只评分。详见 forecast_rolling_cv.csv。",
        "- **为什么天气项可以连续四年为负？** 标准化将同月天气重新组合，实际天气与其他项相关。逐月经验协方差可核对平均差额。",
        "- **概率最高一档没有超标，为什么仍报警？** 四档取概率最大的类别，预警则只看第四档概率是否达到代价阈值。",
        f"- **唐独彪 · 分组校准用了测试标签吗？** 切点和误差分位数只来自第三年。末年实测用于评分。分组前后总体覆盖率为 {coverage['all']['coverage']:.2%} 和 {strat.loc['all'].coverage:.2%}。这项补充分析在查看原结果后提出，仍需新年份验证。",
        f"- **刘梓涵 · 为什么选 GAM-Logit 展示？** 它能演示阈值与漏报的关系。r=5 时普通 Logistic 的损失是 {plain.loss:.0f}，样条模型为 {gl.loss:.0f}，前者较低，后者少漏报 {plain.FN-gl.FN:.0f} 次。",
        "- **徐佳咏 · 气象归一化的年斜率能否表示减排量？** 只能描述标准化后的浓度趋势，排放、区域输送和监测变化仍混合在一起。",
        "- **彭奕尊 · 低于 20 小时的记录为什么还在表里？** 输入与评分分开处理，不足 6 小时才补齐输入，少于 20 小时一律不作目标。",
        "", "## 现场切换", "",
        "1. P3 展示清洗前后，选一次不足 6 小时的记录。保留 15 秒。",
        "2. P13–14 把代价比从 5 调至 6，再调回 5。保留 20 秒。",
        "3. P15 先回放冬季和西北风案例，再点“下一条分歧”或展开预警对照表。保留 25 秒。",
        "4. 另留 10 秒切换窗口。第 16 周四人按组号到场，答辩前由一人提交 ZIP 并查看 Canvas 回执。"])
    (root/"ppt"/"四人答辩讲稿.md").write_text("\n".join(lines)+"\n",encoding="utf8")
