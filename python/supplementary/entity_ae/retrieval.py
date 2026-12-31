"""Source-unique, non-local cosine neighbors and geographic rank agreement."""

import json
import sys
from functools import lru_cache

import numpy as np
import pandas as pd
import shapely as sh
import torch
import torch.nn.functional as F
from data import device, frame, kinds, load, move, raw, root, take, w
from encoder import fields
from objective import config as cfg
from panel import indices, metadata, path
from probe import models, raw_features
from scipy.stats import rankdata


@lru_cache
def vectors(k):
    return np.memmap(w / f"meta/{k}.wkb", mode="r", dtype="u1")


def geometry(k, row):
    if k == "P":
        return sh.Point(row["cx"], row["cy"])
    p = row["offset"]
    return sh.from_wkb(vectors(k)[p : p + row["bytes"]].tobytes())


def centered(k, meta):
    g = np.array([geometry(k, r) for r in meta])
    xy, i = sh.get_coordinates(g, return_index=True)
    xy -= np.c_[meta["cx"], meta["cy"]][i]
    return sh.set_coordinates(g, xy)


def shape_distance(k, g, q, j):
    a, b = g[q, None], g[j]
    if k == "R":
        return sh.hausdorff_distance(a, b)
    area = sh.area(sh.intersection(a, b))
    return 1 - area / (sh.area(a) + sh.area(b) - area)


def rank_corr(x, y):
    u = rankdata(x, axis=1)
    v = rankdata(y, axis=1)
    u -= u.mean(1, keepdims=True)
    v -= v.mean(1, keepdims=True)
    return (u * v).sum(1) / np.maximum(np.linalg.norm(u, axis=1) * np.linalg.norm(v, axis=1), 1e-12)


def distances(k, a, meta, q, j, m):
    xy = a["xy"].numpy()
    b = a["bg"].numpy()
    out = {
        "position": np.linalg.norm(xy[q, None] - xy[j], axis=2),
        "environment": abs(b[q, None, :22] - b[j, :22]).sum(2) / 2,
        "dem": abs(meta["dem"][q, None] - meta["dem"][j]),
    }
    for t, key in enumerate(fields[k]):
        c = a["cat"][:, t].numpy()
        out[key] = np.where(
            c[q, None] < m["vocab"][key]["missing"], (c[q, None] != c[j]).astype(float), np.nan
        )
    out["semantic"] = out[fields[k][2 if k == "P" else 0]]
    if k != "P":
        out["size"] = abs(np.log(meta["size"][q, None] / meta["size"][j]))
        out["angle"] = abs((meta["angle"][q, None] - meta["angle"][j] + 90) % 180 - 90)
    return out


def retrieve(k, dev):
    split = "evaluation"
    rng = np.random.default_rng(cfg["probe_seed"])
    m = json.loads((root / "preprocessing.json").read_text())
    m["wave"] = torch.logspace(1, 3, 16).tolist()
    idx = indices(split, k)["ix"]
    a = move(take(raw(split, k), idx), "cpu")
    meta = metadata(split, k)[idx]
    centers = frame(split)[["center_x", "center_y"]].values[meta["scene"]]
    n = cfg["gallery"]
    count = cfg["queries"]
    q = np.r_[np.arange(count), np.where(np.load(root / f"{split}_{k}_new.npy")[idx])[0][:count]]
    assert len(q) == 2 * count
    valid = np.empty((len(q), n), bool)
    rand = []
    for i, r in enumerate(q):
        valid[i] = (np.linalg.norm(centers[:n] - centers[r], axis=1) >= 2000) & (
            meta["source"][:n] != meta["source"][r]
        )
        rand.append(rng.choice(np.flatnonzero(valid[i]), 256, replace=False))
    j = np.stack(rand)
    dist = distances(k, a, meta, q, j, m)
    if k != "P":
        g = centered(k, meta)
        dist["geometry"] = shape_distance(k, g, q, j)
    invalid = torch.as_tensor(~valid, device=dev)
    records = []
    allrows = []
    for model in ["Random"] + models:
        print(k, model)
        if model == "Random":
            z = {"random": None}
        elif model == "Raw":
            z = raw_features(move(a, dev), k, m)
        else:
            z = load(path(model, split, k))
        for stage, x in z.items():
            if x is not None:
                unit = F.normalize(x.to(dev))
                sim = (unit[q] @ unit[:n].T).masked_fill_(invalid, -torch.inf)
                # Stable gallery order breaks exact ties.
                ranked = torch.argsort(sim, dim=1, descending=True, stable=True)[:, :5].cpu().numpy()
                delta = 1 - sim.gather(1, torch.tensor(j, device=dev)).cpu().numpy()
            else:
                ranked = j[:, :5]
            assert valid[np.arange(len(q))[:, None], ranked].all()
            top = distances(k, a, meta, q, ranked, m)
            if k != "P":
                top["geometry"] = shape_distance(k, g, q, ranked)
            out = {}
            for key, value in top.items():
                good = np.isfinite(value).sum(1)
                if not good.any():
                    continue
                out[key] = np.where(good, np.nansum(value, 1) / good.clip(1), np.nan)
                if x is not None:
                    ok = np.isfinite(dist[key]).all(1) & (np.ptp(dist[key], axis=1) > 0)
                    if ok.any():
                        r = np.full(len(ok), np.nan)
                        r[ok] = rank_corr(delta[ok], dist[key][ok])
                        out["rho_" + key] = r
            df = pd.DataFrame(out)
            df["query"] = idx[q]
            df["model"] = model
            df["stage"] = stage
            df["group"] = np.repeat(["all", "new"], count)
            allrows.append(df)
            for group, part in df.groupby("group"):
                records.append(
                    dict(
                        model=model,
                        kind=k,
                        stage=stage,
                        group=group,
                        **part[list(out)].mean().to_dict(),
                    )
                )
            del x
        del z
    pd.DataFrame(records).to_csv(root / f"retrieval_{k}.csv", index=False)
    pd.concat(allrows).to_parquet(root / f"queries_{k}.parquet", index=False)


if __name__ == "__main__":
    lock, dev = device(int(sys.argv[1]))
    for k in sys.argv[2:] or kinds:
        retrieve(k, dev)
