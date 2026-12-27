import warnings

import numpy as np
import pandas as pd
from audit import sim
from compare import F, W, coords, keys, netnames, panel, seeds, tag

warnings.filterwarnings("ignore", message="Mean of empty slice")
runs = pd.read_csv(F / "runs.csv")


def get(m, s, kind):
    k = tag(m, s if m in netnames else 0)
    p = (
        W
        / ("vectors" if kind == "vec" else "ranks")
        / (k + ("_metrics" if kind == "geo" else "") + ".npy")
    )
    return np.load(p, mmap_mode="r")


def cka(x, y):
    a = x - x.mean(0)
    b = y - y.mean(0)
    return np.linalg.norm(a.T @ b) ** 2 / (
        np.linalg.norm(a.T @ a) * np.linalg.norm(b.T @ b)
    )


changes = []
for s in seeds:
    for m in ["G2", "G3", "G4-Z", "G4-Q"]:
        n = m + "-Init"
        x, y = [get(k, s, "vec") for k in (m, n)]
        a, b = [get(k, s, "rank")[1] for k in (m, n)]
        changes.append(
            dict(
                model=m,
                seed=s,
                cka=cka(x, y),
                overlap=((a[:, :, None] == b[:, None, :]).any(2)).sum(1).mean() / 10,
                cos=sim(x, y).mean(),
            )
        )
pd.DataFrame(changes).to_csv(F / "changes.csv", index=False)
cnt = np.load(W / "counts.npy")

blocks, i = np.unique(np.floor(coords / 2000), axis=0, return_inverse=True)
rng = np.random.default_rng(1232)
weights = rng.multinomial(
    len(blocks), np.ones(len(blocks)) / len(blocks), size=2000
).astype(float)
records = []
pairs = [
    ("G0", "FM"),
    ("G0", "FM-Init"),
    ("G0-equal", "G0"),
    ("G1", "G0"),
    ("G4-Z", "G4-Q"),
    ("G4-Z", "G3"),
    ("G3", "G2"),
]
for m in ["G2", "G3", "G4-Z", "G4-Q"]:
    pairs.extend([(m, m + "-Init"), (m, "G0")])
for m, n in pairs:
    diff = []
    for s in seeds if m in netnames else [0]:
        a, b = [np.nanmean(get(k, s, "geo"), axis=1) for k in (m, n)]
        diff.append(a - b)
    for j, k in enumerate(keys):
        d = np.stack(diff)[:, :, j]
        use = np.isfinite(d).all(0) & (cnt[:, :3].sum(1) > 0)
        y = d[:, use].mean(0)
        ii = i[use]
        sums = np.bincount(ii, y, minlength=len(blocks))
        boot = (weights @ sums) / (weights @ np.bincount(ii, minlength=len(blocks)))
        records.append(
            dict(
                model=m,
                ref=n,
                metric=k,
                n=len(y),
                blocks=len(np.unique(ii)),
                delta=y.mean(),
                low=np.percentile(boot, 2.5),
                high=np.percentile(boot, 97.5),
                seeds_up=(d[:, use].mean(1) > 0).sum(),
            )
        )
pd.DataFrame(records).to_csv(F / "paired.csv", index=False)
# Pick extreme examples only after selection, preserving all channels.
examples = []
for k, m, n, sign in [
    ("R50", "G0", "FM", 1),
    ("R50", "G0", "FM", -1),
    ("B2", "G0", "G2", 1),
    ("KDE", "G0-P", "G0", 1),
    ("axis", "G2", "G0", 1),
]:
    v = [
        np.nanmean(
            [np.nanmean(get(z, s, "geo")[:, :, keys.index(k)], 1) for s in seeds], 0
        )
        for z in (m, n)
    ]
    eligible = (cnt[:, 0] >= 30) & (cnt[:, 1] >= 10) & (cnt[:, 2] >= 50)
    row = int(np.nanargmax(np.where(eligible, sign * (v[0] - v[1]), np.nan)))
    examples.append(
        dict(
            row=row,
            id=panel.scene_id[row],
            metric=k,
            model=m,
            ref=n,
            score=v[0][row],
            base=v[1][row],
        )
    )
pd.DataFrame(examples).to_csv(F / "examples.csv", index=False)
for k, cols in [
    ("geographic", ["mode", "K", "group"]),
    ("identification", ["split"]),
    ("representation", []),
    ("perturbations", ["test", "kind"]),
]:
    x = pd.read_csv(F / (k + ".csv")).drop(columns="seed")
    x.groupby(["model"] + cols).agg(["mean", "std"]).to_csv(F / (k + "_summary.csv"))
print("done")
