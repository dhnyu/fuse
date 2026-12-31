"""Independent checks against Stage 1.1-A and post-processing support counts."""

import os
import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from fixed import POIInputs
from graph import root, settings
from taxonomy import paths


def read(name):
    return pd.read_csv(root / (name + ".csv"))


def save(df, name):
    df.to_csv(root / (name + ".csv"), index=False)


lookup = pd.read_parquet(root / "lookup.parquet")
a = lookup[lookup.kind == "P"]
expected = pd.read_parquet(Path(os.environ["AE"]) / "training_P.parquet")
ix = pd.Index(expected.source_entity_id).get_indexer(a.source)
assert min(ix) >= 0 and len(np.unique(ix)) == 1573538
rows = POIInputs(cap=5).batch("training", ix)
dictionary = np.array(
    ["".join("/" + c + " " + label for c, label in p) for p in paths], object
)
path = np.concatenate(
    [
        df.loc[df.kind == "P", "path"].values
        for df, _, _ in (
            pickle.loads((root / "input" / str(i)).read_bytes()) for i in range(2421)
        )
    ]
)
assert np.array_equal(dictionary[rows["row"]], path)
print("POI OK", len(path), rows["valid"].sum(axis=0))
graph = read("graphs")
cost = read("cost")
grid = read("sensitivity")
for j in range(2, 7):
    r, k, _ = settings[j]
    assert cost.edges[j] == grid.query("r==@r and k==@k").edges.item()
assert cost.edges[0] == 27313714 and cost.edges[1] == 2 * cost.pairs[2]
assert graph.query("graph==0").CNT.sum() == a.inside.sum()
summary = []
for j in range(9):
    d = read("node_scene" + str(j))
    u = graph[graph.graph == j]
    assert np.allclose(
        d.degree * u.n.values[u.n > 0], u.edges.values[u.n > 0], atol=0.0002
    )
    summary.append(
        {
            "graph": j,
            "component_nonempty": u.loc[u.n > 0, "components"].mean(),
            "largest_nonempty": u.loc[u.n > 0, "largest"].mean(),
            "empty": (u.n == 0).sum(),
            "maxN": u.n.max(),
            "index_s": u.index_s.sum(),
            "distance_s": u.distance_s.sum(),
            "sort_s": u.sort_s.sum(),
            "top_s": u.top_s.sum(),
            "select_s": u.select_s.sum(),
        }
    )
save(pd.DataFrame(summary), "timing")
a = read("attention")
save(a.groupby(["model", "layer"]).mean().reset_index(), "layers")
d = pd.read_parquet(root / "buffer.parquet")
print("buffer", d[["replace25", "replace50"]].mean())
cols = [
    "scene",
    "kind",
    "host",
    "hosted",
    "inside",
    "dup0",
    "dup1",
    "0_sn",
    "0_h3share",
    "0_degree",
] + [
    str(j) + "_" + k
    for j in range(9)
    for k in ["h1R", "h2R", "h3R", "h1other", "h2other", "h3other", "h1P", "h1B"]
]
v = pd.concat(
    [pd.read_parquet(p, columns=cols) for p in sorted(root.glob("block*.parquet"))]
)
w = v[v.kind == "P"]
print(
    "duplicates",
    sum(w.dup0 > 0),
    sum(w.dup1 > 0),
    "same building pairs",
    sum(v.hosted * (v.hosted - 1)) // 2,
)
out = []
for name, b in [("all", v), ("in", w[w.inside]), ("out", w[~w.inside])]:
    for j in range(9):
        z = {
            k: (b[str(j) + "_" + k] > 0).mean()
            for k in [c[2:] for c in cols if c.startswith("0_h") and c != "0_h3share"]
        }
        out.append(dict(group=name, graph=j, **z))
save(pd.DataFrame(out), "access")
print("G0", sum(v["0_degree"] == 0), sum(v["0_h3share"] >= 0.9), sum(v["0_sn"] > 16))
print("verified")
