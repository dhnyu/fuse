import multiprocessing as mp
import pickle
import sys
import tarfile
import time
from collections import defaultdict

import numpy as np
import pandas as pd
import shapely as sh
from source500 import W, catalog, cfg, table
from spectral import coeff, features, ft


def changes(path, key, allowed):
    delta = defaultdict(dict)
    absorbed = defaultdict(list)
    with tarfile.open(path) as t:
        for k, i in table(t, "removals", [key, "local_entity_id"]).itertuples(
            index=False, name=None
        ):
            if k in allowed:
                delta[k][i] = None
        for k, i, g in table(
            t, "geometry", [key, "local_entity_id", "geometry_wkb"]
        ).itertuples(index=False, name=None):
            if k in allowed:
                assert i not in delta[k]
                delta[k][i] = g
        for k, d, r, status in table(
            t, "absorption", [key, "donor", "receiver", "status"]
        ).itertuples(index=False, name=None):
            if k in allowed and status == "ABSORBED":
                absorbed[k].append((d, int(r)))
    return delta, absorbed


def shard(b):
    target = W / "parts" / f"{b}.pkl"
    if target.exists() and "smoke" not in sys.argv:
        return b
    ids = branches[b]
    data = {s: [{}, {}, {}] for s in ids}
    orig_source = defaultdict(list)
    with tarfile.open(cat.p3_tar(ids[0])[0]) as t:
        for j, k in enumerate(["building", "road", "poi"]):
            df = table(
                t,
                "vector/" + k + "_observed",
                [
                    "scene_id",
                    "local_entity_id",
                    "observed_geometry",
                    "source_entity_id",
                ],
            )
            for s, i, g, u in df.itertuples(index=False, name=None):
                data[s][j][i] = g
                if s in cat.k8:
                    orig_source[s].append((j, u))
    out = {}
    for split in ["training", "validation", "evaluation"]:
        batch = [s for s in ids if s in views[split]]
        if not batch:
            continue
        tr = split == "training"
        path = cat.p4_tar(batch[0])[0] if tr else cat.p5_tar(views[split][batch[0]][0])
        key = "candidate_id" if tr else "query_id"
        delta, absorbed = changes(
            path, key, {q[key] for s in batch for q in views[split][s]}
        )
        for s in batch:
            center = xy[s]
            groups = data[s]
            raw = [sh.from_wkb(list(g.values())) for g in groups]
            responses = [ft(raw, center)]
            audit = []
            for q in views[split][s]:
                k = q[key]
                edits = delta[k]
                assert edits.keys() <= set().union(*groups)
                v = [
                    sh.from_wkb(
                        [
                            edits.get(i, y)
                            for i, y in g.items()
                            if edits.get(i, y) is not None
                        ]
                    )
                    for g in groups
                ]
                nz = ft(v, center)
                responses.append(nz)
                pairs = absorbed[k]
                err = np.nan
                if pairs:
                    # Isolate absorption from later jitter on the same receiver.
                    merged = {i: [g] for i, g in groups[1].items()}
                    for d, r in pairs:
                        merged[r] += merged.pop(d)
                    lines = [
                        sh.multilinestrings(sh.get_parts(sh.from_wkb(gs)))
                        for gs in merged.values()
                    ]
                    err = np.max(abs(coeff(lines, 1, center) - responses[0][1]))
                audit.append([len(pairs), err, *map(len, v)])
            assert len(responses) == (9 if tr else 3)
            out[s] = (
                np.stack(responses),
                [list(g.values()) for g in groups],
                orig_source[s],
                audit,
            )
    if "smoke" not in sys.argv:
        with target.with_suffix(".tmp").open("wb") as f:
            pickle.dump(out, f, protocol=5)
        target.with_suffix(".tmp").replace(target)
    return b, len(out)


if __name__ == "__main__":
    cat = catalog()
    views = {
        "training": {
            s: sorted(v, key=lambda r: r["master_view_id"]) for s, v in cat.k8.items()
        }
    }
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
    xy = dict(zip(panel.scene_id, panel[["center_x", "center_y"]].values))
    if "smoke" in sys.argv:
        print(shard(next(iter(branches))))
        sys.exit()
    start = time.time()
    with mp.get_context("fork").Pool(28) as pool:
        for i, k in enumerate(pool.imap_unordered(shard, branches)):
            print(i, k, round(time.time() - start), flush=True)
    allrows = {}
    for b in branches:
        with open(W / "parts" / f"{b}.pkl", "rb") as f:
            allrows.update(pickle.load(f))
    for split, v in views.items():
        d = panel[panel.split == split]
        assert list(d.scene_id) == sorted(v)
        z, g, u, a = zip(*(allrows[s] for s in d.scene_id))
        z = np.stack(z)
        assert np.isfinite(z).all()
        d.to_csv(W / (split + ".csv"), index=False)
        np.save(W / (split + ".npy"), z)
        np.save(W / (split + "_features.npy"), features(z))
        np.save(W / (split + "_audit.npy"), a)
        pickle.dump(g, open(W / (split + ".wkb"), "wb"), protocol=5)
        if split == "training":
            pickle.dump(u, open(W / "source.pkl", "wb"))
            np.save(
                W / "view_ids.npy",
                [[r["master_view_id"] for r in v[s]] for s in d.scene_id],
            )
        print(split, z.shape)
