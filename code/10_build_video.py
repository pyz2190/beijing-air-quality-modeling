"""生成无声字幕短片、SRT 和中文旁白稿。先运行 09，再运行 python code/10_build_video.py。

需要 Windows、PowerPoint、微软雅黑及支持 drawtext 和 libx264 的 FFmpeg。
原录屏 video/demo.mp4 应为 1600×900 的原始 08 版，时间点和裁剪依赖该版布局。
"""

import os
import shutil
import subprocess as sp
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "答辩版"
RECORDING = ROOT / "video/demo.mp4"
PPT = OUT / "北京空气质量答辩.pptx"
MOVIE = "北京空气质量项目短片.mp4"

# 每段为时长、画面、标签、标题、主字幕、旁白及补充文字。
# t 为文字页，gN 引用第 N 页图表，数字代表原录屏的起始秒。
SCENES = [
    (
        6,
        "t",
        "第 15 组    统计分析与建模",
        "北京 PM2.5 为什么反弹？",
        "最后一年，年均浓度又升高了。",
        "我们研究了北京十二个监测站的空气质量。最后一年，浓度怎么又升高了？",
        "北京 12 个监测站，2013 年 3 月至 2017 年 2 月",
    ),
    (
        9,
        "g2",
        "四年的监测记录",
        "73.0 到 78.3",
        "前两年连续下降，最后一年回升。",
        "每年从三月算起。平均浓度先从八十五点六降到七十三，随后又回升到七十八点三。",
        "末年同比增加 5.24 微克/立方米",
    ),
    (
        8,
        9,
        "北京 12 个监测站",
        "42 万条小时记录",
        "一个站一天算一条站点日记录。有效观测满 20 小时才纳入评分。",
        "把每个站一天的读数取平均。一天至少有二十个小时的有效观测，才用来检验模型。",
        "",
    ),
    (
        8,
        18,
        "不同站点的差别",
        "东四高出约 7.8%",
        "按相近的天气条件比较，东四仍高于全网平均。",
        "把天气因素考虑进去之后，东四站仍比全网平均高约百分之八，怀柔则较低。",
        "",
    ),
    (
        9,
        "g4",
        "日均浓度超过 150 微克每立方米",
        "冬季约占两成",
        "重污染在冬季更常见，占比约为夏季的 4.7 倍。",
        "我们把日均浓度超过一百五十微克每立方米记为重污染。冬季平均每五条记录里就有一条。",
        "夏季 4.3%    冬季 20.5%",
    ),
    (
        9,
        "g5",
        "同日模型估计",
        "相差约 36.9",
        "偏南风下的估计浓度高于偏北风。两组风的南北分量大小相同。",
        "对比两种风向。偏北风时模型估计浓度约六十一，偏南风时约九十八，单位是微克每立方米。",
        "偏北风 61.2    偏南风 98.1",
    ),
    (
        8,
        "t",
        "比较不同年份",
        "如果每年天气都相似呢？",
        "用四年出现过的天气，分别估计每年的浓度。",
        "有的年份北风多，污染物容易散开。为公平比较，我们让每一年都经历相同的一组参考天气。",
        "用广义加性模型估计同一组天气下的浓度，再比较各年的变化。",
    ),
    (
        9,
        62,
        "气象归一化",
        "统一天气后，每年下降 5.40 微克/立方米",
        "直接用实测值计算，每年下降 3.14 微克/立方米。",
        "统一天气条件前，每年下降三点一四微克每立方米。调整后，降幅约为每年五点四。",
        "",
    ),
    (
        10,
        "g9",
        "最后一年同比增加 5.24 微克每立方米",
        "约 57% 与天气有关",
        "天气项增加了 2.99，解释了这次反弹的一半以上。",
        "最后一年的反弹中，天气项约占百分之五十七。长期改善和短期反弹可以同时出现。",
        "未解释的增量为 1.31 微克/立方米",
    ),
    (
        7,
        "t",
        "研究范围",
        "能提前一天预警吗？",
        "预报明天时，只能使用今天和之前的记录。",
        "知道了当天的天气，可以解释当天的污染。要预报明天，就只能用现在已经知道的信息。",
        "用前三年训练、选模和校准，最后一年有 4,251 条站点日记录可供检验。",
    ),
    (
        9,
        "g10",
        "最后一年独立测试",
        "平均误差 37.05",
        "相比直接沿用当天浓度，岭回归的误差小了约 17%。",
        "如果直接沿用今天的浓度，预测平均差四十四点四。换成岭回归，平均差三十七点零五。",
        "普通线性回归的误差为 37.06",
    ),
    (
        8,
        151.5,
        "2016 年 4 月 17 日    奥体中心站",
        "预测 13.1，实测 12.0",
        "西北风案例中，预测与实测相差约 1.1 微克每立方米。",
        "先看一个预测比较准的例子。西北风过后，这个站点第二天的浓度保持在较低水平。",
        "",
    ),
    (
        9,
        "t",
        "预警门槛",
        "重污染风险为 30%，要预警吗？",
        "假设漏报一次的代价相当于误报五次。",
        "假如漏报的代价是误报的五倍，面对百分之三十的重污染风险，你会不会发预警？",
        "若漏报和误报的代价相同，通常会把门槛设在 50%。",
    ),
    (
        9,
        "t",
        "每次误报的损失记作 1",
        "预警的预计损失更低",
        "不预警时，0.30 × 5 = 1.50。预警时，0.70 × 1 = 0.70。",
        "不预警，三成可能漏报，平均损失一点五。预警，七成可能误报，平均损失零点七。",
        "当两种预计损失相等时，风险为六分之一，约 16.7%。",
    ),
    (
        8,
        80,
        "重污染预警模型",
        "门槛调到 16.7%",
        "同样是 30% 的风险，门槛从 50% 降至 16.7% 后就会触发预警。",
        "两种选择的损失相等时，风险是六分之一。我们把门槛从百分之五十调到百分之十六点七。",
        "",
    ),
    (
        10,
        "t",
        "留出年测试    363 个有效日期",
        "两种模型的风险排序很接近",
        "普通逻辑回归的 AUC 为 0.9207，广义加性逻辑回归为 0.9214。",
        "把一条重污染和一条普通记录放在一起，两种模型都有大约九成二的机会把重污染排在前面。",
        "下面只看广义加性逻辑回归，比较同一模型在两种门槛下的表现。",
    ),
    (
        10,
        "t",
        "542 条重污染记录",
        "少漏报 197 次",
        "预警模型原来发现 255 次，降低门槛后发现 452 次。",
        "在五百四十二条重污染记录里，原来只能发现二百五十五次，现在能发现四百五十二次。",
        "召回率从 47.05% 提高到 83.39%，漏报从 287 次减至 90 次。",
    ),
    (
        9,
        "t",
        "同一批 4,251 条测试记录",
        "多误报 373 次",
        "误报从 122 次增至 495 次。按五倍代价计算，损失下降 39.31%。",
        "代价是多了三百七十三次误报。按刚才的假设，总损失下降了百分之三十九左右。",
        "精确率从 67.64% 降至 47.73%，至少一站报警的天数从 57 天增至 112 天。",
    ),
    (
        9,
        132,
        "2016 年 12 月 5 日    奥体中心站",
        "一次误报，预测 142.4，实测 38.5",
        "系统发出预警。第二天实际浓度却从 310 降到 38.5。",
        "回放冬季的一次误报。前一天的污染很重，系统发了预警。第二天浓度突然下降，模型没有跟上。",
        "",
    ),
    (
        9,
        141,
        "模型的局限",
        "天气突变仍难预测",
        "下一步可加入次日天气预报，检验能否减少这类误报。",
        "我们现在只用已经发生的观测。加入明天的天气预报，也许能更早识别这类突然变化。",
        "",
    ),
    (
        9,
        "t",
        "北京 12 站    2013 年 3 月至 2017 年 2 月",
        "北京 PM2.5 总体下降，末年回升",
        "天气解释了约 57% 的反弹。预警门槛则取决于能承受多少误报。",
        "在这四年的记录里，长期浓度在下降，末年反弹一半以上与天气有关。对于预警，关键是怎样权衡漏报和误报。",
        "统一天气条件后，四年间 PM2.5 浓度的年均降幅约为 5.40 微克/立方米。",
    ),
]


