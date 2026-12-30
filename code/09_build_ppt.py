"""生成 16 页答辩 PPT 和四人讲稿。运行 python code/09_build_ppt.py。

需要 Node.js、@oai/artifact-tool（本机测试版本 2.8.93）及 FFmpeg。
可将环境变量 ARTIFACT_TOOL_PATH 指向 artifact_tool.mjs。
使用原录屏及回归结果。固定文案和对比数字对应本次答辩，重训后需核对。
"""

import io
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "答辩版"
TITLE = "北京空气质量答辩.pptx"
SCRIPT = "四人答辩讲稿.md"


def embed_data(work):
    """为原生图表添加对应 Excel 工作簿，以便在 PowerPoint 内编辑数据。"""
    with zipfile.ZipFile(work / "deck.pptx") as z:
        d = {k: z.read(k) for k in z.namelist()}
    r = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    rel = "http://schemas.openxmlformats.org/package/2006/relationships"
    x = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ct = "http://schemas.openxmlformats.org/package/2006/content-types"

    def link(k, path):
        return f'<Relationships xmlns="{rel}"><Relationship Id="rId1" Type="{r}/{k}" Target="{path}"/></Relationships>'

    sources = [
        "obs_year_stats",
        "season_stats",
        "03_regression_summary",
        "03_regression_summary",
        "annual_weather_emission_decomposition",
        "forecast_comparison",
    ]
    for i in range(1, 7):
        k = f"ppt/slides/charts/chart{i}.xml"
        s = d[k].decode()
        t = ET.fromstring(d[k])
        a = [n.text for n in t.findall(".//{*}cat//{*}v")]
        b = [n.text for n in t.findall(".//{*}val//{*}v")]
        assert len(a) == len(b) and a, k
        name = t.find(".//{*}tx/{*}v").text

        def cell(pos, val):
            return f'<c r="{pos}" t="inlineStr"><is><t>{escape(val)}</t></is></c>'

        rows = (
            '<row r="1">'
            + cell(
                "A1", ["年度", "季节", "风向", "风速（m/s）", "同比构成", "模型"][i - 1]
            )
            + cell("B1", name + ("" if i == 2 else "（μg/m³）"))
            + "</row>"
        )
        for j, (u, v) in enumerate(zip(a, b), 2):
            rows += (
                f'<row r="{j}">'
                + cell("A" + str(j), u)
                + f'<c r="B{j}"><v>{v}</v></c></row>'
            )
        rows += (
            f'<row r="{j+2}">'
            + cell("A" + str(j + 2), "来源：第 15 组 outputs/metrics/" + sources[i - 1])
            + "</row>"
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", 8) as w:
            w.writestr(
                "[Content_Types].xml",
                f'<Types xmlns="{ct}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>',
            )
            w.writestr("_rels/.rels", link("officeDocument", "xl/workbook.xml"))
            w.writestr(
                "xl/workbook.xml",
                f'<workbook xmlns="{x}" xmlns:r="{r}"><sheets><sheet name="Data" sheetId="1" r:id="rId1"/></sheets></workbook>',
            )
            w.writestr(
                "xl/_rels/workbook.xml.rels", link("worksheet", "worksheets/sheet1.xml")
            )
            w.writestr(
                "xl/worksheets/sheet1.xml",
                f'<worksheet xmlns="{x}"><cols><col min="1" max="2" width="36" customWidth="1"/></cols><sheetData>{rows}</sheetData></worksheet>',
            )
        d[f"ppt/embeddings/data{i}.xlsx"] = buf.getvalue()
        d[f"ppt/slides/charts/_rels/chart{i}.xml.rels"] = link(
            "package", f"../../embeddings/data{i}.xlsx"
        ).encode()
        for tp, col in [("str", "A"), ("num", "B")]:
            s = s.replace(
                f"<c:{tp}Lit>",
                f"<c:{tp}Ref><c:f>Data!${col}$2:${col}${j}</c:f><c:{tp}Cache>",
            ).replace(f"</c:{tp}Lit>", f"</c:{tp}Cache></c:{tp}Ref>")
        s = s.replace(
            "</c:chartSpace>",
            f'<c:externalData xmlns:r="{r}" r:id="rId1"><c:autoUpdate val="0"/></c:externalData></c:chartSpace>',
        )
        d[k] = s.encode()
    d["[Content_Types].xml"] = d["[Content_Types].xml"].replace(
        b'<Default Extension="xml"',
        b'<Default Extension="xlsx" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"/><Default Extension="xml"',
    )
    for k, v in d.items():
        if k.endswith(".xml"):
            ET.fromstring(v)
    with zipfile.ZipFile(work / TITLE, "w", 8) as w:
        for k, v in d.items():
            w.writestr(k, v)


def main():
    for tool in ("node", "ffmpeg"):
        if not shutil.which(tool):
            raise SystemExit(f"请安装 {tool} 并加入 PATH。")
    recording = ROOT / "video/demo.mp4"
    if not recording.is_file():
        raise SystemExit("缺少原版录屏 video/demo.mp4")
    OUT.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        work = Path(tmp)
        subprocess.run(
            [
                "ffmpeg",
                "-loglevel",
                "error",
                "-ss",
                "135",
                "-i",
                recording,
                "-frames:v",
                "1",
                "-vf",
                "crop=696:684:882:74",
                work / "case.png",
            ],
            check=True,
        )
        subprocess.run(
            ["node", ROOT / "code/09_slides.mjs", work], cwd=ROOT, check=True
        )
        embed_data(work)
        with zipfile.ZipFile(work / TITLE) as deck:
            if (
                deck.testzip()
                or len(
                    [
                        n
                        for n in deck.namelist()
                        if n.startswith("ppt/slides/slide") and n.endswith(".xml")
                    ]
                )
                != 16
            ):
                raise ValueError("答辩文件结构或页数错误")
        for name in (TITLE, SCRIPT):
            (work / name).replace(OUT / name)
            print(OUT / name)


if __name__ == "__main__":
    main()
