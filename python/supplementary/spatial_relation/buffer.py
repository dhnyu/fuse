"""Counterfactual addition of strictly outside features at the same observed anchor."""

import os
import pickle
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import pyogrio
import shapely as sh
from graph import root, rows, scenes
from scipy.spatial import cKDTree


def outside(num):
    c = scenes.loc[num, ["center_x", "center_y"]].to_numpy(float)
    a = pickle.loads((root / "input" / str(num)).read_bytes())[0]
    g = sh.from_wkb(a.observed_geometry.values)
    box = sh.box(*(c - 250), *(c + 250))
    cand = all_g[tree.query(sh.box(*(c - 300), *(c + 300)))]
    cand = cand[~sh.intersects(box, cand)]
    i, j = sh.STRtree(cand).query(g, predicate="dwithin", distance=50.0)
    d = sh.distance(g[i], cand[j])
    v = pd.read_parquet(
        root / "measure" / str(num), columns=["alld8", "border", "kind", "clip"]
    )
    v["scene"] = num
    for r in [25, 50]:
        v["outside" + str(r)] = rows(i[d <= r], len(g))
        v["replace" + str(r)] = (
            rows(
                i[(d <= r) & (d < np.nan_to_num(v.alld8.values[i], nan=np.inf) - 1e-9)],
                len(g),
            )
            > 0
        )
    return v


if __name__ == "__main__":
    blocks = []
    for k, layer in zip("BRP", ["buildings", "links", "points"]):
        meta, tab = pyogrio.read_arrow(
            os.environ["D"] + f"/study_data/seoul_{k}.gpkg", layer=layer, columns=[]
        )
        assert "5186" in meta["crs"]
        blocks.append(sh.from_wkb(tab.column(0).to_numpy()))
        print(k, len(blocks[-1]))
    all_g = np.concatenate(blocks)
    tree = sh.STRtree(all_g)
    print(outside(1).head())
    with ThreadPoolExecutor(12) as pool:
        v = pd.concat(pool.map(outside, range(2421)))
    v.to_parquet(root / "buffer.parquet", index=False)
    v["band"] = pd.cut(v.border, [-1, 10, 25, 50, 100, 251])
    v.groupby(["band", "kind", "clip"], observed=True).agg(
        n=("kind", "size"),
        out25=("outside25", "mean"),
        out50=("outside50", "mean"),
        change25=("replace25", "mean"),
        change50=("replace50", "mean"),
    ).to_csv(root / "buffer.csv")
    f = pd.read_csv(os.environ["IP"] + "/index.csv")
    centers = lambda split: f.loc[f.part == split, ["center_x", "center_y"]].values
    res = []
    for split in ["validation", "evaluation"]:
        d = cKDTree(centers("training")).query(centers(split), p=np.inf)[0]
        for b in [0, 25, 50, 100]:
            res.append(
                {
                    "split": split,
                    "buffer": b,
                    "n": len(d),
                    "overlap": (d < 500 + 2 * b).sum(),
                    "independent": (d >= 500 + 2 * b).sum(),
                }
            )
    pd.DataFrame(res).to_csv(root / "split.csv", index=False)
