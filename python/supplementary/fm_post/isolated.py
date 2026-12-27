"""Reproduce historical singleton semantics by separating scenes without relation edges."""

import os
import time
from pathlib import Path

import numpy as np
import torch
from reduced import R, cdist, load, out, ranks, rt, scenes
from threadpoolctl import threadpool_limits


def isolated():
    batches = []
    q = []
    ids = scenes("evaluation").scene_id.tolist()
    root = Path(os.environ["FAST"]) / "eval"
    if not (root / "08992.pt").exists():
        root = R / "eval"
    for p in sorted(root.glob("*.pt")):
        x, g = load(p)
        n = len(x["scene_ids"])
        i = int(p.stem)
        assert x["scene_ids"] == ids[i : i + n]
        ix = x["entity_scene_index"]
        edges = x["edges"]["edge_index"]
        keep = (torch.bincount(ix, minlength=n) > 0) & (
            torch.bincount(ix[edges[0]], minlength=n) == 0
        )
        if not keep.any():
            continue
        q.extend((i + keep.nonzero().flatten()).tolist())
        m = keep[ix]
        reorder = m.long().cumsum(0) - 1
        y = x.copy()
        y["scene_ids"] = [s for s, b in zip(x["scene_ids"], keep) if b]
        y["entity_scene_index"] = (keep.long().cumsum(0) - 1)[ix[m]]
        y["rasters"] = {k: a[keep] for k, a in x["rasters"].items()}
        y["edges"] = {
            "edge_index": edges[:, :0],
            "relation_mask": x["edges"]["relation_mask"][:0],
        }
        y["environment"] = {k: a[m] for k, a in x["environment"].items()}
        t = x["entities"]
        b = {}
        for k, a in t.items():
            prefix = k.split("_")[0] + "_row_index"
            if prefix in t:
                v = a[m[t[prefix]]]
                b[k] = reorder[v] if k == prefix else v
            else:
                b[k] = a[m]
        y["entities"] = b
        batches.append((y, tuple(a[m] for a in g)))
    return np.array(q), batches


@torch.inference_mode()
def run():
    v = rt.load_values("FM")
    net = rt.MomentumModel(v["model_config"], v["vocabulary_sizes"], "FM").online.eval()
    q, inputs = isolated()
    print(len(q), len(inputs), flush=True)
    assert len(q) == 184
    np.save(out / "isolated.npy", q)
    xy = scenes("evaluation")[["center_x", "center_y"]].values
    distances = cdist(xy, xy)
    for e in range(201):
        for m in ["FM0", "FM1"] if e <= 119 else ["FM0"]:
            d = out / "main" / m
            if (d / f"r{e}.npz").exists():
                continue
            while not (out / m / f"r{e}.npz").exists():
                time.sleep(2)
            z = np.load(out / m / f"z{e}.npy")
            with np.load(out / m / f"r{e}.npz") as a:
                sec, sha, peak, bulk = a["seconds"], a["sha256"], a["peak"], a["id"]
            start = time.perf_counter()
            net.load_state_dict(load(R / f"{m}-152973715" / f"e{e}.pt"))
            y = torch.cat([net(x, g)["scene_embedding"] for x, g in inputs]).numpy()
            z[q] = y
            assert np.isfinite(z).all()
            delta = time.perf_counter() - start
            if e == 0 or (e == 60 and m == "FM0"):
                key = "FM-Init" if e == 0 else "FM"
                a = np.load(Path(os.environ["U"]) / f"base/{key}.npy")
                diff = abs(a - z / np.linalg.norm(z, axis=1, keepdims=True)).max(1)
                print(key, "max", diff.max(), "over 1e-4", sum(diff > 1e-4), flush=True)
                np.save(d / f"difference{e}.npy", diff)
            np.save(d / f"z{e}.npy", z)
            with threadpool_limits(limits=5):
                r = ranks(torch.from_numpy(z), distances, "cpu")
            altered = (bulk[1, :, :5] != r["id"][1, :, :5]).any(1).sum()
            np.savez(
                d / "tmp.npz",
                **r,
                norm=np.linalg.norm(z, axis=1),
                seconds=sec + delta,
                gpu_seconds=sec,
                cpu_seconds=delta,
                sha256=sha,
                peak=peak,
                altered=altered,
            )
            os.replace(d / "tmp.npz", d / f"r{e}.npz")
            print(
                time.strftime("%T"),
                m,
                e,
                altered,
                round(time.perf_counter() - start, 2),
                flush=True,
            )


if __name__ == "__main__":
    run()
