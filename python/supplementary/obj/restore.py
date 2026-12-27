import os
from pathlib import Path

import numpy as np
from bank import O
from observations import aggregate, mapping
from orig import codes, fields

X = Path(os.environ["X"])
import multiprocessing as mp
import tarfile
from collections import defaultdict

import pandas as pd
import shapely as sh
from extract import changes
from source500 import catalog, cfg, table


def shard(b):
    ids = branches[b]
    data = {s: [{}, {}, {}] for s in ids}
    with tarfile.open(cat.p3_tar(ids[0])[0]) as t:
        for j, k in enumerate(["building", "road", "poi"]):
            df = table(
                t,
                "vector/" + k + "_observed",
                [
                    "scene_id",
                    "local_entity_id",
                    "observed_geometry",
                ]
                + fields[j],
            )
            for s, i, g, a in zip(
                df.scene_id,
                df.local_entity_id,
                df.observed_geometry,
                mapping[j][codes(df, j).values],
            ):
                data[s][j][i] = (g, a)
    out = {}
    for split in ["validation", "evaluation"]:
        batch = [s for s in ids if s in views[split]]
        if not batch:
            continue
        path = cat.p5_tar(views[split][batch[0]][0])
        key = "query_id"
        delta, absorbed = changes(
            path, key, {q[key] for s in batch for q in views[split][s]}
        )
        for s in batch:
            groups = data[s]
            responses = []
            for q in views[split][s]:
                k = q[key]
                edits = delta[k]
                assert edits.keys() <= set().union(*groups)
                v = [
                    sh.from_wkb(
                        [
                            edits.get(i, y[0])
                            for i, y in g.items()
                            if edits.get(i, y[0]) is not None
                        ]
                    )
                    for g in groups
                ]
                attrs = [
                    np.array(
                        [a for i, (y, a) in g.items() if edits.get(i, y) is not None],
                        int,
                    )
                    for g in groups
                ]
                responses.append(
                    aggregate(
                        [sh.transform(x, lambda p: p - centers[s]) for x in v],
                        attrs,
                        False,
                    )[0]
                )
            out[s] = responses
    return out


if __name__ == "__main__":
    cat = catalog()
    views = {}
    for split in cat.query_rows:
        views[split] = defaultdict(list)
        for q in cat.query_rows[split]:
            assert q["scene_id"] == q["positive_scene_id"]
            views[split][q["scene_id"]].append(q)
    branches = defaultdict(list)
    for s, row in cat.p3_by_scene.items():
        branches[row["branch_id"]].append(s)
    panel = pd.read_parquet(
        cfg["scene_index"],
        columns=[
            "scene_id",
            "split",
            "center_x",
            "center_y",
            "width_m",
            "height_m",
            "epsg",
        ],
    ).sort_values("scene_id")
    assert (
        panel.scene_id.is_unique
        and (panel.epsg == 5186).all()
        and (panel[["width_m", "height_m"]] == 500).all().all()
    )
    centers = dict(zip(panel.scene_id, panel[["center_x", "center_y"]].values))
    with mp.get_context("fork").Pool(18) as pool:
        out = {s: v for chunk in pool.imap(shard, branches) for s, v in chunk.items()}
    for split in ["validation", "evaluation"]:
        z = np.stack([out[s] for s in panel[panel.split == split].scene_id])
        np.save(X / (split + ".npy"), z.astype("complex64"))
        delta = abs(
            np.add.reduceat(z, [0, 37, 47], axis=-2)
            - np.load(O / (split + ".npy"))[:, 1:]
        )
        assert delta.max() < 1e-6
        print(split, z.shape, delta.max(), np.quantile(delta, 0.99))
