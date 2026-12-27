import json
import sys

import numpy as np
import pandas as pd
import score
import torch
from assess import Y, epochs
from compare import coords
from relations import fixed
from run_obj import O, U, X, models, seeds
from statistics_gs import group
from viewer import tile

V = Y.parent / "20261227_1428_gs"
smoke = "sample" in sys.argv
active = seeds[:1] if smoke else seeds


def add(d):
    d = d.copy()
    d["G"] = (d.B5 + (d.Rbuf + d.axis + d.R50) / 3 + d.KDE) / 3
    for name, suffix in [
        ("J", "4joint"),
        ("Global", "1joint"),
        ("Cond", "cond"),
        ("Empty", "disjoint"),
        ("J100", "100"),
    ]:
        cols = [j + suffix for j in "BRP"]
        if set(cols) <= set(d):
            d[name] = d[cols].mean(1)
    return d


def path(k, s):
    return X / "runs" / f"{k}-{s}"


frames = []
runs = []
peaks = []
for k in models:
    for s in active:
        d = path(k, s)
        df = pd.read_csv(d / "history.csv").merge(
            pd.read_csv(d / "quality.csv"), on="epoch"
        )
        df[["B100", "R100", "P100"]] = np.load(d / "grid.npy")
        df = add(df).assign(model=k, seed=s)
        if k != "O6":
            df = df.merge(
                pd.read_csv(d / "relations.csv").add_prefix("rel_"),
                left_on="epoch",
                right_on="rel_epoch",
            )
        frames.append(df)
        m = json.load(open(d / "done"))
        runs.append(dict(model=k, seed=s, **m))
        peaks.append(
            [
                k,
                s,
                df.G.idxmax(),
                df.J.idxmax(),
                df.G.max(),
                df.J.max(),
                df.ce.corr(df.G, method="spearman"),
                df.ce.corr(df.J, method="spearman"),
            ]
        )
ep = pd.concat(frames, ignore_index=True)
ep.to_csv(Y / "epochs.csv", index=False)
pd.DataFrame(runs).to_csv(Y / "runs.csv", index=False)
pd.DataFrame(
    peaks, columns="model seed G_peak J_peak maxG maxJ rhoCE_G rhoCE_J".split()
).to_csv(Y / "posthoc.csv", index=False)
df = pd.concat(
    [pd.read_csv(path(k, s) / "measures.csv") for k in models for s in active]
)
df = df[(df.K == 5) & (df["mode"] == "nl")]
r = pd.read_csv(V / "results.csv")
r = r[
    (r.K == 5)
    & (r["mode"] == "nl")
    & r.model.map(group).isin(
        "G0-equal G5 FM FM-Init GS0_0.5 GS1_0.5 GS2_0.5 Null_0.5 A_best B_best D_best Dp_best".split()
    )
]
z = add(pd.concat([df, r]).assign(key=lambda x: x.model.map(group)))
z.to_csv(Y / "models.csv", index=False)
stats = z.groupby("key")[["G", "J", "Global", "Cond", "Empty", *score.names]].agg(
    ["mean", "std"]
)
stats.columns = ["_".join(a) for a in stats.columns]
stats.to_csv(Y / "means.csv")
print(stats[["G_mean", "J_mean"]].round(4))
cell = np.unique(np.floor(coords / 2000), axis=0, return_inverse=True)[1]
n = cell.max() + 1
draw = np.random.default_rng(177).multinomial(n, np.ones(n) / n, 3000).astype(float)


def bootstrap(v):
    avg = np.nanmean(v, axis=1)
    x = v.mean(0)
    w = np.isfinite(x)
    den = np.bincount(cell, weights=w, minlength=n)
    sums = np.bincount(cell, weights=np.nan_to_num(x), minlength=n)
    return [
        w.sum(),
        (den > 0).sum(),
        np.nanmean(x),
        *np.quantile(draw @ sums / (draw @ den), [0.025, 0.975]),
        *avg,
    ]


def pairs(k):
    if k == "GS2":
        return np.load(U / "pairs/GS2_0.5.npy")[None]
    return np.stack(
        [
            np.load(X / "pairs" / f"{k.split('_')[0]}-{s}_{k.split('_')[1]}.npy")
            for s in active
        ]
    )


