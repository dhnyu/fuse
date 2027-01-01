"""Evaluate against identical observed G7 surroundings, never fed back as features."""

from functools import lru_cache

import numpy as np
import pandas as pd
from batches import config
from common_dims import classes, source_rows
from inputs import array
from links import base, frame, offset
from predict import artifacts, panel_file
from runtime import panels, states
from scipy.sparse import csr_matrix


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=1, keepdims=True), 1e-12)


def similarity(x):
    x = unit(x.astype(float))
    n = len(x)
    return (x.sum(0) @ x.sum(0) - (x * x).sum()) / (n * (n - 1))


def labels(s):
    t = array(s, "t")
    v = array(s, "y")[:, 0].copy()
    v[t == 1] += 1000
    v[array(s, "P")] = 2000 + classes(5)[source_rows(s)]
    return v


def gallery(s):
    n = 8192 if s == "validation" else 32768
    parts = panels(s)
    idx = np.concatenate([i[:n] for i in parts])
    loc = np.concatenate(
        [a + np.arange(n) for a in np.cumsum([0] + list(map(len, parts[:-1])))]
    )
    return n, idx, loc


def prep(s, graph="7"):
    prefix = s if graph=="7" else s+"G"+graph
    _n, idx, _loc = gallery(s)
    x = array(s, graph+"x")
    j = array(s, graph+"y")
    a = x.searchsorted(idx)
    b = x.searchsorted(idx, "right")
    count = b - a
    q = np.repeat(np.arange(len(a)), count)
    p = np.arange(len(q)) + np.repeat(a - np.r_[0, count.cumsum()[:-1]], count)
    dest = j[p]
    v = array(s, "xy")[dest] - array(s, "xy")[idx[q]]
    dirs = np.where(
        (v == 0).all(1),
        8,
        np.floor((np.arctan2(v[:, 1], v[:, 0]) + np.pi) * 4 / np.pi).astype(int) % 8,
    )
    sem = labels(s)
    dims = {
        "typ": array(s, "t")[dest],
        "sem": sem[dest] + 1,
        "size": np.searchsorted(
            [0, 10, 30, 100, 300, 1000, 3000], array(s, "size")[dest]
        ),
        "shape": np.searchsorted([1, 2, 4, 5, 8, 16, 32], array(s, "shape")[dest]),
        "distance": np.searchsorted([0, 5, 10, 25, 50], array(s, graph+"d")[p]),
        "direction": dirs,
        "topology": array(s, graph+"bit")[p],
    }
    from scipy.sparse import save_npz

    for k, cat in dims.items():
        z = csr_matrix(
            (1 / count[q], (q, cat)),
            shape=(len(idx), int(cat.max()) + 1),
            dtype=np.float32,
        )
        save_npz(base / (prefix + k + ".npz"), z)
    np.save(base / (prefix + "sem.npy"), sem[idx])


@lru_cache
def data(s):
    from scipy.sparse import load_npz

    n, idx, loc = gallery(s)
    scenes = np.searchsorted(array(s, "ptr"), idx, "right") - 1
    centers = frame[["center_x", "center_y"]].values[scenes + offset[s]]
    return (
        n,
        idx,
        loc,
        centers,
        np.load(base / (s + "sem.npy")),
        {
            k: load_npz(base / (s + k + ".npz"))
            for k in [
                "typ",
                "sem",
                "size",
                "shape",
                "distance",
                "direction",
                "topology",
            ]
        },
    )


def order(row, ok, k=20):
    ids = np.flatnonzero(ok)
    if len(ids) > k:
        a = row[ids]
        threshold = np.partition(a, -k)[-k]
        lead = ids[a > threshold]
        ids = np.r_[lead, ids[a == threshold][: k - len(lead)]]
    return ids[np.argsort(-row[ids], kind="stable")]


