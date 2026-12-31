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
    m,
    shape,
)
from data import frame, raw, take
from dimensions import config, out, plan
from evaluate import invert, nums
from panel import indices
from retrieval import centered, rank_corr
from search_dims import compare, top
from stages import features, fresh, prior, root, states
from torch.nn import functional as F


@torch.inference_mode()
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
            target = root / f"search_{split}_{k}_{policy}_{v}.csv"
            if target.exists():
                continue

            records = []
            start = time.time()
            for ep in sorted(set(states(v).values())):
                panel = features(v, ep, k, split, ix)
                neighbors = {}
                for stage, u in panel.items():
                    unit = F.normalize(u.double())
                    cos = (unit[q] @ unit.T).numpy()
                    ranked = top(cos, eligible, 20)
                    assert eligible[q[:, None], ranked].all()
                    neighbors[stage] = ranked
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
                        for ref, other in neighbors.items():
                            if ref != stage:
                                vals["overlap_" + ref] = (
                                    (ranked[:, :K, None] == other[:, None, :K]).any(2).mean()
                                )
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
    vs = prior if sys.argv[1] == "A" else fresh
    vs = vs[int(sys.argv[2]) :: int(sys.argv[3])]
    for split in ("validation", "evaluation"):
        for k in "BRP":
            evaluate(k, split, vs)
