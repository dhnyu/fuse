from learn import jobs
from bank import A, O
from evaluate import refs, dest, tasks
from spatial import keys, measure, load
import numpy as np
import pandas as pd
import multiprocessing as mp
import time
from multiprocessing import sharedctypes

N = 9000


def score(pair):
    i, j = np.divmod(pair, N)
    cache[i, j] = cache[j, i] = measure(arr, i, j)


def fill(nn, pool):
    # Undirected pair lookup. Only score a pair on its first occurrence.
    n = np.asarray(nn, dtype="i")
    i = np.arange(N, dtype="i")[None, :, None]
    p = np.minimum(n, i) * N + np.maximum(n, i)
    miss = np.unique(p[~seen.ravel()[p]])
    if len(miss):
        pool.map(score, np.array_split(miss, (len(miss) + 1023) // 1024))
        seen.ravel()[miss] = True
    return len(miss)


def epoch(job, pool):
    root = dest(*job)
    nn = np.load(root / "nn.npy")[:, :, :5]
    count = fill(nn, pool)
    summary = []
    for e, ids in enumerate(nn):
        v = cache[ix, ids]
        summary.append(
            [
                e,
                *np.nanmean(v, axis=(0, 1), dtype="d"),
                *np.nanmean(v[all3], axis=(0, 1), dtype="d"),
            ]
        )
    pd.DataFrame(
        summary, columns=["epoch", *keys, *["complete_" + k for k in keys]]
    ).to_csv(root / "geo.csv", index=False)
    print(job, count, seen.sum(), flush=True)


def selected(task, pool):
    m, s, ep = task
    d = A / "test" / f"{m}_{s}_{ep}"
    nn = np.load(d / "rank.npy")
    fill(nn, pool)
    rows = []
    for mode, r in zip(["standard", "nonlocal"], nn):
        z = cache[ix, r]
        if mode == "nonlocal":
            np.save(d / "pairs.npy", z)
        for k in [1, 5, 10]:
            for group, sel in [
                ("all", np.ones(N, bool)),
                ("all_types", all3),
                ("sparse", (cnt.sum(1) <= 20) & (cnt.sum(1) > 0)),
                ("empty", cnt.sum(1) == 0),
            ]:
                v = z[sel, :k]
                den = np.isfinite(v).sum((0, 1))
                rows.append(
                    [
                        mode,
                        k,
                        group,
                        sel.sum(),
                        *(np.nansum(v, (0, 1), dtype="d") / np.where(den, den, np.nan)),
                        *den,
                    ]
                )
    pd.DataFrame(
        rows, columns=["mode", "K", "group", "n", *keys, *["n_" + k for k in keys]]
    ).to_csv(d / "geo.csv", index=False)


if __name__ == "__main__":
    cnt = np.load(O / "counts.npy")[:, :3]
    all3 = (cnt > 0).all(1)
    ix = np.arange(N)[:, None]
    arr = load()
    buf = sharedctypes.RawArray("f", N * N * 7)
    cache = np.frombuffer(buf, dtype="f").reshape(N, N, 7)
    seen = np.zeros((N, N), bool)
    todo = set(jobs)
    pending = [t for j in refs for t in tasks(*j)]
    with mp.get_context("fork").Pool(12) as pool:
        while todo or pending:
            for j in list(todo):
                if (dest(*j) / "done").exists():
                    epoch(j, pool)
                    todo.remove(j)
                    pending.extend(tasks(*j)[:-1])
            for task in pending.copy():
                if (A / "test" / ("%s_%s_%s" % task) / "rank.npy").exists():
                    selected(task, pool)
                    pending.remove(task)
            time.sleep(1)
    i, j = np.where(seen)
    np.savez(A / "pair_cache.npz", pair=(i * N + j).astype("i"), score=cache[i, j])
    print("done", len(i))
