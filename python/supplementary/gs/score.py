import os
import sys
import time
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import pandas as pd
from spatial import keys, load, measure

U, V, A = [Path(os.environ[k]) for k in ["U", "V", "A"]]
N = 9000
names = keys + [
    k + x for k in "BRP" for x in ["1joint", "2joint", "4joint", "cond", "disjoint"]
]
ix = np.arange(N)[:, None]


def calculate(p):
    i, j = np.divmod(p, N)
    v = measure(arr, i, j)
    out = [v]
    for l in levels:
        for x in l:
            r = (x[i] * x[j]).sum(1)
            out.append(r[:, None])
        occ = out.pop()[:, 0]
        joint = out[-1][:, 0]
        out.extend(
            [
                np.divide(joint, occ, out=np.full(len(i), np.nan), where=occ > 0)[
                    :, None
                ],
                np.where(np.isnan(joint), np.nan, occ == 0)[:, None],
            ]
        )
    cache[i, j] = np.hstack(out)


def fill(r):
    p = np.minimum(ix, r) * N + np.maximum(ix, r)
    q = np.unique(p[~done.ravel()[p]])
    if len(q):
        pool.map(calculate, np.array_split(q, (len(q) + 511) // 512))
        done.ravel()[q] = True
    return cache[np.minimum(ix, r), np.maximum(ix, r)]


def summarize(r):
    return np.nanmean(r, axis=-2, dtype="d")


def selected(k, r):
    rows = []
    for mode, x in zip(["std", "nl"], r):
        y = fill(x.astype(int))
        for n in [1, 5, 10]:
            u = summarize(y[:, :n])
            rows.append([k, mode, n, *np.nanmean(u, 0), *np.isfinite(u).sum(0)])
            if mode == "nl" and n == 5:
                np.save(U / "pairs" / (k + ".npy"), u.astype("f"))
    return rows


def output(rows, path):
    pd.DataFrame(
        rows, columns=["model", "mode", "K", *names, *["n_" + k for k in names]]
    ).to_csv(path, index=False)


def epoch(d):
    rows = []
    for e in range(201):
        r = np.load(d / f"r{e}.npz")["id"].astype(int)
        v = fill(r)
        same = lambda a: np.mean((a[:, :, None] == r[:, None, :]).any(-1))
        if e == 0:
            init = prev = r
        rows.append([e, *np.nanmean(summarize(v), 0), 1 - same(prev), same(init)])
        prev = r
    pd.DataFrame(rows, columns=["epoch", *names, "turnover", "overlap"]).to_csv(
        d / "quality.csv", index=False
    )
    print(d.name, done.sum(), flush=True)


if __name__ == "__main__":
    (U / "pairs").mkdir(exist_ok=True)
    arr = load()
    levels = []
    t = np.load(U / "evaluation_origgrid.npy")[:, 0]
    for a, b in [(0, 34), (37, 44), (47, 64)]:
        x = t[:, a:b]
        x = x / np.where(
            x.sum((1, 2), keepdims=True) > 0, x.sum((1, 2), keepdims=True), np.nan
        )
        levels.append(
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
    cache = np.memmap(
        U / "spatial.bin",
        mode="w+" if not (U / "spatial.bin").exists() else "r+",
        dtype="f",
        shape=(N, N, len(names)),
    )
    done = np.zeros((N, N), bool)
    if (U / "seen.npy").exists():
        done.ravel()[np.load(U / "seen.npy")] = True
    with get_context("fork").Pool(14) as pool:
        rows = []
        for f in sorted((U / "base").glob("*_rank.npy")):
            rows.extend(selected(f.name[:-9], np.load(f)))
            print(f.name, done.sum(), flush=True)
        output(rows, V / "baseline.csv")
        np.save(U / "seen.npy", np.flatnonzero(done).astype("i"))
        if "all" in sys.argv or "final" in sys.argv:
            pending = {
                k + "-" + str(s)
                for k in ["A", "B", "D", "Dp", "Random"]
                for s in [152973715, 101, 202]
            }
            if "final" in sys.argv:
                pending.update("Ext-" + str(i) for i in [152973715, 101, 202])
            while pending:
                for k in list(pending):
                    d = U / "runs" / k
                    if (d / "done").exists():
                        if not (d / "quality.csv").exists():
                            epoch(d)
                        pending.remove(k)
                        np.save(U / "seen.npy", np.flatnonzero(done).astype("i"))
                if pending:
                    time.sleep(4)
            while not (
                U
                / "selected"
                / ("extra_complete" if "final" in sys.argv else "complete")
            ).exists():
                time.sleep(2)
            for f in sorted((U / "selected").glob("*_rank.npy")):
                rows.extend(selected(f.name[:-9], np.load(f)))
            output(rows, V / "results.csv")
            np.save(U / "seen.npy", np.flatnonzero(done).astype("i"))
