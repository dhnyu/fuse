"""Source-unique cosine retrieval. Geographic criteria are kept separate."""

import sys
import time
import warnings

import numpy as np
import pandas as pd
import shapely as sh
import torch
from common_dims import (
    categorical,
    deltas,
    features,
    m,
    shape,
    states,
    trials,
)
from data import frame, raw, take
from dimensions import config, out, plan, runs
from evaluate import invert, nums
from panel import indices
from retrieval import centered, rank_corr, shape_distance
from torch.nn import functional as F


def compare(k, q, j, gt, x, g, z, angle, size):
    result = {}
    for key, y in gt.items():
        result[key] = np.where(y[q, None] >= 0, (y[q, None] == y[j]).astype(float), np.nan)
    if k == "P":
        result["prefix"] = sum(np.nan_to_num(result[f"L{i}"]) for i in range(1, 7))
    else:
        result["size"] = np.abs(size[q, None] - size[j])
        result["logsize"] = np.abs(np.log(size[q, None] / size[j]))
        result["axis"] = abs((angle[q, None] - angle[j] + 90) % 180 - 90)
        result["shape"] = shape_distance(k, g, q, j)
        result["fourier"] = np.stack([(z[r] @ z[t].T) for r, t in zip(q, j)])
        for name, y in x.items():
            result[name] = np.abs(y[q, None] - y[j])
    return result


def top(scores, ok, K):
    # Ties at 7 decimal places use the immutable source-unique panel order.
    scores = np.where(ok, np.round(scores, 7), -np.inf)
    bound = np.partition(scores, -K, axis=1)[:, -K]
    rows = []
    for row, v in zip(scores, bound):
        a = np.flatnonzero(row > v)
        b = np.flatnonzero(row == v)
        rows.append(np.r_[a[np.argsort(-row[a], kind="stable")], b[: K - len(a)]])
    return np.stack(rows)


def evaluate(k, split, vs):
    n = 8192 if split == "validation" else 32768
    ix = indices(split, k)["ix"][:n]
    a = take(raw(split, k), ix)
    centers = frame(split)[["center_x", "center_y"]].values[a["scene"].numpy()]
    q = np.arange(plan["queries"])
    ok = np.stack([np.linalg.norm(centers - centers[j], axis=1) >= 2000 for j in q])
    gt = categorical(k, split, ix, a)
    x = {}
    g = z = angle = size = None
    if k != "P":
        meta = shape(k, split, ix)
        angle = meta["angle"]
        size = meta["size"]
        if split == "evaluation":
            g = centered(k, meta)
        else:
            g = sh.from_wkb(pd.read_parquet(out / f"gis_{k}.parquet").wkb.values)
            xy, i = sh.get_coordinates(g, return_index=True)
            xy -= sh.get_coordinates(sh.centroid(g))[i]
            g = sh.set_coordinates(g, xy)
        mag, c, s = a["geo"].chunk(3, 1)
        z = F.normalize(torch.cat([mag.expm1() * c, mag.expm1() * s], 1)).numpy()
        for j, key in enumerate(nums[k]):
            x[key] = invert(a["num"][:, j], key, m).numpy()
            x[key][a["num"][:, j + len(nums[k])].numpy() > 0] = np.nan
    for policy in ["include", "exclude6", "exclude5"] if k == "P" else ["include"]:
        eligible = ok.copy()
        if policy != "include":
            y = gt["path" + policy[-1]]
            eligible &= y[q, None] != y[None, :]
        rng = np.random.default_rng(config["probe_seed"])
        sample = np.stack([rng.choice(np.flatnonzero(mask), 256, replace=False) for mask in eligible])

        def distances(j):
            return compare(k, q, j, gt, x, g, z, angle, size)

        random = distances(sample)
        for v in vs:
            target = out / f"search_{split}_{k}_{policy}_{v}.csv"
            if target.exists():
                continue
            while v in runs and not (out / v / "done").exists():
                time.sleep(4)
            records = []
            start = time.time()
            for ep in sorted(set(states(v).values())):
                for stage, u in features(v, ep, k, split, ix).items():
                    unit = F.normalize(u.double())
                    cos = (unit[q] @ unit.T).numpy()
                    ranked = top(cos, eligible, 20)
                    assert eligible[q[:, None], ranked].all()
                    picked = distances(ranked)
                    rho = {}
                    sims = np.take_along_axis(cos, sample, axis=1)
                    for key, y in random.items():
                        good = np.isfinite(y).all(1) & (np.ptp(y, axis=1) > 0)
                        if good.any():
                            direction = 1 if key in (*gt.keys(), "prefix", "fourier") else -1
                            rho["rho_" + key] = rank_corr(sims[good], direction * y[good]).mean()
                    for K in plan["top"]:
                        with warnings.catch_warnings():
                            warnings.simplefilter("ignore", RuntimeWarning)
                            vals = {
                                key: np.nanmean(np.nanmean(y[:, :K], axis=1))
                                for key, y in picked.items()
                            }
                        for state, epoch in states(v).items():
                            if epoch == ep:
                                records.append(
                                    dict(
                                        model=v,
                                        state=state,
                                        epoch=ep,
                                        split=split,
                                        stage=stage,
                                        kind=k,
                                        policy=policy,
                                        K=K,
                                        **vals,
                                        **rho,
                                    )
                                )
            print(split, k, policy, v, round(time.time() - start, 2))
            deltas(pd.DataFrame(records), ["model", "kind", "policy", "stage", "K"]).to_csv(
                target, index=False
            )


if __name__ == "__main__":
    evaluate(sys.argv[1], sys.argv[2], sys.argv[3:] or trials)
