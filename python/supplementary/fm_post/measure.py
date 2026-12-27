"""Exact per-query scores. Compute every distinct unordered pair only once."""

import os
import time

import numpy as np
import pairs
import pandas as pd
from reduced import out, report, scenes
from scipy.spatial.distance import cdist
from threadpoolctl import threadpool_limits

N = 9000
refs = {
    "FM-Init": "FM-Init",
    "FM": "FM",
    "G0-equal": "G0-equal",
    "G5": "G5_152973715",
    "GS1": "GS1_0.5",
    "GS2": "GS2_0.5",
}


def reuse(m, key, dist):
    z = np.load(pairs.U / "base" / f"{key}.npy", mmap_mode="r")
    r = np.load(pairs.U / "base" / f"{key}_rank.npy").astype("i")
    a = np.empty(r.shape)
    for i in range(0, N, 32):
        idx = slice(i, i + 32)
        x = z[idx].astype("d")
        x /= np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)
        for h in range(2):
            y = z[r[h, idx]].astype("d")
            y /= np.maximum(np.linalg.norm(y, axis=-1, keepdims=True), 1e-12)
            a[h, idx] = np.einsum("nd,nkd->nk", x, y)
    meters = dist[np.arange(N)[:, None], r]
    assert (meters[1] >= 2000).all()
    np.savez(out / f"{m}.npz", id=r, score=a, distance=meters)


