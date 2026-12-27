import multiprocessing as mp
import os
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
import spatial as sp
from bank import O
from scene import U, blocks

X = Path(os.environ["X"])
n = 2421


def row(i):
    x = np.concatenate(
        [
            sp.measure(arr, np.full(len(j), i), j)
            for j in np.array_split(np.arange(n), 6)
        ]
    )
    z = np.stack([(a[i] * a).sum(1) for a in grids], 1)
    return np.stack(
        [
            np.nanmean(
                np.column_stack([x[:, 1], np.nanmean(x[:, 3:6], 1), x[:, 6]]), 1
            ),
            np.nanmean(z, 1),
        ],
        1,
    )


sp.raw = pickle.load(open(O / "training.wkb", "rb"))
sp.xy = pd.read_csv(O / "training.csv")[["center_x", "center_y"]].values
with mp.get_context("fork").Pool(10) as p:
    rows = p.map(sp.one, range(n))
arr = [np.stack(x) for x in list(zip(*rows))[:7]]
t = np.load(U / "training_origgrid.npy")[:, 0]
grids = []
for a, b in blocks:
    v = t[:, a : b - 3].reshape(n, -1)
    grids.append(
        np.sqrt(
            v / np.where(v.sum(1, keepdims=True) > 0, v.sum(1, keepdims=True), np.nan)
        )
    )
with mp.get_context("fork").Pool(10) as p:
    np.save(X / "independent.npy", np.stack(p.map(row, range(n))).astype("f"))
