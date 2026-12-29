"""将站点日回测结果嵌入单个离线演示文件，不需要本机服务。"""
import json
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "ppt/预警回放.html"


def payload():
    metrics = ROOT/"outputs/metrics"
    paired = pd.read_csv(metrics/"paired_holdout.csv")
    meta = pd.read_csv(ROOT/"data/stations_metadata.csv").set_index("station")
    paired["site"] = paired.station.map(meta.station_cn)
    rows = paired[["site","date","target_date","PM25","PM25_next","heavy_poll_next",
                   "logistic","probability","p_heavy","prediction","lower","upper",
                   "group_lower","group_upper","PM25_valid_hrs","PM25_imputed"]]
    cases = pd.read_csv(metrics/"scenario_replay.csv")
    presets = []
    for row in cases.itertuples():
        i, = paired.index[(paired.station==row.station)&(paired.target_date==row.target_date)]
        presets.append([row.scenario,int(i)])
    return {"rows":rows.values.tolist(), "presets":presets}


def build():
    data = json.dumps(payload(),ensure_ascii=False,allow_nan=False,separators=(",",":"))
    markup = (ROOT/"code/replay.html").read_text(encoding="utf8")
    if markup.count("<!-- CA_DATA -->") != 1:
        raise ValueError("离线演示需保留一个数据区")
    OUTPUT.parent.mkdir(exist_ok=True)
    OUTPUT.write_text(markup.replace("<!-- CA_DATA -->",data.replace("<","\\u003c")),encoding="utf8")


if __name__ == "__main__":
    build()
