import pickle

import bank as b
import numpy as np
import pandas as pd
from bank import O, sh
from scene import U

raw = {}
for f in (U / "parts").glob("*"):
    raw.update(pickle.load(open(f, "rb")))
b.extra()
ids = [pd.Index(pd.read_pickle(U / (k + ".pkl")).id) for k in "BRP"]
rows = []
for s in b.splits:
    p = pd.read_csv(O / (s + ".csv"))
    a = pd.read_csv(U / (s + "_bank.csv"), index_col=0)
    for i in np.flatnonzero(a.values[:, 3:].sum(1)):
        r = p.iloc[i]
        c = np.array([r.center_x, r.center_y])
        q = sh.box(*(c - 250), *(c + 250))
        item = raw.get(r.scene_id, [None] * 3)
        for j in np.flatnonzero(a.values[i, 3:]):
            g = b.data[j]
            ii = b.trees[j].query(q, predicate="intersects")
            v = sh.intersection(q, g[ii])
            ii = ii[sh.get_dimensions(v) == 2 - j]
            old = set(ids[j].get_indexer(item[j][1])) if item[j] else set()
            for u in old ^ set(ii):
                geom = sh.intersection(g[u], q)
                d = (
                    geom.area
                    if j == 0
                    else geom.length
                    if j == 1
                    else q.boundary.distance(g[u])
                )
                rows.append(
                    [
                        s,
                        i,
                        "BRP"[j],
                        u in old,
                        d,
                        len(old),
                        len(ii),
                        sh.intersects(
                            sh.box(*np.round(c - 250, 1), *np.round(c + 250, 1)), g[u]
                        ),
                    ]
                )
df = pd.DataFrame(
    rows,
    columns=[
        "split",
        "row",
        "type",
        "onlyP3",
        "measure",
        "p3count",
        "giscount",
        "survivesWKT",
    ],
)
print(df.groupby("type").survivesWKT.agg(["sum", "count"]))
df.to_csv(U / "diff.csv", index=False)
print(df.groupby(["type", "onlyP3"]).measure.describe().to_string())
print(df.groupby(["type", "onlyP3"]).p3count.describe().to_string())
