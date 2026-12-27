"""Pair-wise non-Fourier evaluation, using Geometry500 and GS measurements."""

import os
import warnings
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import raster_eval as surfaces
import score
from reduced import out

U = Path(os.environ["U"])
X = Path(os.environ["X"])
Y = Path(os.environ["Y"])
N = 9000
extra = ["B100", "R100", "P100"]
names = score.names + extra + surfaces.names


def calculate(p):
    i, j = np.divmod(p, N)
    missing = ~known[i, j]
    if missing.any():
        score.calculate(p[missing])
    a = [(x[i] * x[j]).sum(1) for x in grids]
    cache[i, j] = np.column_stack([score.cache[i, j], *a, surfaces.measure(i, j)])


def prepare():
    global grids, cache, known, pool, done
    warnings.filterwarnings("ignore", message="Mean of empty slice")
    surfaces.collect()
    score.arr = score.load()
    score.levels = []
    grids = []
    t = np.load(U / "evaluation_origgrid.npy", mmap_mode="r")[:, 0]
    u = np.load(U / "eval5.npy", mmap_mode="r")
    for a, b in [(0, 34), (37, 44), (47, 64)]:
        x = t[:, a:b]
        n = x.sum((1, 2), keepdims=True)
        x = x / np.where(n > 0, n, np.nan)
        score.levels.append(
            [
                np.sqrt(q.reshape(N, -1))
                for q in [
                    x.sum(-1),
                    x.reshape(N, b - a, 2, 2, 2, 2).sum((3, 5)),
                    x,
                    x.sum(1),
                ]
            ]
        )
        v = u[:, a:b].reshape(N, -1)
        grids.append(
            np.sqrt(
                v
                / np.where(v.sum(1, keepdims=True) > 0, v.sum(1, keepdims=True), np.nan)
            )
        )
    # copy-on-write for existing research results
    score.cache = np.memmap(
        X / "spatial.bin", mode="c", dtype="f", shape=(N, N, len(score.names))
    )
    known = np.zeros((N, N), bool)
    known.ravel()[np.load(X / "seen.npy")] = True
    base = out
    cache = np.memmap(
        base / "metrics.bin",
        mode="r+" if (base / "metrics.bin").exists() else "w+",
        dtype="f",
        shape=(N, N, len(names)),
    )
    done = np.memmap(
        base / "done.bin",
        mode="r+" if (base / "done.bin").exists() else "w+",
        dtype=bool,
        shape=N * N,
    )
    pool = get_context("fork").Pool(10)


def fill(ids):
    p = np.minimum(score.ix, ids) * N + np.maximum(score.ix, ids)
    q = np.unique(p[~done[p]])
    if len(q):
        pool.map(calculate, np.array_split(q, (len(q) + 127) // 128))
        done[q] = True
    return cache.reshape(N * N, -1)[p]


def add(df):
    df["G"] = (df.B5 + (df.Rbuf + df.axis + df.R50) / 3 + df.KDE) / 3
    for k, f in [
        ("J", "4joint"),
        ("Global", "1joint"),
        ("Conditional", "cond"),
        ("Empty", "disjoint"),
        ("J100", "100"),
    ]:
        df[k] = df[[a + f for a in "BRP"]].mean(axis=1)
    return df