def run(name, both=False, output_dir=None):
    dest = base / "metrics" / (name+".search.csv") if both else artifacts(name) / "search.csv"
    if output_dir is not None:
        if not both:
            raise ValueError("A staging directory requires both evaluation graphs")
        dest = output_dir / dest.name
    if dest.exists():
        return
    records = []
    diag = []
    cfg = config(name)
    for s in ["validation", "evaluation"]:
        n, idx, loc, centers, y, hist = data(s)
        if both:
            from scipy.sparse import load_npz
            hist = {**hist, **{"G4_"+k:load_npz(base/(s+"G4"+k+".npz")) for k in hist}}
        h = array(s, "h" if cfg["pre"] else "h0")[idx]
        for ep in sorted(set(states(name).values())):
            layers = np.load(panel_file(name, ep, s), mmap_mode="r")[0][:, loc]
            for l, z in enumerate(layers, 1):
                for k, v in zip("ABRP", [z, *np.split(z, 3)]):
                    var = v.var(0)
                    sig = np.linalg.svd(v - v.mean(0), compute_uv=False)
                    prob = sig / max(1e-10, sig.sum())
                    rank = np.exp(-(prob * np.log(prob + 1e-30)).sum())
                    diag.append(
                        dict(
                            name=name,
                            split=s,
                            ep=ep,
                            layer=l,
                            kind=k,
                            rank=rank,
                            relative=rank / 32,
                            cos=similarity(v),
                            distinct=len(np.unique(np.round(v, 5), axis=0)) / len(v),
                            variance=var.mean(),
                            **{"v" + str(i): v1 for i, v1 in enumerate(var)},
                        )
                    )
            c = layers[-1]
            views = {
                "context": c,
                "combined": np.c_[h, c],
                "normalized": np.c_[unit(h[:, :64]), unit(h[:, 64:]), unit(c)],
            }
            if ep == 0 and (name.startswith("C0_") or not cfg["pre"]):
                views["entity"] = h
            for stage, z in views.items():
                u = unit(z.astype(float))
                for k, letter in enumerate("BRP"):
                    q = k * n + np.arange(512)
                    results = {p: [] for p in ["within", "same", "other", "mixed"]}
                    for start in range(0, len(q), 64):
                        ids = q[start : start + 64]
                        sim = np.round(u[ids] @ u.T, 7)
                        for i, row in zip(ids, sim):
                            far = (centers[:, 0] - centers[i, 0]) ** 2 + (
                                centers[:, 1] - centers[i, 1]
                            ) ** 2 >= 4e6
                            mix = order(row, far)
                            w = slice(k * n, (k + 1) * n)
                            same = y[w] == y[i]
                            valid = (y[i] >= 0) & (y[w] >= 0)
                            best = order(row[w], far[w]) + k * n
                            for policy, items in [
                                ("mixed", mix),
                                ("within", best),
                                ("same", order(row[w], far[w] & valid & same) + k * n),
                                (
                                    "other",
                                    order(row[w], far[w] & valid & ~same) + k * n,
                                ),
                            ]:
                                results[policy].append(
                                    np.pad(
                                        items, (0, 20 - len(items)), constant_values=-1
                                    )
                                )
                    for pol, arr in results.items():
                        j = np.array(arr)
                        ok = j >= 0
                        vals = {
                            "match": np.where(
                                (y[q, None] >= 0) & (y[j] >= 0),
                                y[j] == y[q, None],
                                np.nan,
                            ),
                            "type_match": (j // n == k).astype(float),
                        }
                        for key, t in hist.items():
                            v = abs(t[np.repeat(q, 20)] - t[j.flatten()]).sum(axis=1)
                            vals[key] = np.asarray(v).reshape(j.shape) * 0.5
                        for top in [1, 5, 10, 20]:
                            pick = ok[:, :top]
                            records.append(
                                dict(
                                    name=name,
                                    split=s,
                                    ep=ep,
                                    kind=letter,
                                    stage=stage,
                                    policy=pol,
                                    top=top,
                                    queries=pick.any(1).sum(),
                                    pairs=pick.sum(),
                                    **{
                                        key: np.nanmean(val[:, :top][pick])
                                        for key, val in vals.items()
                                    },
                                )
                            )
            print(name, s, ep, flush=True)
    pd.DataFrame(diag).to_csv(dest.with_suffix(".layers.csv") if both else artifacts(name) / "layers.csv", index=False)
    pd.DataFrame(records).to_csv(dest, index=False)


if __name__ == "__main__":
    for s in ["validation", "evaluation"]:
        prep(s)
