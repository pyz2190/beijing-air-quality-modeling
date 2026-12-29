"""录制本机 Streamlit 原型交互演示视频与内嵌中文字幕（生成 video/demo.mp4 与 video/demo.srt）。"""
import csv
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont
import imageio_ffmpeg
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "video"
MET = ROOT / "outputs" / "metrics"
FPS = 12
W, H, SCREEN = 1600, 900, 780


def read_csv(file):
    with (MET / file).open(encoding="utf-8-sig") as fp:
        return list(csv.DictReader(fp))


def font(size, bold=False):
    face = "msyhbd.ttc" if bold else "msyh.ttc"
    return ImageFont.truetype(os.getenv("DEMO_FONT", "C:/Windows/Fonts/" + face), size)


def stamp(seconds):
    return f"00:{seconds // 60:02d}:{seconds % 60:02d},000"


class Screen:
    """浏览器实录器：平滑渲染光标轨迹、页面滚动与底部双行硬字幕。"""
    def __init__(self, page, pipe):
        self.page, self.pipe = page, pipe
        self.x, self.y = 1518, 51
        self.t = 0
        self.captions = []
        self.frame = 0
        self.surface = Image.new("RGB", (W, H), "#102942")
        self.cursor = Image.new("RGBA", (44, 44))
        draw = ImageDraw.Draw(self.cursor)
        draw.ellipse((1, 1, 42, 42), fill=(12, 157, 139, 65), outline=(9, 138, 126, 225), width=2)
        draw.ellipse((14, 14, 29, 29), fill="#00766E", outline="white", width=2)
        self.shot()

    def shot(self):
        self.bitmap = Image.open(BytesIO(self.page.screenshot())).convert("RGB")

    def send(self, n=1):
        self.surface.paste(self.bitmap, (0, 0))
        self.surface.paste(self.cursor, (int(self.x) - 22, int(self.y) - 22), self.cursor)
        raw = self.surface.tobytes()
        for _ in range(n):
            self.pipe.write(raw)
        self.frame += n

    def move(self, x, y, count=12):
        a, b = self.x, self.y
        for step in range(1, count + 1):
            u = step / count
            u = u * u * (3 - 2 * u)
            self.x, self.y = a + (x - a) * u, b + (y - b) * u
            self.page.mouse.move(self.x, self.y)
            self.send()

    def scroll(self, y):
        main = self.page.locator('[data-testid="stMain"]')
        old = main.evaluate("node=>node.scrollTop")
        for i in range(1, 14):
            u = i / 13
            main.evaluate("(node,y)=>node.scrollTop=y", old + (y - old) * u * u * (3 - 2 * u))
            self.shot()
            self.send()

    def choose(self, value):
        obj = self.page.get_by_text(value, exact=True).filter(visible=True).first
        obj.wait_for(state="visible")
        rect = obj.bounding_box()
        self.move(rect["x"] + rect["width"] * 0.5, rect["y"] + rect["height"] * 0.5)
        self.send(3)
        obj.click()
        self.page.wait_for_timeout(900)
        self.shot()
        self.send(3)

    def scene(self, section, top, sub, seconds=9):
        if self.t:
            self.finish()
        k = len(self.captions) + 1
        print(k, section, top, flush=True)
        self.captions.append(f"{k}\n{stamp(self.t)} --> {stamp(self.t + seconds)}\n{top}\n{sub}\n")
        self.t += seconds
        dc = ImageDraw.Draw(self.surface)
        dc.rectangle((0, SCREEN, W, H), fill="#102942")
        dc.rectangle((0, SCREEN, 10, H), fill="#1AD3BA")
        dc.text((44, 804), f"第 15 组    /    {k:02d}", font=font(19), fill="#9BB9D1")
        dc.text((43, 838), section, font=font(25, True), fill="#62E0CD")
        dc.line((245, 805, 245, 878), fill="#49637B", width=2)
        for text, y, sz, col in [(top, 795, 31, "white"), (sub, 845, 25, "#C3D8EC")]:
            f = font(sz, y == 795)
            assert dc.textlength(text, font=f) < 1290, text
            dc.text((280, y), text, font=f, fill=col)

    def finish(self):
        wait = self.t * FPS - self.frame
        assert wait > 0
        self.send(wait)


