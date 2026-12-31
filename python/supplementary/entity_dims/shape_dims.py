"""Additional audit-only labels, joined to the same Stage 1 observation rows."""

import io
import tarfile
from pathlib import Path

import ablation5_runtime as rt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import shapely as sh
from data import frame, kinds, raw
from dimensions import out
from panel import indices


def shape_stats(g, k):
    """B long axis of minimum oriented rectangle. R axial length resultant."""
    size = sh.area(g) if k == "B" else sh.length(g)
    out = {"size": size, "points": sh.get_num_coordinates(g), "parts": sh.get_num_geometries(g)}
    if k == "B":
        out["perimeter"] = per = sh.length(g)
        out["compact"] = 4 * np.pi * size / (per**2)
        rect = sh.oriented_envelope(g)
        rectxy = sh.get_coordinates(rect).reshape(len(g), 5, 2)
        vectors = np.diff(rectxy[:, :3], axis=1)
        lens = np.linalg.norm(vectors, axis=2)
        ratio = lens.max(1) / np.maximum(lens.min(1), 1.0e-9)
        vec = vectors[np.arange(len(g)), np.argmax(lens, axis=1)]
        angle = np.degrees(np.arctan2(vec[:, 1], vec[:, 0])) % 180
        out["aspect"] = ratio
        out["angle"] = np.where(ratio >= 1.1, angle, np.nan)
    else:
        part, ix = sh.get_parts(g, return_index=True)
        coords, p = sh.get_coordinates(part, return_index=True)
        mask = np.diff(p) == 0
        d = np.diff(coords, axis=0)[mask]
        row = ix[p[1:][mask]]
        norm = np.linalg.norm(d, axis=1)
        t = 2 * np.arctan2(d[:, 1], d[:, 0])
        w = np.bincount(row, weights=norm * np.cos(t), minlength=len(g))
        u = np.bincount(row, weights=norm * np.sin(t), minlength=len(g))
        axial = np.hypot(w, u) / size
        out["axial"] = axial
        out["angle"] = np.where(axial >= 0.3, np.degrees(np.arctan2(u, w)) * 0.5 % 180, np.nan)
        chord = sh.distance(sh.get_point(part, 0), sh.get_point(part, -1))
        out["straight"] = np.bincount(ix, weights=chord, minlength=len(g)) / size
        consecutive = (np.diff(p[1:][mask]) == 0) & (norm[1:] > 0) & (norm[:-1] > 0)
        phi = np.arctan2(d[:, 1], d[:, 0])
        turn = abs((np.diff(phi) + np.pi) % (2 * np.pi) - np.pi) * 180 / np.pi
        bend = np.zeros(len(g))
        np.maximum.at(bend, row[1:][consecutive], turn[consecutive])
        out["bend"] = bend
    return out


def prepare(split):
    p3 = Path(rt.parameters("FM")[1]["p3"])
    f = frame(split)
    ids = pd.Index(f.scene_id)
    index = pd.read_parquet(next(p3.glob("index/*/scene_to_shard.parquet")))
    shards = index[index.scene_id.isin(ids)].drop_duplicates("branch_id")
    chunks = {"B": [], "R": []}
    for row in shards.itertuples():
        file = p3 / "shards" / row.branch_id / row.payload_filename
        assert rt.sha(file) == row.payload_sha256
        with tarfile.open(file) as tar:
            for k in "BR":
                if k == "B" and split == "training":
                    continue
                b = tar.extractfile(f"vector/{kinds[k]}_observed.parquet")
                df = pq.read_table(
                    io.BytesIO(b.read()),
                    columns=["scene_id", "local_entity_id", "observed_geometry", "is_clipped"],
                ).to_pandas()
                df = df[df.scene_id.isin(ids)].copy()
                df["scene"] = ids.get_indexer(df.scene_id)
                chunks[k].append(df)
    for k, parts in chunks.items():
        if not parts:
            continue
        a = raw(split, k)
        order = pd.MultiIndex.from_arrays([a["scene"].numpy(), a["local"].numpy()])
        tab = pd.concat(parts).set_index(["scene", "local_entity_id"]).loc[order]
        assert len(tab) == len(order)
        g = sh.from_wkb(tab.observed_geometry.values)
        z = shape_stats(g, k)
        z["clipped"] = tab.is_clipped.values
        pd.DataFrame(z).to_parquet(out / f"{split}_{k}.parquet", index=False)
        if split == "validation":
            ix = indices(split, k)["ix"]
            pd.DataFrame({"wkb": tab.observed_geometry.values[ix]}).to_parquet(
                out / f"gis_{k}.parquet", index=False
            )
        print(split, k, len(tab))


if __name__ == "__main__":
    for s in ("validation", "training"):
        prepare(s)
