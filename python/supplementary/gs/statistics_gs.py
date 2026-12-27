import json
import re

import numpy as np
import pandas as pd
import score
from compare import coords
from scene import U, V, blocks
from scipy.stats import spearmanr
from selection import selected


def group(k):
    return re.sub(r"[-_](152973715|101|202)(?=_|$)", "", k)


def block_ci(x):
    good = np.isfinite(x)
    y = np.nan_to_num(x)
    num = np.bincount(cell, weights=y, minlength=count)
    den = np.bincount(cell, weights=good, minlength=count)
    vals = (samples @ num) / np.maximum(samples @ den, 1)
    return [
        good.sum(),
        (den > 0).sum(),
        np.nanmean(x),
        *np.quantile(vals, [0.025, 0.975]),
    ]


def independent():
    t = np.load(U / "eval5.npy")
    grids = []
    for a, b in blocks:
        p = t[:, a : b - 3, :].reshape(9000, -1)
        d = p.sum(1, keepdims=True)
        grids.append(np.sqrt(p / np.where(d > 0, d, np.nan)))
    rows = []
    for key in keys:
        f = U / "base" / (key + "_rank.npy")
        ix = np.load(f if f.exists() else selected / f.name)[1, :, :5]
        r = []
        for x in grids:
            v = np.concatenate(
                [
                    (x[i, None] * x[ix[i]]).sum(-1)
                    for i in np.array_split(np.arange(9000), 30)
                ]
            )
            r.append(np.nanmean(np.nanmean(v, axis=1)))
        rows.append([key, *r])
    pd.DataFrame(rows, columns=["model", "B100", "R100", "P100"]).to_csv(
        V / "grid100.csv", index=False
    )


if __name__ == "__main__":
    np.seterr(invalid="ignore")
    df = pd.read_csv(V / "results.csv")
    df = df[(df.K == 5) & (df["mode"] == "nl")].copy()
    df["group"] = df.model.map(group)
    keys = df.model.to_list()
    table = df.groupby("group")[score.names].agg(["mean", "std"])
    table.columns = ["_".join(c) for c in table.columns]
    table.to_csv(V / "means.csv")
    _, cell = np.unique(np.floor(coords / 2000), axis=0, return_inverse=True)
    count = cell.max() + 1
    samples = (
        np.random.default_rng(177)
        .multinomial(count, np.ones(count) / count, 3000)
        .astype(float)
    )
    z = {
        k: np.stack(
            [np.load(U / "pairs" / (n + ".npy")) for n in f.model.sort_values()]
        )
        for k, f in df.groupby("group")
    }
    rows = []
    comps = [
        ("GS2_0.5", k)
        for k in ["GS0_0.5", "GS1_0.5", "Null_0.5", "G0-equal", "Residual_0.5"]
    ] + [("Dp_best", "Random_best"), ("Ext_best", "Dp_best")]
    for k in ["A", "B", "D", "Dp", "Random", "Ext"]:
        comps.extend(
            [
                (k + "_best", r)
                for r in [
                    k + "_init",
                    k + "_semantic",
                    "G0-equal",
                    "GS1_0.5",
                    "GS2_0.5",
                    "G5",
                ]
            ]
        )
    for a, b in comps:
        delta = z[a] - z[b]
        for i, k in enumerate(score.names):
            d = delta[:, :, i]
            rows.append([a, b, k, *block_ci(d.mean(0)), *np.nanmean(d, 1)])
    pd.DataFrame(
        rows,
        columns=[
            "new",
            "ref",
            "metric",
            "queries",
            "blocks",
            "delta",
            "lo",
            "hi",
            "first",
            "second",
            "third",
        ],
    ).to_csv(V / "paired.csv", index=False)
    records = []
    run = []
    for d in sorted((U / "runs").iterdir()):
        meta = json.load(open(d / "done"))
        h = pd.read_csv(d / "history.csv").merge(
            pd.read_csv(d / "quality.csv"), on="epoch"
        )
        assert len(h) == 201 and np.isfinite(h.ce).all()
        h["joint"] = h[["B4joint", "R4joint", "P4joint"]].mean(1)
        h["name"] = d.name
        records.append(h)
        run.append(
            dict(
                name=d.name,
                **meta,
                peak=h.joint.idxmax(),
                rho=spearmanr(-h.ce, h.joint).statistic,
            )
        )
    pd.concat(records).to_csv(V / "epochs.csv", index=False)
    pd.DataFrame(run).to_csv(V / "runs.csv", index=False)
    independent()
