import multiprocessing as mp
import os
import pickle
import tarfile
from pathlib import Path

import pandas as pd
from sec_3_5_contrastive_learning_of_the_scene_encoder.data import build_vocabulary
from source500 import catalog, cfg, table

U = Path(os.environ["U"])
v = build_vocabulary(cfg["categories"])
fields = [
    ["A9", "A11", "observed_area_m2", "observed_gross_floor_area_m2"],
    ["ROAD_RANK", "ROAD_TYPE", "LANES"],
    [f"CLASS_L{i}_CODE" for i in range(1, 7)],
]


def codes(df, j):
    if j != 2:
        return (
            df[fields[j][0]]
            .fillna("")
            .replace("", None)
            .map(v[fields[j][0]]["mapping"])
            .fillna(-1)
            .astype(int)
        )
    path = None
    for i in range(1, 7):
        k = f"CLASS_L{i}"
        x = df[k + "_CODE"]
        x = x.mask(x.isin([""] + v[k]["missing_codes"]))
        path = x if path is None else path + "/" + x
        df[k] = path.map(v[k]["mapping"])
        if i == 2:
            out = df[k].fillna(-1).astype(int)
    return out


def read(path):
    d = {}
    stats = []
    with tarfile.open(path) as t:
        for j, k in enumerate(["building", "road", "poi"]):
            x = table(
                t,
                "vector/" + k + "_observed",
                ["scene_id", "split", "source_entity_id", "observed_geometry"]
                + fields[j],
            )
            x["code"] = codes(x, j)
            for s, y in x.groupby("split"):
                for a in (
                    fields[j] if j < 2 else [f"CLASS_L{i}" for i in range(1, 7)]
                ) + ["code"]:
                    col = y[a]
                    col = col[col >= 0] if a == "code" else col.dropna()
                    stats.append(
                        (
                            s,
                            k,
                            a,
                            len(y),
                            len(col),
                            set(col) if col.nunique() < 1000 else set(),
                        )
                    )
            for sid, y in x.groupby("scene_id", sort=False):
                d.setdefault(sid, [None] * 3)[j] = (
                    y.observed_geometry.values,
                    y.source_entity_id.values,
                    y.code.values.astype("i"),
                )
    with open(U / "parts" / path.name, "wb") as f:
        pickle.dump(d, f, 5)
    return stats


if __name__ == "__main__":
    c = catalog()
    paths = sorted(set(Path(c.p3_tar(i)[0]) for i in c.p3_by_scene))
    print(len(paths), read(paths[0])[:2])
    with mp.get_context("fork").Pool(12) as p:
        r = p.map(read, paths[1:]) + [read(paths[0])]
    z = pd.DataFrame(
        sum(r, []), columns=["split", "type", "attr", "n", "valid", "values"]
    )
    print(
        z.groupby(["split", "type", "attr"])
        .agg({"n": "sum", "valid": "sum", "values": lambda x: len(set.union(*x))})
        .to_string()
    )
    print(v["CLASS_L2"]["keys"])
