"""Compact P3 vector paths over the corresponding FM500 surface. Never change cached inputs."""

import gzip
import json
import os
from multiprocessing import get_context

import numpy as np
import shapely as sh
from model_data import ArtifactCatalog
from reduced import R, out, rt, scenes
from retrieval_originals import OriginalReader


def cat_label(row):
    if row["entity_type"] == "B":
        return row.get("A9"), row.get("A11")
    if row["entity_type"] == "R":
        return row.get("ROAD_RANK"), row.get("ROAD_TYPE")
    return "/".join(str(row.get(f"CLASS_L{j}_CODE") or "∅") for j in [1, 2]), None


def vectors(rows, c):
    out = [[], [], []]
    for r in rows:
        j = "BRP".index(r["entity_type"])
        g = sh.from_wkb(r["observed_geometry"])

        def pts(x):
            return np.round((sh.get_coordinates(x) - c) * [1, -1] + 250, 2).tolist()

        parts = sh.get_parts(g)
        lines = [pts(t) for t in (sh.get_rings(parts) if j == 0 else parts)]
        out[j].append([*cat_label(r), lines, bool(r.get("new"))])
    return out


def surface(label, dem):
    return dict(
        lc=label.ravel().tolist(),
        dem=np.where(np.isfinite(dem), np.round(dem, 2), -99999).ravel().tolist(),
    )


def write(group):
    with OriginalReader(cat) as reader:
        for sid in group:
            i = positions[sid]
            path = out / "tiles" / f"{i}.gz"
            if path.exists():
                continue
            row = reader.read(sid, vectors_only=True)
            assert np.allclose(row["center"], xy[i], rtol=0, atol=0.0001)
            assert np.allclose(
                row["bounds"], np.r_[xy[i] - 250, xy[i] + 250], rtol=0, atol=0.0001
            )
            with np.load(R / "surface" / f"{i}.npz") as z:
                assert z["label"].shape == (100, 100) and z["dem"].shape == (17, 17)
                tile = surface(z["label"], z["dem"])
            tile["vectors"] = vectors(row["entities"], xy[i])
            tile["scene_id"] = sid
            temp = path.with_suffix(".tmp")
            temp.write_bytes(
                gzip.compress(
                    json.dumps(
                        tile, ensure_ascii=False, separators=(",", ":"), allow_nan=False
                    ).encode(),
                    compresslevel=2,
                )
            )
            os.replace(temp, path)
    return len(group)


if __name__ == "__main__":
    config, roots, _ = rt.parameters("FM")
    cat = ArtifactCatalog(roots, config["training"]["parents"], False)
    (out / "tiles").mkdir(exist_ok=True)
    df = scenes("evaluation")
    xy = df[["center_x", "center_y"]].to_numpy()
    positions = dict(zip(df.scene_id, range(len(df))))
    groups = {}
    for sid in positions:
        groups.setdefault(cat.p3_by_scene[sid]["branch_id"], []).append(sid)
    total = 0
    with get_context("fork").Pool(6) as pool:
        for n in pool.imap_unordered(write, groups.values()):
            total += n
            print(total, flush=True)
    assert total == 9000