def statistics(z, x0, c0):
    x = z - z.mean(0)
    c = x.T @ x
    eig = np.maximum(np.linalg.eigvalsh(c), 0)
    q = eig[eig > 0] / eig.sum()
    u = z / np.linalg.norm(z, axis=1, keepdims=True)
    # Upper triangle only; no similarity matrix on disk.
    vals = np.empty(N * (N - 1) // 2, dtype="f")
    start = 0
    for i in range(0, N, 500):
        chunk = u[i : i + 500] @ u[i:].T
        for j, row in enumerate(chunk):
            a = row[j + 1 :]
            vals[start : start + len(a)] = a
            start += len(a)
    assert start == len(vals)
    m = vals.mean(dtype="d")
    s = vals.std(dtype="d")
    p = np.quantile(
        vals, [0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99], overwrite_input=True
    )
    return dict(
        effective_rank=np.exp(-q @ np.log(q)),
        PR=1 / (q @ q),
        CKA=np.linalg.norm(x0.T @ x) ** 2 / (np.linalg.norm(c0) * np.linalg.norm(c)),
        cosine=m,
        cosine_sd=s,
        **dict(zip("p01 p05 p25 p50 p75 p95 p99".split(), p)),
    )


def evaluate(m, e, source, first, prev, x0, c0, dist):
    name = m if e < 0 else f"{m}-{e}"
    with np.load(source) as f:
        r = f["id"]
        s = f["score"]
        d = f["distance"]
        assert (
            r.shape == (2, N, 10)
            and (d[1] >= 2000).all()
            and (r != np.arange(N)[:, None]).all()
        )
        assert (np.diff(np.sort(r, axis=2), axis=2) > 0).all() and (
            np.diff(s, axis=2) <= 1e-12
        ).all()
        assert np.allclose(d, dist[np.arange(N)[:, None], r], atol=1e-7, rtol=0)
        diag = {}
        if e >= 0:
            z = np.load(out / "main" / m / f"z{e}.npy").astype("d")
            norms = np.linalg.norm(z, axis=1)
            assert np.allclose(f["norm"], norms, rtol=1e-6)
            assert str(f["sha256"]) == hashes.loc[(m, e)]
            diag = dict(
                altered=int(f["altered"]),
                gpu_seconds=float(f["gpu_seconds"]),
                cpu_seconds=float(f["cpu_seconds"]),
                norm=norms.mean(),
                norm_sd=norms.std(),
                seconds=float(f["seconds"]),
                gpu0_peak=int(f["peak"]),
            )
            with threadpool_limits(limits=4, user_api="blas"):
                diag.update(statistics(z, x0, c0))
            u = z / norms[:, None]
            rng = np.random.default_rng(152973715 + e)
            queries = np.r_[20, rng.choice(N, 5, replace=False)]
            sim = u[queries] @ u.T
            sim[np.arange(len(queries)), queries] = -np.inf
            for mode in range(2):
                if mode:
                    sim[dist[queries] < 2000] = -np.inf
                a = np.argsort(-sim, kind="stable")[:, :10]
                assert np.array_equal(a, r[mode, queries])
                diag[f"check_err{mode}"] = np.max(
                    abs(s[mode, queries] - np.take_along_axis(sim, a, 1))
                )
                assert diag[f"check_err{mode}"] < 1e-10
            if e == 0:
                assert np.array_equal(r, first)
                if m == "FM1":
                    assert np.array_equal(s, np.load(out / "main/FM0/r0.npz")["score"])
    rows = []
    for j, mode in enumerate(["standard", "nonlocal"]):

        def overlap(b, k):
            return (r[j, :, :k, None] == b[j, :, None, :k]).any(-1).mean()

        change = dict(
            top1_init=overlap(first, 1),
            overlap5=overlap(first, 5),
            overlap10=overlap(first, 10),
        )
        if e > 0:
            change.update(turnover=1 - overlap(prev, 5), retained=overlap(prev, 1))
        vals = pairs.fill(r[j])
        for k in [1, 5, 10]:
            df = pairs.add(
                pd.DataFrame(np.nanmean(vals[:, :k], axis=1), columns=pairs.names)
            )
            if k == 5 and j == 1:
                df.to_parquet(out / "main/paired" / f"{name}.parquet")
            rows.append(
                dict(
                    model=m,
                    epoch=e,
                    mode=mode,
                    K=k,
                    **diag,
                    **change,
                    top5=s[j, :, :5].mean(),
                    gap=(s[j, :, 0] - s[j, :, 4]).mean(),
                    **df.mean().to_dict(),
                    **{"n_" + key: v for key, v in df.count().items()},
                )
            )
    path = out / "main/rows" / f"{name}.csv"
    pd.DataFrame(rows).to_csv(path.with_suffix(".tmp"), index=False)
    os.replace(path.with_suffix(".tmp"), path)
    print(time.strftime("%T"), name, rows[4]["G"], rows[4]["J"], flush=True)


if __name__ == "__main__":
    hashes = pd.read_csv(report / "inventory.csv").set_index(["model", "epoch"]).sha256
    (out / "main/rows").mkdir(exist_ok=True)
    (out / "main/paired").mkdir(exist_ok=True)
    pairs.prepare()
    frame = scenes("evaluation")
    xy = frame[["center_x", "center_y"]].to_numpy()
    dist = cdist(xy, xy)
    while not (out / "main/FM0/r0.npz").exists():
        time.sleep(2)
    x0 = np.load(out / "main/FM0/z0.npy").astype("d")
    x0 -= x0.mean(0)
    c0 = x0.T @ x0
    first = np.load(out / "main/FM0/r0.npz")["id"]
    for m, key in refs.items():
        if not (out / f"{m}.npz").exists():
            reuse(m, key, dist)
        if not (out / "main/rows" / f"{m}.csv").exists():
            evaluate(m, -1, out / f"{m}.npz", first, None, x0, c0, dist)
    prev = {}
    for e in range(201):
        for m in ["FM0", "FM1"] if e <= 119 else ["FM0"]:
            p = out / "main" / m / f"r{e}.npz"
            while not p.exists():
                time.sleep(3)
            if not (out / "main/rows" / f"{m}-{e}.csv").exists():
                evaluate(m, e, p, first, prev.get(m), x0, c0, dist)
            prev[m] = np.load(p)["id"]
    pairs.pool.close()
    pairs.pool.join()
    pairs.cache.flush()
    pairs.done.flush()
    print("unique", pairs.done.sum(), flush=True)
