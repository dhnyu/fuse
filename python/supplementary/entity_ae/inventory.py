"""Link raw FM rows to source IDs and derive audit-only shape labels."""

import io
import json
import tarfile
from pathlib import Path

import ablation5_runtime as rt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import shapely as sh
from data import frame, kinds, raw, root, w
from encoder import fields
from scipy.spatial import cKDTree


def shape(g, k):
    size = sh.area(g) if k == "B" else sh.length(g)
    stats = {"size": size}
    if k == "B":
        per = sh.length(g)
        d = np.diff(sh.get_coordinates(sh.oriented_envelope(g)).reshape(-1, 5, 2)[:, :3], axis=1)
        l = np.linalg.norm(d, axis=2)
        ratio = l.max(1) / l.min(1)
        x, y = d[np.arange(len(g)), l.argmax(1)].T
        angle = np.where(ratio >= 1.1, np.degrees(np.arctan2(y, x)) % 180, np.nan)
        stats.update(perimeter=per, compact=4 * np.pi * size / per**2, aspect=ratio)
    else:
        part, idx = sh.get_parts(g, return_index=True)
        pts, j = sh.get_coordinates(part, return_index=True)
        ok = np.diff(j) == 0
        x, y = np.diff(pts, axis=0)[ok].T
        a = 2 * np.arctan2(y, x)
        length = np.hypot(x, y)
        u, v = [np.bincount(idx[j[:-1][ok]], length * f(a), minlength=len(g)) for f in (np.cos, np.sin)]
        angle = np.where(np.hypot(u, v) / size >= 0.3, np.degrees(np.arctan2(v, u)) / 2 % 180, np.nan)
    stats["angle"] = angle
    return stats


def read(split):
    f = frame(split)
    ids = pd.Index(f.scene_id)
    p3 = Path(rt.parameters("FM")[1]["p3"])
    index = pd.read_parquet(next(p3.glob("index/*/scene_to_shard.parquet")))
    shards = index[index.scene_id.isin(ids)].drop_duplicates("branch_id")
    chunks = {k: [] for k in kinds}
    for row in shards.itertuples():
        path = p3 / "shards" / row.branch_id / row.payload_filename
        assert rt.sha(path) == row.payload_sha256
        with tarfile.open(path) as tar:
            for k, name in kinds.items():
                cols = ["scene_id", "local_entity_id", "source_entity_id"] + (
                    ["observed_geometry"] if k != "P" else [f"CLASS_L{i}_STATE" for i in range(1, 7)]
                )
                b = tar.extractfile(f"vector/{name}_observed.parquet")
                df = pq.read_table(io.BytesIO(b.read()), columns=cols).to_pandas()
                df = df[df.scene_id.isin(ids)].copy()
                if not len(df):
                    continue
                df["scene"] = ids.get_indexer(df.pop("scene_id"))
                if k != "P":
                    for key, value in shape(sh.from_wkb(df.pop("observed_geometry").values), k).items():
                        df[key] = value
                else:
                    df["depth"] = (
                        np.column_stack([df.pop(c) == "VALUE" for c in cols[3:]]).cumprod(1).sum(1)
                    )
                chunks[k].append(df)
    for k, parts in chunks.items():
        a = raw(split, k)
        order = pd.MultiIndex.from_arrays([a["scene"].numpy(), a["local"].numpy()])
        tab = pd.concat(parts).set_index(["scene", "local_entity_id"])
        assert tab.index.is_unique and order.is_unique and len(tab) == len(order)
        tab = tab.loc[order].reset_index(drop=True)
        assert tab.source_entity_id.notna().all()
        tab.to_parquet(root / f"{split}_{k}.parquet", index=False)
        print(split, k, len(tab))


def audit():
    meta = json.loads((root / "preprocessing.json").read_text())
    records = []
    for k in kinds:
        known = set()
        for split in ["training", "validation", "evaluation"]:
            a = raw(split, k)
            if split != "evaluation":
                df = pd.read_parquet(root / f"{split}_{k}.parquet")
                values = df.source_entity_id
                ids, unique = pd.factorize(values)
                unique = np.array(unique, dtype="S")
            else:
                ids = np.load(w / f"meta/{k}.npy", mmap_mode="r")["source"]
                unique = np.load(w / f"meta/{k}_source.npy")
            assert len(ids) == len(a["xy"])
            novel = np.array([s not in known for s in unique])
            if split == "training":
                known = set(unique)
            np.save(root / f"{split}_{k}_new.npy", novel[ids])
            n = len(ids)
            rec = {
                "split": split,
                "kind": k,
                "n": n,
                "unique": len(unique),
                "duplicate": 1 - len(unique) / n,
                "unseen": int(novel[ids].sum()) if split != "training" else 0,
                "unseen_sources": int(novel.sum()) if split != "training" else 0,
            }
            valid = []
            for j, key in enumerate(fields[k]):
                good = a["cat"][:, j].numpy() < meta["vocab"][key]["missing"]
                valid.append(good)
                rec[key] = 1 - good.mean()
            if k == "P" and split != "evaluation":
                lost = df.depth.values > np.stack(valid, 1).sum(1)
                rec.update(lost=lost.sum(), lost_unique=len(np.unique(ids[lost])))
            if k != "P":
                for j, x in enumerate(a["num"].chunk(2, 1)[1].T):
                    rec[f"missing{j}"] = float(x.mean())
            rec.update(
                lc=float((a["bg"][:, 22] <= 0).float().mean()),
                dem=float((a["bg"][:, 25] <= 0).float().mean()),
            )
            print(rec)
            records.append(rec)
    pd.DataFrame(records).to_csv(root / "inventory.csv", index=False)
    tr = cKDTree(frame("training")[["center_x", "center_y"]])
    for split in ["validation", "evaluation"]:
        d = tr.query(frame(split)[["center_x", "center_y"]], p=np.inf)[0]
        np.save(root / f"{split}_independent.npy", d >= 500)
        print(split, "separate", sum(d >= 500))


if __name__ == "__main__":
    for split in ["training", "validation"]:
        read(split)
    audit()