rows = []
for k in models:
    for c in ["best", "semantic", "geometry", "final"]:
        a = k + "_" + c
        for b in ["O1_init", "GS2", "O1_" + c] + (
            {"O2": ["O7_" + c], "O2-M": ["O2_" + c], "O4-M": ["O4_" + c]}.get(k, [])
        ):
            if a == b:
                continue
            diff = pairs(a) - pairs(b)
            for j, col in enumerate(score.names):
                rows.append([a, b, col, *bootstrap(diff[:, :, j])])
            for name, ix in [("J", [9, 14, 19]), ("G", [1, 3, 4, 5, 6])]:
                weight = (
                    [1 / 3] * 3 if name == "J" else [1 / 3, 1 / 9, 1 / 9, 1 / 9, 1 / 3]
                )
                rows.append([a, b, name, *bootstrap(diff[:, :, ix] @ weight)])
pd.DataFrame(
    rows,
    columns=[
        "a",
        "b",
        "metric",
        "n",
        "blocks",
        "delta",
        "low",
        "high",
        *map(str, active),
    ],
).to_csv(Y / "paired.csv", index=False)

s = active[0]


def get(k, i, c="best"):
    return [
        int(i),
        *map(int, np.load(X / "selected" / f"{k}-{s}_{c}_rank.npy")[1, i, :5]),
    ]


panel = {
    "models": {
        "O0": get("O1", 20, "init"),
        "GS2": [20, *map(int, np.load(U / "base/GS2_0.5_rank.npy")[1, 20, :5])],
        **{k: get(k, 20) for k in models},
    }
}
for k in ["O1", "O2", "O4", "O6"]:
    d = path(k, s)
    m = json.load(open(d / "done"))
    ids = np.load(d / "ids.npy")
    panel["track" + k] = {
        f"E{e}"
        + "".join(" " + x for x in ["best", "geometry", "semantic"] if e == m[x]): [
            20,
            *map(int, ids[e, 20]),
        ]
        for e in sorted({0, 1, 5, 10, 20, 50, 100, 150, 200, *epochs(d)})
    }
cases = []
for k, b, c in [("O2", "O1", "best"), ("O4", "O1", "best"), ("O4", "O1", "init")]:
    v = (pairs(k + "_best") - pairs(b + "_" + c))[0]
    delta = (
        v[:, [9, 14, 19]].mean(1) + (v[:, 1] + v[:, 3:6].mean(1) + v[:, 6]) / 3
    ) / 2
    ix = np.flatnonzero(
        (np.load(O / "counts.npy")[:, :3] > 0).all(1) & np.isfinite(delta)
    )
    out = {}
    for q in [0.05, 0.95]:
        i = int(ix[np.argmin(abs(delta[ix] - np.quantile(delta[ix], q)))])
        cases.append([k, c, q, i, delta[i]])
        for model, r in [(b, c), (k, "best")]:
            out[f"{model if r != 'init' else 'O0'} q{int(q * 100)}"] = get(model, i, r)
    panel["case" + k + c] = out
pd.DataFrame(cases, columns=["model", "ref", "q", "i", "delta"]).to_csv(
    Y / "cases.csv", index=False
)
idx = set(sum([z for group0 in panel.values() for z in group0.values()], []))
json.dump(
    dict(panel=panel, maps={str(k): tile(k) for k in idx}), open(X / "maps.json", "w")
)
rows = []
heat = []
for k in models:
    if k == "O6":
        continue
    d = path(k, s)
    for e in [0, 1, 10, 50, 100, 200]:
        _, _, t, p, y, g = fixed(d, e, [20])
        for j in np.argsort(-t[0])[:10]:
            rows.append([k, e, j, t[0, j], p[0, j], y[0, j], g[0, j]])
    for e in [0, 200]:
        a = torch.load(d / f"{e}.pt", map_location="cpu")["lookup"][47:64]
        u = torch.nn.functional.normalize(a)
        for i, r in enumerate(u @ u.T):
            for j, v in enumerate(r.tolist()):
                heat.append([k, e, i, j, v])
pd.DataFrame(rows, columns="model epoch id teacher student target grad".split()).to_csv(
    Y / "probe.csv", index=False
)
pd.DataFrame(heat, columns="model epoch i j cosine".split()).to_csv(
    Y / "heat.csv", index=False
)
