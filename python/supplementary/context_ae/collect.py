"""Join observed metrics by run, keeping best/final aliases and raw files separate."""

import json

import numpy as np
import pandas as pd
from batches import key
from links import base
from predict import artifacts
from runtime import states

choice = json.loads((base / "choice.json").read_text())
winner = key(choice["arch"], choice["graph"])


def read(f):
    return pd.read_csv(f)


def write(x, path):
    x.to_csv(base / (path + ".csv"), index=False)
    return x


def table(x):
    return json.loads(x.to_json(orient="records", double_precision=6))


def agg():
    runs = read(base / "runs.csv")
    data = {}
    summary = {}
    observations = []
    for name in runs.name:
        d = artifacts(name)
        for tag, patterns in {
            "prediction": ["*-scores.csv"],
            "probes": ["probe?.csv"],
            "diagnostic": ["layers.csv"],
            "retrieve": ["search.csv"],
            "utilization": ["intervention.csv"],
            "influence": ["changes.csv"],
            "return": ["loo.csv"],
        }.items():
            for pat in patterns:
                for path in d.glob(pat):
                    data.setdefault(tag, []).append(read(path))
        for path in d.glob("*-evaluation-diag.csv"):
            for layer, a in read(path).groupby("layer"):
                row = {"name": name, "ep": int(path.name.split("-")[0]), "layer": layer}
                for metric, col in {
                    "neighbor": "edges",
                    "nonneighbor": "eligible",
                    "change": "n",
                    "entropy": "multi",
                    "peak": "multi",
                }.items():
                    if metric not in a:
                        continue
                    ok = a[metric].notna()
                    if ok.any():
                        row[metric] = np.average(
                            a.loc[ok, metric], weights=a.loc[ok, col]
                        )
                observations.append(row)
    for k, v in data.items():
        a = pd.concat(v, ignore_index=True)
        if "ep" in a and "state" not in a:
            a = a.merge(
                pd.DataFrame(
                    [
                        {"name": name, "state": state, "ep": ep}
                        for name in runs.name
                        for state, ep in states(name).items()
                    ]
                ),
                on=["name", "ep"],
            )
        data[k] = write(a, k)
    write(
        pd.concat([read(base / v / "history.csv").assign(name=v) for v in runs.name]),
        "curves",
    )
    summary["검증 손실 ↓ · 비용 (초, GiB, 객체/초)"] = table(runs)
    pred = data["prediction"]
    held = pred.query("state=='best' and group=='all' and split=='evaluation'")
    wide = held.pivot(index="name", columns="target", values="acc").drop(
        columns="lanes"
    )
    wide["laneMAE"] = held.query("target=='lanes'").set_index("name").mae
    wide = wide.reset_index().merge(runs)
    write(wide, "accuracy")
    summary["마스킹 예측 정확도 ↑ · 차로 MAE ↓"] = table(wide)
    c0 = wide[wide.name == key("C0")].iloc[0]
    for f in ["use", "rank", "path"]:
        wide[f + "Gain"] = wide[f] - c0[f]
    summary["기본 C0 대비 정확도 차이 ↑"] = table(
        wide[["name", "useGain", "rankGain", "pathGain"]]
    )
    grouped = wide.groupby(["arch", "graph", "level", "pre"])
    rep = grouped[["val", "use", "rank", "path"]].agg(["mean", "std", "count"])
    rep.columns = ["_".join(v) for v in rep]
    rep = write(rep[rep.val_count == 3].reset_index(), "replicated")
    summary["3개 시드 평균 / 표본 표준편차"] = table(rep)
    summary["마스킹 · 유형별 Macro F1 및 드문 범주(학습 1–9회)"] = table(
        held[
            [
                "name",
                "target",
                "n",
                "acc",
                "f1",
                "balanced",
                "ce",
                "top5",
                "rare_n",
                "rare_f1",
                "common_f1",
                "mae",
                "r2",
            ]
        ]
    )
    summary["공존 마스킹 · 교란 · 고정 160장"] = table(
        data["utilization"].query("group=='all' and name==@winner")[
            ["mode", "target", "acc", "f1", "ce", "mae"]
        ]
    )
    probe = data["probes"].query('group=="all" and state!="final"')
    columns = ["A9_f1", "A11_f1", "ROAD_RANK_f1", "ROAD_TYPE_f1", "path5_f1", "fourier"]
    out = probe.pivot(
        index=["name", "kind", "stage", "method"], columns="state", values=columns
    )
    for col in columns:
        out[col, "delta"] = out[col, "best"] - out[col, "init"]
    out.columns = ["_".join(v) for v in out]
    summary["동결 판독 · 학습 변화량 ↑ (best − init)"] = table(
        write(out.reset_index(), "readout_change")
    )
    diag = (
        data["diagnostic"]
        .query('split=="evaluation" and kind=="A" and state!="final"')
        .iloc[:, :10]
        .merge(pd.DataFrame(observations), on=["name", "ep", "layer"])
    )
    summary["층별 변화 · 평균 cos, 유효 순위, Attention 엔트로피"] = table(
        write(diag, "layers")
    )
    search = data["retrieve"].query(
        'split=="evaluation" and top==10 and state!="final" and name==@winner'
    )
    summary["문맥 검색 · match ↑, typ ~ topology 분포 차이 ↓"] = table(search)
    (base / "dashboard.json").write_text(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    agg()
