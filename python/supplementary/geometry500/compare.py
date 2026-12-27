import json
import multiprocessing as mp
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from audit import retrieval, unit
from fit import model, seeds
from scipy.spatial.distance import cdist
from source500 import F, W
from spatial import keys, load, measure

base = Path(os.environ["D"]) / "experiments/ablation10_20261119"
old = base.parents[1] / "analysis_data/contrastive_20261215_1808"
panel = pd.read_csv(W / "evaluation.csv")
coords = panel[["center_x", "center_y"]].values
names = ["G0", "G0-B", "G0-R", "G0-P", "G0-equal", "G1", "FM-Init", "FM"]
netnames = [k + t for k in ["G2", "G3", "G4-Z", "G4-Q"] for t in ["-Init", ""]]
jobs = [(k, 0) for k in names] + [(k, s) for k in netnames for s in seeds]


def tag(m, s):
    return f"{m}_{s}"


@lru_cache(None)
def network(m, s):
    k = m[:2]
    a = model(k, s)
    a.load_state_dict(
        torch.load(
            W / "runs" / f"{k}-{s}" / ("init.pt" if m.endswith("Init") else "best.pt"),
            map_location="cpu",
            weights_only=True,
        )
    )
    return a if m.startswith("G4-Q") else a[0]


@torch.no_grad()
def encode(m, s, x):
    if m == "G0":
        return x
    if m == "G0-equal":
        return unit(x.reshape(*x.shape[:-1], 3, 257)).reshape(x.shape)
    if m.startswith("G0-"):
        j = "BRP".index(m[-1])
        return x[..., 257 * j : 257 * (j + 1)]
    if m == "G1":
        p = np.load(W / "pca.npz")
        return (x - p["mean"]) @ p["axes"]
    return network(m, s)(torch.tensor(x, dtype=torch.float)).numpy()


def diagnostics(z):
    u = unit(z)
    v = u - u.mean(0)
    a = np.linalg.eigvalsh(v.T @ v).clip(0)[::-1]
    a /= a.sum()
    pair = (u * np.roll(u, 313, axis=0)).sum(1)
    return dict(
        dim=u.shape[1],
        norm=np.linalg.norm(z, axis=1).mean(),
        rank=np.exp(-a @ np.log(a + 1e-20)),
        pr=1 / (a @ a),
        pc95=1 + np.searchsorted(a.cumsum(), 0.95),
        cos=pair.mean(),
        sd=pair.std(),
        p05=np.quantile(pair, 0.05),
        p95=np.quantile(pair, 0.95),
    )


def embed(job):
    m, s = job
    au = []
    row = dict(model=m, seed=s)
    for split in ["validation", "evaluation"]:
        x = np.load(W / (split + "_features.npy"), mmap_mode="r")
        if m.startswith("FM"):
            if split == "evaluation":
                g = np.load(
                    base / "FM/embeddings.npy" if m == "FM" else old / "initial_raw.npy"
                )
                assert np.allclose(
                    unit(g),
                    np.load(old / ("FM.npy" if m == "FM" else "Init.npy")),
                    atol=1e-6,
                )
                continue
            v = np.load(old / "validation.npz")
            assert (
                list(v["ids"]) == pd.read_csv(W / "validation.csv").scene_id.to_list()
            )
            y = v["features"][int(m == "FM"), :, :256]
            z = np.concatenate([y[2000:, None], y[:2000].reshape(1000, 2, 256)], 1)
        else:
            z = encode(m, s, x)
        g = z[:, 0]
        nonempty = np.any(x[:, 0] != 0, axis=1)
        au.append(row | dict(split=split, **retrieval(z)))
        if split == "evaluation":
            au.append(row | dict(split="nonempty_gallery", **retrieval(z[nonempty])))
    np.save(W / "vectors" / (tag(m, s) + ".npy"), unit(g.astype(float)))
    print("embed", job, flush=True)
    return au, row | diagnostics(g.astype(float))


