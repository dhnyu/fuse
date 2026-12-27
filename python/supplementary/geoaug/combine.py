from bank import A, O, T
from evaluate import refs, dest
from learn import jobs
from spatial import keys
from fit import seeds
from compare import coords
import json
import numpy as np
import pandas as pd
from learn import strategy
from collections import defaultdict
import sys

partial = "sample" in sys.argv
use = [seeds[0]] if partial else seeds
runs = []
history = []
data = defaultdict(list)
raw = {}
for m, s in refs + jobs:
    if s and s not in use:
        continue
    if (m, s) in jobs:
        root = dest(m, s)
        meta = json.loads((root / "done").read_text())
        e = meta["best"]
        z = (
            pd.read_csv(root / "history.csv")
            .merge(pd.read_csv(root / "diag.csv"))
            .merge(pd.read_csv(root / "geo.csv"))
        )
        assert len(z) == 201 and e == z.ce.iloc[1:].idxmin()
        history.append(z.assign(model=m, seed=s, best=z.epoch == e))
        runs.append(meta)
        tests = {"best": e, "final": 200}
    else:
        tests = {"best": "ref"}
    for state, t in tests.items():
        d = A / "test" / f"{m}_{s}_{t}"
        for k in ["cross", "controls", "geo", "zero"]:
            if m.startswith("FM") and k != "geo":
                continue
            data[k].append(
                pd.read_csv(d / (k + ".csv")).assign(model=m, seed=s, state=state)
            )
        if state == "best":
            raw[m, s] = np.load(d / "pairs.npy").astype(float)


def save(name, x):
    x.to_csv(T / (name + ".csv"), index=False)


hist = pd.concat(history, ignore_index=True)
save("history", hist)
save("runs", pd.DataFrame(runs))
for k, frames in data.items():
    save(k, pd.concat(frames))
geo = pd.concat(data["geo"])
main = geo.query("mode=='nonlocal' and group=='all' and K==10")
base = main.query("state=='best'").groupby("model")[keys].mean()
print(base.round(4))
save(
    "summary",
    main.groupby(["state", "model"])[keys]
    .agg(["mean", "std"])
    .pipe(lambda df: df.set_axis(["_".join(c) for c in df.columns], axis=1))
    .reset_index(),
)
for m in ["G0", "G0-equal", "G1", "FM"]:
    assert np.allclose(
        base.loc[m],
        np.nanmean(np.load(O / "ranks" / f"{m}_0_metrics.npy"), (0, 1)),
        atol=2e-7,
    )
rng = np.random.default_rng(177)
_, blocks = np.unique(np.floor(coords / 2000), axis=0, return_inverse=True)
B = blocks.max() + 1
weights = rng.multinomial(B, np.ones(B) / B, 3000).astype(float)
pairs = []


def query(m, s):
    v = raw[m, s if (m, s) in raw else 0]
    return np.nansum(v, 1) / np.maximum(1, np.isfinite(v).sum(1)) + np.where(
        np.isfinite(v).any(1), 0, np.nan
    )


cnt = np.load(O / "counts.npy")[:, :3]
for m in strategy:
    for ref in [
        "G3-Init",
        "G0",
        "G0-equal",
        "G1",
        "G3",
        "G5",
        "G6",
        "G7",
        "G8",
        "G9",
        "G10",
    ]:
        if ref == m:
            continue
        diff = np.stack([query(m, s) - query(ref, s) for s in use])
        for j, k in enumerate(keys):
            good = np.isfinite(diff[:, :, j]).all(0) & (
                cnt[:, 0 if j < 3 else 2 if j == 6 else 1] > 0
            )
            delta = diff[:, good, j]
            avg = delta.mean(0)
            n = np.bincount(blocks[good], minlength=B)
            res = (
                weights
                @ np.bincount(blocks[good], weights=avg, minlength=B)
                / (weights @ n)
            )
            pairs.append(
                [
                    m,
                    ref,
                    k,
                    good.sum(),
                    (n > 0).sum(),
                    avg.mean(),
                    *np.quantile(res, [0.025, 0.975]),
                    (delta.mean(1) > 0).sum(),
                    *delta.mean(1),
                ]
            )
save(
    "paired",
    pd.DataFrame(
        pairs,
        columns=[
            "model",
            "ref",
            "metric",
            "queries",
            "blocks",
            "delta",
            "lo",
            "hi",
            "positive_seeds",
            *map(str, use),
        ],
    ),
)
# Fixed comparison: G5 against its own initial state, selecting opposite tails of R50.
d = (query("G5", seeds[0]) - query("G3-Init", seeds[0]))[:, 5]
ix = np.flatnonzero((cnt > 0).all(1) & np.isfinite(d))
w = ix[np.argsort(d[ix])]
save(
    "cases",
    pd.DataFrame(
        [dict(case=c, row=i, delta=d[i]) for c, i in [("gain", w[-1]), ("loss", w[0])]]
    ),
)
peaks = []
for m, z in hist.groupby("model"):
    for k in keys:
        a = z.groupby("epoch")[k].mean()
        peaks.append(
            [
                m,
                k,
                a[0],
                a[1],
                a[10],
                a[50],
                a[200],
                a.idxmax(),
                a.max(),
                z[z.best][k].mean(),
                z.groupby("seed")
                .apply(
                    lambda v: v.ce.corr(v[k], method="spearman"), include_groups=False
                )
                .mean(),
            ]
        )
save(
    "trajectory",
    pd.DataFrame(
        peaks,
        columns="model metric init E1 E10 E50 E200 peak maximum selected rhoCE".split(),
    ),
)
