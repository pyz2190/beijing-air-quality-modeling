"""录制本机 Streamlit 原型与硬字幕。请先按 README 启动本地服务。"""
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
OUT = ROOT/"video"
MET = ROOT/"outputs"/"metrics"
FPS = 12
W, H, SCREEN = 1600, 900, 780


def read_csv(file):
    with (MET/file).open(encoding="utf-8-sig") as fp:
        return list(csv.DictReader(fp))


def font(size, bold=False):
    face = "msyhbd.ttc" if bold else "msyh.ttc"
    return ImageFont.truetype(os.getenv("DEMO_FONT","C:/Windows/Fonts/"+face),size)


def stamp(seconds):
    return f"00:{seconds//60:02d}:{seconds%60:02d},000"


class Screen:
    """浏览器实录。交互时逐帧截取，停留时重复最后一帧，预留阅读时间。"""
    def __init__(self,page,pipe):
        self.page, self.pipe = page,pipe
        self.x,self.y = 1518,51
        self.t = 0
        self.captions = []
        self.frame = 0
        self.surface = Image.new("RGB",(W,H),"#102942")
        self.cursor = Image.new("RGBA",(44,44))
        draw = ImageDraw.Draw(self.cursor)
        draw.ellipse((1,1,42,42),fill=(12,157,139,65),outline=(9,138,126,225),width=2)
        draw.ellipse((14,14,29,29),fill="#00766E",outline="white",width=2)
        self.shot()

    def shot(self):
        self.bitmap = Image.open(BytesIO(self.page.screenshot())).convert("RGB")

    def send(self,n=1):
        self.surface.paste(self.bitmap,(0,0))
        self.surface.paste(self.cursor,(int(self.x)-22,int(self.y)-22),self.cursor)
        raw = self.surface.tobytes()
        for _ in range(n):
            self.pipe.write(raw)
        self.frame += n

    def move(self,x,y,count=12):
        a,b = self.x,self.y
        for step in range(1,count+1):
            u = step/count
            u = u*u*(3-2*u)
            self.x,self.y = a+(x-a)*u,b+(y-b)*u
            self.page.mouse.move(self.x,self.y)
            self.send()

    def scroll(self,y):
        main=self.page.locator('[data-testid="stMain"]')
        old=main.evaluate("node=>node.scrollTop")
        for i in range(1,14):
            u = i/13
            main.evaluate("(node,y)=>node.scrollTop=y",old+(y-old)*u*u*(3-2*u))
            self.shot()
            self.send()

    def choose(self,value):
        obj = self.page.get_by_text(value,exact=True).filter(visible=True).first
        obj.wait_for(state="visible")
        rect = obj.bounding_box()
        self.move(rect["x"]+rect["width"]*.5,rect["y"]+rect["height"]*.5)
        self.send(3)
        obj.click()
        self.page.wait_for_timeout(900)
        self.shot()
        self.send(3)

    def scene(self,section,top,sub,seconds=9):
        if self.t:
            self.finish()
        k = len(self.captions)+1
        print(k,section,top,flush=True)
        self.captions.append(f"{k}\n{stamp(self.t)} --> {stamp(self.t+seconds)}\n{top}\n{sub}\n")
        self.t += seconds
        dc=ImageDraw.Draw(self.surface)
        dc.rectangle((0,SCREEN,W,H),fill="#102942")
        dc.rectangle((0,SCREEN,10,H),fill="#1AD3BA")
        dc.text((44,804),f"第 15 组    /    {k:02d}",font=font(19),fill="#9BB9D1")
        dc.text((43,838),section,font=font(25,True),fill="#62E0CD")
        dc.line((245,805,245,878),fill="#49637B",width=2)
        for text,y,sz,col in [(top,795,31,"white"),(sub,845,25,"#C3D8EC")]:
            f = font(sz,y==795)
            assert dc.textlength(text,font=f)<1290,text
            dc.text((280,y),text,font=f,fill=col)

    def finish(self):
        wait = self.t*FPS-self.frame
        assert wait>0
        self.send(wait)