def top(scores):
    # Stable index order for boundary ties, including empty scenes.
    idx = np.argpartition(-scores, 10, axis=1)[:, :11]
    val = np.take_along_axis(scores, idx, 1)
    idx = np.take_along_axis(idx, np.lexsort((idx, -val), axis=1), 1)
    for i in np.flatnonzero(
        scores[np.arange(len(idx)), idx[:, 9]]
        == scores[np.arange(len(idx)), idx[:, 10]]
    ):
        idx[i] = np.argsort(-scores[i], kind="stable")[:11]
    return idx[:, :10]


def score(job):
    m, s = job
    k = tag(m, s)
    if m != "Random":
        z = np.load(W / "vectors" / (k + ".npy"))
    rng = np.random.default_rng(2512)
    ranks = [[], []]
    out = []
    for start in range(0, 9000, 300):
        ix = np.arange(start, start + 300)
        mat = z[ix] @ z.T if m != "Random" else rng.random((300, 9000))
        mat[np.arange(300), ix] = -np.inf
        ranks[0].append(top(mat))
        mat[cdist(coords[ix], coords) < 2000] = -np.inf
        ranks[1].append(top(mat))
    nn = np.array([np.vstack(r) for r in ranks])
    np.save(W / "ranks" / (k + ".npy"), nn)
    nonempty = counts.sum(1) > 0
    for mode, ids in zip(["standard", "nonlocal"], nn):
        r = np.vstack(
            [
                measure(arr, i.repeat(10), ids[i].ravel())
                for i in np.array_split(np.arange(9000), 60)
            ]
        ).reshape(9000, 10, -1)
        if mode == "nonlocal":
            np.save(W / "ranks" / (k + "_metrics.npy"), r)
        for n in [1, 5, 10]:
            for group, ix in [
                ("all", np.ones(9000, bool)),
                ("observed", nonempty),
                ("all_types", (counts > 0).all(1)),
                ("empty", ~nonempty),
                ("sparse", nonempty & (counts.sum(1) <= 20)),
            ]:
                a = r[ix, :n]
                den = np.isfinite(a).sum((0, 1))
                out.append(
                    dict(
                        model=m,
                        seed=s,
                        mode=mode,
                        K=n,
                        group=group,
                        N=ix.sum(),
                        **dict(
                            zip(keys, np.nansum(a, (0, 1)) / np.where(den, den, np.nan))
                        ),
                        **dict(zip(["n_" + v for v in keys], den)),
                    )
                )
    print("score", job, flush=True)
    return out


if __name__ == "__main__":
    assert (W / "end").exists()
    assert (pd.read_csv(base / "scene_ids.csv").scene_id == panel.scene_id).all()
    for d in ["vectors", "ranks"]:
        (W / d).mkdir(exist_ok=True)
    hist = []
    runs = []
    for p in sorted((W / "runs").glob("*/done")):
        r = json.loads(p.read_text())
        runs.append(r)
        hist.append(
            pd.read_csv(p.parent / "history.csv").assign(
                model=r["model"], seed=r["seed"]
            )
        )
    assert len(runs) == 9
    df = pd.DataFrame(runs)
    assert df[df.model != "G2"].groupby("seed").init_hash.nunique().max() == 1
    df.to_csv(F / "runs.csv", index=False)
    pd.concat(hist).to_csv(F / "history.csv", index=False)
    x = np.load(W / "training_features.npy")[:, 0]
    a, v = np.linalg.eigh(np.cov(x.T))
    np.savez(
        W / "pca.npz",
        mean=x.mean(0),
        axes=v[:, ::-1][:, :128],
        cum=np.cumsum(a[::-1]) / a.sum(),
    )
    counts = np.load(W / "counts.npy")[:, :3]
    arr = load()
    with mp.get_context("fork").Pool(10) as pool:
        records, diag = zip(*pool.map(embed, jobs, 1))
        pd.DataFrame(sum(records, [])).to_csv(F / "identification.csv", index=False)
        pd.DataFrame(diag).to_csv(F / "representation.csv", index=False)
        rows = pool.map(score, [("Random", 0)] + jobs, 1)
    pd.DataFrame(sum(rows, [])).to_csv(F / "geographic.csv", index=False)
