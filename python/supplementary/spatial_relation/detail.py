"""Uncensored ranks and exact shortest routes to roads and other hosts on G0."""

import pickle
from multiprocessing import Pool

import numpy as np
import pandas as pd
import shapely as sh
from graph import root, scenes
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra


def detail(num):
    a, e, _ = pickle.loads((root / "input" / str(num)).read_bytes())
    n = len(a)
    g = sh.from_wkb(a.observed_geometry.values)
    xy = a[["observed_center_x_5186", "observed_center_y_5186"]].to_numpy()
    m = root / "measure" / str(num)
    cols = ["scene", "local", "inside", "host", "hosted", "old150", "all150"] + [
        p + q + str(k) for p in ["old", "all"] for q in "dp" for k in [1, 4, 8, 16, 32]
    ]
    v = pd.read_parquet(m, columns=cols)
    for p in ["old", "all"]:
        ok = ~v.inside if p == "old" else np.ones(n, bool)
        ids = np.where(ok)[0]
        for x in np.where(ok & (v[p + "150"] < min(32, len(ids) - 1)))[0]:
            y = ids[ids != x]
            d = sh.distance(g[x], g[y])
            order = np.lexsort((y, np.rint(d / 1e-9)))
            for k in [1, 4, 8, 16, 32]:
                if k <= len(y):
                    j = order[k - 1]
                    v.at[x, p + "d" + str(k)] = d[j]
                    v.at[x, p + "p" + str(k)] = np.linalg.norm(xy[x] - xy[y[j]])
    mat = csr_matrix(
        (np.ones(len(e)), (e.source_local_entity_id, e.destination_local_entity_id)),
        shape=(n, n),
    )
    roads = np.where(a.kind == "R")[0]
    v["roadHop"] = (
        dijkstra(mat, indices=roads, min_only=True, unweighted=True)
        if len(roads)
        else np.inf
    )
    # Nearest other occupied host. Internal POIs are leaves.
    h = np.where(v.hosted > 0)[0]
    dist = np.full(n, np.inf)
    if len(h) > 1:
        z = dijkstra(mat, indices=h, unweighted=True)[:, h]
        np.fill_diagonal(z, np.inf)
        dist[h] = z.min(1) + 2
    v["poiHop"] = np.where(v.inside, dist[v.host.values], np.inf)
    v["office"] = a.A9.eq("업무시설")
    v["border_geom"] = np.maximum(
        0,
        250
        - np.abs(
            sh.bounds(g)
            - np.tile(scenes.loc[num, ["center_x", "center_y"]].values.astype(float), 2)
        ).max(1),
    )
    return v


if __name__ == "__main__":
    with Pool(16) as p:
        df = pd.concat(p.imap(detail, range(2421)), ignore_index=True)
    df.to_parquet(root / "detail.parquet", index=False)
