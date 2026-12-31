"""Materialize observed vectors, original road nodes and the saved FM edge table."""

import io
import os
import pickle
import sys
import tarfile
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

root = Path(os.environ["REL"])
p = (
    Path(os.environ["D"])
    / "scene_data/reduced/original_scene_cache/oscache_75a543f656ab777aada74fbd"
)
f = pd.read_csv(Path(os.environ["IP"]) / "index.csv")
assert (f.epsg == 5186).all() and (f.width_m == 500).all()
sc = f[f.part == "training"].reset_index(drop=True)
assert len(sc) == 2421
sc.loc[2421] = f[f.part == "evaluation"].iloc[1127]
index = pd.read_parquet(next(p.glob("index/*/scene_to_shard.parquet")))
jobs = index[index.scene_id.isin(sc.scene_id)].drop_duplicates("branch_id")


def extract(r):
    members = set(index.scene_id[index.branch_id == r[0]])
    dest = {
        s: root / "input" / str(i)
        for i, s in enumerate(sc.scene_id)
        if s in members
    }
    if all(x.exists() for x in dest.values()):
        return
    with tarfile.open(p / "shards" / r[0] / r[1]) as t:

        def read(name, cols):
            a = pq.read_table(
                io.BytesIO(t.extractfile(name + ".parquet").read()),
                columns=["scene_id"] + cols.split(),
                use_threads=False,
            ).to_pandas()
            return a[a.scene_id.isin(dest)].copy()

        frames = []
        for k, name, attrs in [
            ("B", "building", "A9 A11 observed_area_m2"),
            ("R", "road", "ROAD_RANK ROAD_TYPE LANES observed_length_m F_NODE T_NODE"),
            (
                "P",
                "poi",
                " ".join(
                    f"CLASS_L{i}_{c}"
                    for i in range(1, 7)
                    for c in ["LABEL", "STATE", "CODE"]
                ),
            ),
        ]:
            a = read(
                f"vector/{name}_observed",
                "local_entity_id source_entity_id observed_geometry observed_center_x_5186 observed_center_y_5186 is_clipped "
                + attrs,
            )
            a["kind"] = k
            if k == "P":
                path = np.full(len(a), "", object)
                stop = np.zeros(len(a), bool)
                for i in range(1, 7):
                    label, state, code = [
                        a.pop(f"CLASS_L{i}_{c}") for c in ["LABEL", "STATE", "CODE"]
                    ]
                    valid = (state == "VALUE").values
                    assert not (stop & valid).any()
                    stop |= ~valid
                    path[valid] += (
                        "/" + code[valid].astype(str) + " " + label[valid].astype(str)
                    ).values
                a["path"] = path
            frames.append(a)
        nodes = pd.concat(frames).sort_values("local_entity_id")
        edge = read(
            "relations/relation_edges",
            "source_local_entity_id destination_local_entity_id relation_mask distance_m sn_source_rank",
        )
        roads = read(
            "relations/road_topology",
            "road_local_entity_id original_node_id original_node_x_5186 original_node_y_5186",
        )
        for s, file in dest.items():
            data = [
                d[d.scene_id == s].reset_index(drop=True) for d in (nodes, edge, roads)
            ]
            assert data[0].local_entity_id.is_unique
            tmp = file.with_suffix(".tmp")
            tmp.write_bytes(pickle.dumps(data, protocol=5))
            tmp.rename(file)
        print(r, len(dest))


if __name__ == "__main__":
    sc.to_csv(root / "scenes.csv", index=False)
    with Pool(10) as pool:
        pool.map(
            extract,
            list(zip(jobs.branch_id, jobs.payload_filename))[: int(sys.argv[1])],
            1,
        )