def record(page,pipe):
    page.goto("http://127.0.0.1:"+os.getenv("DEMO_PORT","8501"),wait_until="domcontentloaded")
    page.get_by_text("站址平均风速 (m/s)",exact=True).first.wait_for()
    page.wait_for_timeout(1500)
    r = Screen(page,pipe)
    a,b,c,d = read_csv("scenario_replay.csv")
    costs = read_csv("cost_sensitive_thresholds.csv")
    year = read_csv("annual_weather_emission_decomposition.csv")[-1]
    result = json.loads((MET/"03_regression_summary.json").read_text(encoding="utf-8"))
    prep = json.loads((MET/"01_data_prep_summary.json").read_text(encoding="utf-8"))
    gam = next(m for m in result["task_r1_attribution_models"] if m["model"].startswith("GAM"))
    chosen = next(m for m in result["task_r2_nextday_forecast"] if m["selected"])
    cv = result["forecast_interval"]["coverage_by_group"]
    trend = result["meteorological_normalisation_trends"]["gam_normalised"]
    r.scene("研究问题","北京的空气质量怎样变化？明天的重污染能提前识别吗？",
            "从 2013 年 3 月到 2017 年 2 月，我们跟踪了北京 12 个监测站的 PM2.5。",8)
    r.move(1073,213,19)
    r.scene("数据来源",f"{prep['total_hourly_rows']:,} 条小时记录汇总为 {prep['total_daily_rows']:,} 个站点日。",
            f"排除不足 20 小时的目标，共有 {prep['valid_target_days']:,} 个有效日均值。插补浓度只用于输入。")
    r.scroll(262)
    r.choose("4 年日均 PM2.5 (μg/m³)")
    r.move(1130,368)
    r.scene("站点差异","切换到随机效应，看相同气象条件下各站点的相对偏离。",
            "右侧是各站原始浓度均值。地图颜色反映模型调整后的差异，两者含义不同。")
    r.choose("LMM 空间随机效应偏离 (%)")
    r.move(900,464)
    r.scene("日均筛选",f"有 {prep['low_valid_hours_replaced']} 个站点日不足 6 小时，插补值只作模型输入。",
            f"少于 20 小时的 {prep['invalid_target_days']} 个站点日全部排除在评分之外。右表可对照原始均值与输入值。")
    r.choose("数据清洗与模型诊断")
    r.scroll(143)
    r.move(1116,691)
    r.scene("异常高值",f"四分位距法标出了 {prep['outlier_summary']['count_above_IQR_fence']} 个高值。高值日可能正是需要预警的日子。",
            f"主模型保留这些观测。按训练期 99.5% 分位数缩尾后，时间系数相对变化 {result['winsor995_sensitivity']['diff_pct']:.2f}%。",8)
    r.choose("至少 20 小时")
    r.move(734,663)
    r.scene("变量诊断","气温与季节高度相关，单个回归系数可能不稳定。",
            "使用训练集完整设计矩阵检查共线性。去掉露点后，气温仍和年周期变量相关。")
    r.scroll(77)
    r.choose("VIF 共线性与相关矩阵")
    r.move(764,530)
    linear = result["task_r2_nextday_forecast"][0]
    r.scene("次日选模",f"次日岭回归的验证误差为 {chosen['validation_MAE']:.2f}，普通最小二乘为 {linear['validation_MAE']:.2f}。",
            f"末年两者的平均绝对误差分别为 {chosen['MAE_orig']:.2f} 和 {linear['MAE_orig']:.2f} 微克每立方米，表现接近。",10)
    r.choose("次日选模")
    r.scroll(143)
    r.move(1006,641)
    r.scene("历史趋势",f"按全年历史气候平均，GAM 月序列的年斜率为 {trend['slope']:+.2f} 微克每立方米。",
            "曲线还会受时间平滑和未记录因素影响，不能单独据此判断人为减排量。")
    r.choose("气象归一化与年度变化")
    r.scroll(18)
    r.move(742,236)
    r.scene("年度分解",f"末年观测浓度同比增加 {float(year['pm25_obs_yoy']):.2f} 微克每立方米。",
            f"同月标准天气预测变化 {float(year['pm25_gam_seasonal_norm_yoy']):+.2f}，天气项 {float(year['weather_yoy']):+.2f}，未解释残差 {float(year['unexplained_yoy']):+.2f}。")
    r.scroll(698)
    r.move(428,188)
    r.scene("次日预警","次日 PM2.5 超过 150 微克每立方米，记为一次重污染事件。",
            "按目标日留出最后一年。假设漏报代价为误报的 5 倍，理论阈值为六分之一。")
    r.choose("次日预警与代价决策")
    r.scroll(63)
    slider=page.locator('input[type="range"]').first
    box = slider.bounding_box()
    r.move(box["x"]+box["width"]*4/9,box["y"]+box["height"]/2)
    r.scene("代价取舍","把漏报代价从 5 倍调到 6 倍，阈值降到七分之一。",
            f"漏报从 {costs[4]['FN']} 次降至 {costs[5]['FN']} 次，误报从 {costs[4]['FP']} 次增至 {costs[5]['FP']} 次。降幅只针对假设损失。")
    slider.press("ArrowRight")
    page.get_by_text(f"漏报 {costs[5]['FN']}",exact=True).first.wait_for()
    page.wait_for_timeout(600)
    r.shot()
    r.move(1272,348,15)
    r.scene("值班安排",f"代价比为 6 时，至少一站触发预警的天数增至 {costs[5]['alert_days']} 天。",
            f"在 {costs[5]['target_days']} 个有记录的目标日中，有 {costs[5]['six_station_days']} 天至少六站同时触发。值班人员可据此估算复核量。",8)
    r.move(810,528)
    counts = {row["model"]: row for row in read_csv("decision_comparison.csv") if row["ratio"]=="5"}
    intervals = {(row["method"],row["subset"]): float(row["coverage"]) for row in read_csv("interval_comparison.csv")}
    r.scene("相同阈值",f"回到五倍代价。普通逻辑回归漏报 {counts['Logistic']['FN']} 次，样条模型漏报 {counts['GAM-Logit']['FN']} 次。",
            f"样条模型少漏报，但多误报。岭回归从浓度分布估计概率，与样条模型有 {counts['Ridge']['disagree_gam']} 次判定不同。",10)
    slider.press("ArrowLeft")
    page.get_by_text(f"漏报 {costs[4]['FN']}",exact=True).first.wait_for()
    r.choose("预警对照与区间校准")
    r.scroll(84)
    r.move(1158,419)
    r.scene("区间校准",f"按季节和预报水平分组后，重污染日覆盖率从 {intervals['pooled','heavy']:.2%} 提高到 {intervals['stratified','heavy']:.2%}。",
            f"春季却从 {intervals['pooled','spring']:.2%} 降至 {intervals['stratified','spring']:.2%}。按组校准只作补充比较，回放仍使用原始区间。",10)
    r.scroll(345)
    r.move(925,354)
    r.scene("浓度预报",f"同日估计的平均绝对误差为 {gam['MAE_orig']:.2f}，次日预报为 {chosen['MAE_orig']:.2f} 微克每立方米。",
            "次日模型在第二年逐季验证，第三年校准误差，第四年评分。沙盘的概率来自同一个浓度分布。",10)
    r.choose("历史回放与情景模拟")
    r.scroll(120)
    r.move(1388,245)
    r.scene("冬季误报",f"冬季静稳日之后，预测均值 {float(a['prediction']):.2f}，实测 {float(a['PM25_next']):.2f} 微克每立方米。",
            f"超标概率为 {float(a['p3']):.1%}，高于预警阈值。这是一次误报，也是预报突变的难点。")
    r.scroll(279)
    r.move(1079,448)
    r.scene("历史输入","展开数据来源，查看该站前一天、前三天和前七天的浓度。",
            "历史回放保留真实滞后特征。若手动修改气象条件，系统会停止对假设情景评分。",8)
    r.choose("数据来源和历史输入")
    r.move(728,424)
    for case,title in [(b,"西北强风"),(c,"春季通风"),(d,"夏季降雨")]:
        r.scene(title,f"{case['target_date']} 预测 {float(case['prediction']):.2f}，实测 {float(case['PM25_next']):.2f} 微克每立方米。",
                f"绝对误差 {float(case['abs_error']):.2f}，超标概率 {float(case['p3']):.1%}。预设取满足输入条件的首条有效回放记录。",8)
        r.choose(case['scenario'])
        page.get_by_text(f"次日实测 {float(case['PM25_next']):.2f}",exact=False).first.wait_for()
        r.scroll(279)
        r.move(1270,438)
    r.scene("适用范围",f"第 10 至 90 分位区间的总体覆盖率为 {cv['all']['coverage']:.2%}，重污染日仅 {cv['above150']['coverage']:.2%}。",
            "分组校准在不同季节的效果有差异，还需用新年份检验覆盖率和宽度。",10)
    r.scroll(0)
    r.move(703,263)
    r.finish()
    return r


def main():
    OUT.mkdir(exist_ok=True)
    dest=OUT/"demo.mp4"
    tmp=OUT/"demo.pending.mp4"
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=os.getenv("DEMO_CHROME","C:/Program Files/Google/Chrome/Application/chrome.exe"),
                                  headless=True,args=["--disable-gpu","--disable-background-networking"])
        page=browser.new_page(viewport=dict(width=W,height=SCREEN))
        page.set_default_timeout(14000)
        cmd=[imageio_ffmpeg.get_ffmpeg_exe(),"-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24",
             "-s",f"{W}x{H}","-r",str(FPS),"-i","-","-an","-c:v","libx264","-crf","16",
             "-preset","veryfast","-pix_fmt","yuv420p","-movflags","+faststart",str(tmp)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as ff:
            try:
                result=record(page,ff.stdin)
            finally:
                ff.stdin.close()
        browser.close()
        if ff.returncode or result.frame!=result.t*FPS or result.t>300:
            raise RuntimeError("视频编码或时长校验失败")
        tmp.replace(dest)
        (OUT/"demo.srt").write_text("\n".join(result.captions),encoding="utf8")
        print(result.t,"seconds,",dest.stat().st_size,"bytes")


if __name__=="__main__":
    main()
