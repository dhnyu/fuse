import time

import numpy as np
import pandas as pd
import torch
from assess import Y, cp, ready
from run_obj import O, U, X
from scene import blocks

torch.set_num_threads(5)
grids = []
t = np.load(U / "eval5.npy")
for a, b in blocks:
    x = torch.tensor(t[:, a : b - 3].reshape(9000, -1))
    y = (x / x.sum(1, keepdim=True)).sqrt()
    grids.append((y @ y.T).numpy())
counts = np.load(O / "counts.npy")[:, :3]
g = np.load(U / "evaluation_origgrid.npy")[:, 0]
missing = g[:, 34].sum(1) / np.maximum(g[:, :37].sum((1, 2)), 1e-12)
masks = {
    "empty type": (counts == 0).any(1),
    "singleton": (counts == 1).any(1),
    "all present": (counts > 0).all(1),
    "A9 missing": missing > 0,
    "A9 complete": (missing == 0) & (counts[:, 0] > 0),
}


def compute(r):
    return np.column_stack(
        [np.nanmean(m[np.arange(9000)[:, None], r], 1) for m in grids]
    )


rows = []
sub = []
for d in ready():
    while not (d / "measures.csv").exists():
        time.sleep(3)
    full = np.load(d / "ids.npy")
    if not (d / "grid.npy").exists():
        np.save(d / "grid.npy", np.stack([np.nanmean(compute(r), 0) for r in full]))
    for c in cp:
        k = d.name + "_" + c
        for mode, r in zip(["std", "nl"], np.load(X / "selected" / (k + "_rank.npy"))):
            for n in [1, 5, 10]:
                p = compute(r[:, :n])
                rows.append([k, mode, n, *np.nanmean(p, 0), *np.isfinite(p).sum(0)])
        a = np.load(X / "pairs" / (k + ".npy"))
        for key, m in masks.items():
            v = a[m]
            sub.append([k, key, m.sum(), *np.nanmean(v, 0)])
    print(d.name)
import score

pd.DataFrame(rows, columns="model mode K B100 R100 P100 nB nR nP".split()).to_csv(
    Y / "grid.csv", index=False
)
pd.DataFrame(sub, columns=["model", "group", "n", *score.names]).to_csv(
    Y / "sparse.csv", index=False
)