def export_charts(work):
    """从当前答辩 PPT 只读导出所需的图表页。"""
    shell = shutil.which("pwsh") or shutil.which("powershell")
    if not shell:
        raise SystemExit("需要带 PowerPoint 的 Windows 和 PowerShell。")
    pages = sorted(
        {int(k[1:]) for _, k, *_ in SCENES if isinstance(k, str) and k.startswith("g")}
    )
    command = """
    $ErrorActionPreference='Stop'
    $app=New-Object -ComObject PowerPoint.Application
    $deck=$app.Presentations.Open($env:DECK_PATH,-1,0,0)
    try {
        foreach($n in $env:DECK_PAGES.Split(',')){
            $deck.Slides.Item([int]$n).Export((Join-Path $env:FRAME_DIR "$n.png"),'PNG',1600,900)
        }
    } finally { $deck.Close() }
    """
    sp.run(
        [shell, "-NoProfile", "-NonInteractive", "-Command", command],
        env=dict(
            os.environ,
            DECK_PATH=str(PPT),
            FRAME_DIR=str(work),
            DECK_PAGES=",".join(map(str, pages)),
        ),
        check=True,
    )


def ts(t):
    return f"00:{t//60:02}:{t%60:02}"


def render(work):
    def run(*a):
        sp.run(
            ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *map(str, a)],
            cwd=work,
            check=True,
        )

    t = 0
    subs = []
    talk = [
        "# 北京 PM2.5 的变化与次日预警　配音稿",
        "按时间码分段录制。图中浓度单位为微克每立方米。建议在每段结尾留半秒停顿。",
    ]
    files = []
    for j, (dur, kind, label, title, line, narr, extra) in enumerate(SCENES, 1):
        end = t + dur
        talk.append(f"**{ts(t)} – {ts(end)}　{label}**\n\n{narr}")
        subs.append(f"{j}\n{ts(t)},000 --> {ts(end)},000\n{line}\n")
        clip = isinstance(kind, (int, float))
        plain = kind == "t"
        bg = "0x102D42"
        if plain:
            args = ["-f", "lavfi", "-i", f"color=c={bg}:s=1600x900:r=24:d={dur}"]
            vf = []
        elif clip:
            # 西北风画面只取稳定的 5 秒，延长末帧，避开下一次界面切换。
            args = [
                "-ss",
                kind,
                "-t",
                dur - 3 if kind == 151.5 else dur,
                "-i",
                RECORDING,
            ]
            vf = [
                "crop=1600:780:0:0",
                "fps=24",
                "tpad=stop_mode=clone:stop_duration=3",
                "scale=1440:702",
                "pad=1600:900:80:0:color=0x102D42",
            ]
        else:
            args = ["-loop", "1", "-framerate", "24", "-i", kind[1:] + ".png"]
            vf = ["crop=890:562:45:228", "pad=1600:900:0:112:color=0x102D42"]

        def put(value, x, y, size, c="white", bold=False):
            path = f"s{j}-{len(vf)}.txt"
            (work / path).write_text(value, encoding="utf8")
            face = "bd" if bold else ""
            vf.append(
                f"drawtext=fontfile='msyh{face}.ttc':textfile={path}:expansion=none:fontsize={size}:fontcolor={c}:x={x}:y={y}:alpha='min(1,t*4)'"
            )

        if plain:
            put(label, 102, 140, 31, "0x71E4CD")
            put(title, 96, 285, min(76, 1340 // len(title)), "white", True)
            put(line, 103, 483, min(39, 1370 // len(line)), "0xDBEFF4")
            put(extra, 103, 627, min(34, 1360 // len(extra)), "0x71E4CD")
        elif clip:
            put(title, 80, 738, 41, "0x71E4CD", True)
            put(line, 80, 815, min(35, 1430 // len(line)))
        else:
            put(label, 60, 43, 30, "0xBFDDE3")
            put(title, 936, 248, min(54, 626 // len(title)), "0x71E4CD", True)
            unit = {
                "g2": "年均浓度（μg/m³）",
                "g4": "冬季重污染站点日占比",
                "g5": "浓度差（μg/m³）",
                "g9": "模型估计的天气贡献",
                "g10": "岭回归（μg/m³）",
            }[kind]
            put(unit, 940, 350, 30)
            put(extra, 940, 461, min(28, 620 // len(extra)), "0xC1DCE6")
            put(line, 65, 756, min(38, 1460 // len(line)))
        vf.extend(
            [
                f"drawbox=x=0:y=888:w={round(1600*end/sum(v[0] for v in SCENES))}:h=12:color=0x36BFAA:t=fill",
                "format=yuv420p",
            ]
        )
        dst = f"clip{j}.mp4"
        run(
            *args,
            "-t",
            dur,
            "-vf",
            ",".join(vf),
            "-an",
            "-c:v",
            "libx264",
            "-threads",
            6,
            "-preset",
            "veryfast",
            "-crf",
            16,
            "-r",
            24,
            dst,
        )
        files.append("file '" + dst + "'")
        t = end
        print(j, t, flush=True)
    (work / "files.txt").write_text("\n".join(files))
    run(
        "-f",
        "concat",
        "-safe",
        0,
        "-i",
        "files.txt",
        "-c",
        "copy",
        "-movflags",
        "+faststart",
        work / MOVIE,
    )
    (work / "短片字幕.srt").write_text("\n".join(subs), encoding="utf8")
    (work / "短片旁白稿.md").write_text("\n\n".join(talk), encoding="utf8")


def main():
    if not PPT.exists():
        raise SystemExit("请先运行 python code/09_build_ppt.py")
    if not RECORDING.exists() or not shutil.which("ffmpeg"):
        raise SystemExit("需要原始 video/demo.mp4 和 FFmpeg")
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        work = Path(tmp)
        for file in ("msyh.ttc", "msyhbd.ttc"):
            shutil.copy(Path(os.environ["WINDIR"]) / "Fonts" / file, work / file)
        export_charts(work)
        render(work)
        for name in (MOVIE, "短片字幕.srt", "短片旁白稿.md"):
            (work / name).replace(OUT / name)
            print(OUT / name)


if __name__ == "__main__":
    main()