def record(page, pipe):
    page.goto("http://127.0.0.1:" + os.getenv("DEMO_PORT", "8501"), wait_until="domcontentloaded")
    page.get_by_text("站址平均风速 (m/s)", exact=True).first.wait_for()
    page.wait_for_timeout(1500)
    r = Screen(page, pipe)
    a, b, c, d = read_csv("scenario_replay.csv")
    costs = read_csv("cost_sensitive_thresholds.csv")
    year = read_csv("annual_weather_emission_decomposition.csv")[-1]
    result = json.loads((MET / "03_regression_summary.json").read_text(encoding="utf-8"))
    prep = json.loads((MET / "01_data_prep_summary.json").read_text(encoding="utf-8"))
    gam = next(m for m in result["task_r1_attribution_models"] if m["model"].startswith("GAM"))
    chosen = next(m for m in result["task_r2_nextday_forecast"] if m["selected"])
    linear = result["task_r2_nextday_forecast"][0]
    cv = result["forecast_interval"]["coverage_by_group"]
    trend = result["meteorological_normalisation_trends"]["gam_normalised"]

    r.scene("研究问题", "如何剥离天气波动评估治理趋势，并提前一天预警重污染？",
            "基于北京 12 个国控监测站 2013.03–2017.02 四年连续观测构建原型系统。", 8)
    r.move(1073, 213, 19)
    r.scene("数据底座", f"{prep['total_hourly_rows']:,} 条小时记录聚合为 {prep['total_daily_rows']:,} 个站点日。",
            f"依据国标筛选 {prep['valid_target_days']:,} 个满 20 小时有效目标日，呈现南高北低空间梯度。")
    r.scroll(262)
    r.choose("4 年日均 PM2.5 (μg/m³)")
    r.move(1130, 368)
    r.scene("空间效应", "切换至 LMM 空间随机效应，比较相同气象条件下的局地偏离。",
            "城区东四站正偏离 +7.8%，北部怀柔与定陵负偏离显著，支撑重点片区精细管控。")
    r.choose("LMM 空间随机效应偏离 (%)")
    r.move(900, 464)
    r.scene("预处理核验", f"少于 6 小时的 {prep['low_valid_hours_replaced']} 个站点日实施空间分层因果插补。",
            f"插补值仅用于构造历史滞后输入，不足 20 小时的 {prep['invalid_target_days']} 条记录严格移出评分。")
    r.choose("数据清洗与模型诊断")
    r.scroll(143)
    r.move(1116, 691)
    r.scene("极值与稳健性", f"IQR 准则检出 {prep['outlier_summary']['count_above_IQR_fence']} 个高浓度重霾日并予以完整保留。",
            f"按训练期 99.5% 分位数缩尾重估后，同日 GAM 长期时间斜率仅变化 {result['winsor995_sensitivity']['diff_pct']:.2f}%。", 8)
    r.choose("至少 20 小时")
    r.move(734, 663)
    r.scene("共线性诊断", "剔除露点温度 DEWP 后，最大 VIF 由 145.0 大幅降至 25.14。",
            "高湿与静稳占比呈显著正相关，风速增强则显著促进颗粒物扩散清除。")
    r.scroll(77)
    r.choose("VIF 共线性与相关矩阵")
    r.move(764, 530)
    r.scene("滚动选模", f"次日岭回归四季度扩窗验证 MAE 为 {chosen['validation_MAE']:.2f}，OLS 基准为 {linear['validation_MAE']:.2f}。",
            f"跨年留出集上两者 MAE 分别为 {chosen['MAE_orig']:.2f} 与 {linear['MAE_orig']:.2f} 微克每立方米，均优于提升树。", 9)
    r.choose("次日选模")
    r.scroll(143)
    r.move(1006, 641)
    r.scene("气象归一化", f"固定全年历史气候分布后，GAM 归一化月趋势斜率为 {trend['slope']:+.2f} 微克每立方米/年。",
            "剥离年际气象扰动后呈现稳健下降趋势，30 日分块自助法区间整体显著为负。")
    r.choose("气象归一化与年度变化")
    r.scroll(18)
    r.move(742, 236)
    r.scene("反弹归因分解", f"2016–2017 末年实测浓度同比回升 {float(year['pm25_obs_yoy']):.2f} 微克每立方米。",
            f"同月标准天气预测变化仅 {float(year['pm25_gam_seasonal_norm_yoy']):+.2f}，不利气象项贡献 {float(year['weather_yoy']):+.2f}（占 57%），残差 {float(year['unexplained_yoy']):+.2f}。")
    r.scroll(698)
    r.move(428, 188)
    r.scene("次日重污染预警", "GAM-Logit 跨年预警 ROC-AUC 达 0.9214，支持非对称代价阈值优化。",
            "当漏报代价为误报的 5 倍时，贝叶斯最优阈值由 0.50 下调至六分之一（0.167）。")
    r.choose("次日预警与代价决策")
    r.scroll(63)
    slider = page.locator('input[type="range"]').first
    box = slider.bounding_box()
    r.move(box["x"] + box["width"] * 4 / 9, box["y"] + box["height"] / 2)
    r.scene("动态代价调节", "将漏报代价比从 5 倍调高至 6 倍，最优触发阈值相应降至七分之一。",
            f"重污染漏报由 {costs[4]['FN']} 次进一步减至 {costs[5]['FN']} 次，站点日误报由 {costs[4]['FP']} 次增至 {costs[5]['FP']} 次。")
    slider.press("ArrowRight")
    page.get_by_text(f"漏报 {costs[5]['FN']}", exact=True).first.wait_for()
    page.wait_for_timeout(600)
    r.shot()
    r.move(1160, 435, 15)
    r.scene("值班排班量化", f"代价比为 6 时，留出年至少一站触发预警的日期为 {costs[5]['alert_days']} 天。",
            f"在 {costs[5]['target_days']} 个有效评估日中，有 {costs[5]['six_station_days']} 天出现至少六站区域联动报警，便于统筹排班。", 8)
    r.move(810, 528)
    counts = {row["model"]: row for row in read_csv("decision_comparison.csv") if row["ratio"] == "5"}
    intervals = {(row["method"], row["subset"]): float(row["coverage"]) for row in read_csv("interval_comparison.csv")}
    r.scene("跨模型对照", f"调回 5 倍代价：二元 Logistic 漏报 {counts['Logistic']['FN']} 次，GAM-Logit 漏报 {counts['GAM-Logit']['FN']} 次。",
            f"两类逻辑回归损失均显著低于岭回归分布（后者与 GAM-Logit 存在 {counts['Ridge']['disagree_gam']} 次判定差异）。", 9)
    slider.press("ArrowLeft")
    page.get_by_text(f"漏报 {costs[4]['FN']}", exact=True).first.wait_for()
    r.choose("预警对照与区间校准")
    r.scroll(84)
    r.move(1158, 419)
    r.scene("分层区间校准", f"季节×预测水平 12 组校准将重污染日覆盖率由 {intervals['pooled', 'heavy']:.2%} 升至 {intervals['stratified', 'heavy']:.2%}。",
            f"冬季升至 {intervals['stratified', 'winter']:.2%}、Winkler 评分改善；受单年样本量制约春季为 {intervals['stratified', 'spring']:.2%}，两套口径并列参考。", 9)
    r.scroll(345)
    r.move(925, 354)
    r.scene("情景推演沙盘", f"同日条件估计 MAE 为 {gam['MAE_orig']:.2f}，次日预报 MAE 为 {chosen['MAE_orig']:.2f} 微克每立方米。",
            "基于第三年样本外残差校准经验分布，沙盘统一输出次日点预测、分位区间与四档概率。", 9)
    r.choose("历史回放与情景模拟")
    r.scroll(120)
    r.move(1388, 245)
    r.scene("冬季静稳回放", f"冬季静稳高湿过程后，预测次日均值 {float(a['prediction']):.2f}，实测 {float(a['PM25_next']):.2f} 微克每立方米。",
            f"重污染概率达 {float(a['p3']):.1%}（高于 16.7% 阈值）触发预防性预警，次日冷空气渗透带来消散转折。")
    r.scroll(279)
    r.move(1079, 448)
    r.scene("滞后特征溯源", "展开历史输入面板，核查该站前一日及前 3 日、7 日滑动平均浓度。",
            "回放完整保留真实滞后污染本底；手动改动气象参数时自动切换为反事实模拟模式。", 8)
    r.choose("数据来源和历史输入")
    r.move(728, 424)
    scenario_notes = [
        (b, "西北强风清除", f"{b['target_date']} 预测 {float(b['prediction']):.2f}，实测 {float(b['PM25_next']):.2f} 微克每立方米。",
         f"绝对误差仅 {float(b['abs_error']):.2f}，超标概率 {float(b['p3']):.1%}，准确刻画冷空气大风快速清除效应。"),
        (c, "春季晴好通风", f"{c['target_date']} 预测 {float(c['prediction']):.2f}，实测 {float(c['PM25_next']):.2f} 微克每立方米。",
         f"绝对误差 {float(c['abs_error']):.2f}，超标概率 {float(c['p3']):.1%}，反映春季风向转换期的良至轻度波动。"),
        (d, "夏季高湿降雨", f"{d['target_date']} 预测 {float(d['prediction']):.2f}，实测 {float(d['PM25_next']):.2f} 微克每立方米。",
         f"绝对误差 {float(d['abs_error']):.2f}，超标概率 {float(d['p3']):.1%}，未越过预警线，成功规避误报。"),
    ]
    for case, title, line1, line2 in scenario_notes:
        r.scene(title, line1, line2, 8)
        r.choose(case["scenario"])
        page.get_by_text(f"次日实测 {float(case['PM25_next']):.2f}", exact=False).first.wait_for()
        r.scroll(279)
        r.move(1270, 438)
    r.scene("总结与展望", f"第 10–90 分位总体覆盖率 {cv['all']['coverage']:.2%}，重污染日 {cv['above150']['coverage']:.2%}（分层后 {intervals['stratified', 'heavy']:.2%}）。",
            "后续将扩展多年份滚动自适应共形校准并接入实时数值天气预报，提升极端过程预警能力。", 9)
    r.scroll(0)
    r.move(703, 263)
    r.finish()
    return r


def main():
    OUT.mkdir(exist_ok=True)
    dest = OUT / "demo.mp4"
    tmp = OUT / "demo.pending.mp4"
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=os.getenv("DEMO_CHROME", "C:/Program Files/Google/Chrome/Application/chrome.exe"),
            headless=True,
            args=["--disable-gpu", "--disable-background-networking"],
        )
        page = browser.new_page(viewport=dict(width=W, height=SCREEN))
        page.set_default_timeout(14000)
        cmd = [
            imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-crf", "16",
            "-preset", "veryfast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(tmp),
        ]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as ff:
            try:
                result = record(page, ff.stdin)
            finally:
                ff.stdin.close()
        browser.close()
        if ff.returncode or result.frame != result.t * FPS or result.t > 300:
            raise RuntimeError("视频编码或时长校验失败")
        tmp.replace(dest)
        (OUT / "demo.srt").write_text("\n".join(result.captions), encoding="utf8")
        print(result.t, "seconds,", dest.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
