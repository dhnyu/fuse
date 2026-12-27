"""Single-scene CPU inference from independent S10 originals and the original geometry cache."""

import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import shapely as sh
import torch
from ablation5_models import encoder_input, original_batch
from model_data import ArtifactCatalog
from reduced import R, load, out, report, rt, scenes
from retrieval_geometry import GeometryReader
from retrieval_originals import OriginalReader


@torch.inference_mode()
def check():
    v = rt.load_values("FM")
    net = rt.MomentumModel(v["model_config"], v["vocabulary_sizes"], "FM").online.eval()
    config, roots, _ = rt.parameters("FM")
    reader = OriginalReader(
        ArtifactCatalog(roots, config["training"]["parents"], False)
    )
    pre = json.load(open(roots["preprocessing"]))["fields"]["scene_dem_mean_m"]
    s10 = Path(rt.config()["s10_root"])
    orig = json.load(open(s10 / "original_inputs/manifest.json"))
    hashes = {x["path"]: x["sha256"] for x in orig["files"]}
    gm = GeometryReader(
        s10 / "geometry_features/manifest.json",
        orig,
        v["model_config"]["model"]["geometry"],
        dict(device="cuda:0", inference_seed=20260916, batch_size=1),
    )
    df = scenes("evaluation")
    queries = np.r_[
        20, 200, 8999, np.random.default_rng(101).choice(9000, 9, replace=False)
    ]
    samples = {}
    for i in queries:
        row = df.iloc[i]
        sid = row.scene_id
        p = s10 / "original_inputs" / f"{sid}.pt"
        assert rt.sha(p) == hashes[p.name]
        a = torch.load(p, map_location="cpu", weights_only=False)
        assert a["scene_id"] == sid
        b, _ = original_batch(a, "FM", v["vocabulary"])
        samples[i] = encoder_input(b, "FM"), gm.get(a)
        # Map frame and all displayed pixel values against the actual unaugmented input.
        r = b["rasters"]
        t = json.load(gzip.open(out / "tiles" / f"{i}.gz"))
        assert t["scene_id"] == sid
        lc = np.where(
            r["landcover_valid_mask"][0],
            r["landcover_class_fraction"][0].numpy().argmax(0) + 1,
            0,
        )
        dem = r["dem_standardized_mean"][0].numpy() * pre["scale"] + pre["mean"]
        dem[~r["dem_valid_mask"][0].bool().numpy()] = -99999
        assert np.array_equal(lc.ravel(), t["lc"]) and np.allclose(
            dem.ravel(), t["dem"], atol=0.0051, rtol=0
        )
        a = reader.read(sid, vectors_only=True)
        x, y = a["center"]
        assert abs(row.center_x - x) < 1e-6 and abs(row.center_y - y) < 1e-6
        for j, typ in enumerate("BRP"):
            ent = [r for r in a["entities"] if r["entity_type"] == typ]
            assert len(ent) == len(t["vectors"][j])
            for rec, (cat, extra, paths, _) in zip(ent, t["vectors"][j]):
                coords = sh.get_coordinates(sh.from_wkb(rec["observed_geometry"]))
                assert np.allclose(
                    np.concatenate(paths),
                    np.c_[coords[:, 0] - x + 250, y - coords[:, 1] + 250],
                    atol=0.0051,
                    rtol=0,
                )
                if typ == "B":
                    assert (cat, extra) == (rec["A9"], rec["A11"])
                if typ == "R":
                    assert (cat, extra) == (rec["ROAD_RANK"], rec["ROAD_TYPE"])
                if typ == "P":
                    assert cat == "/".join(
                        str(rec.get("CLASS_L%d_CODE" % j) or "∅") for j in (1, 2)
                    )
    reader.close()
    rows = []
    for m, e in [
        ("FM0", 0),
        ("FM1", 0),
        ("FM0", 17),
        ("FM1", 23),
        ("FM0", 60),
        ("FM1", 80),
        ("FM0", 142),
        ("FM1", 119),
        ("FM0", 200),
    ]:
        path = out / "main" / m / f"z{e}.npy"
        if not path.exists() and "partial" in sys.argv:
            continue
        net.load_state_dict(load(R / f"{m}-152973715" / f"e{e}.pt"))
        z = np.load(path)
        for i, (batch, g) in samples.items():
            u = net(batch, g)["scene_embedding"][0].numpy()
            a = float(np.max(abs(u - z[i])))
            b = float(np.max(abs(u / np.linalg.norm(u) - z[i] / np.linalg.norm(z[i]))))
            rows.append([m, e, i, a, b])
    results = pd.DataFrame(
        rows, columns=["model", "epoch", "query", "raw_max_abs", "unit_max_abs"]
    )
    print(results.groupby(["model", "epoch"]).max(), flush=True)
    assert results.unit_max_abs.max() < 1e-4
    results.to_csv(
        (out if "partial" in sys.argv else report) / "recheck.csv", index=False
    )


if __name__ == "__main__":
    check()
