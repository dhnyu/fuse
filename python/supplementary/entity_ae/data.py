"""Unaugmented FM inputs. Each type has its own row space."""

import fcntl
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import torch

root = Path(os.environ["AE"])
ip = Path(os.environ["IP"])
w = Path(os.environ["W"])
from encoder import group as parts
from encoder import names as kinds

seed = 152973715


def device(rank):
    h = open(Path(os.environ["D"]) / f"runtime/gpu_locks/gpu{rank}.lock", "a+")  # noqa: SIM115 - returned handle holds the lock
    fcntl.flock(h, fcntl.LOCK_EX | fcntl.LOCK_NB)
    torch.cuda.set_device(rank)
    torch.manual_seed(seed)
    torch.backends.cuda.matmul.allow_tf32 = False
    return h, torch.device("cuda", rank)


def load(path):
    return torch.load(path, map_location="cpu", weights_only=False, mmap=True)


def raw(split, k):
    if split != "evaluation":
        return load(root / f"{split}_{k}.pt")

    def arr(key):
        return torch.from_numpy(np.load(w / "raw" / f"{k}_{key}.npy", mmap_mode="c"))

    meta = np.load(w / "meta" / f"{k}.npy", mmap_mode="r")
    out = {
        "xy": arr("xy"),
        "bg": arr("background"),
        "cat": arr("cat"),
        "local": arr("local"),
        "scene": torch.from_numpy(meta["scene"].copy()),
    }
    out["available"] = torch.ones((len(meta), 4), dtype=torch.bool)
    if k != "P":
        out.update(geo=arr("geometry"), num=arr("num"))
    else:
        out["available"][:, 1] = False
    return out


def take(a, idx):
    return {key: x[idx] for key, x in a.items()}


def move(a, dev):
    return {
        key: t.to(dev, dtype=torch.long if key == "cat" else t.dtype)
        for key, t in a.items()
        if key not in ("local", "scene")
    }


def frame(split):
    a = pd.read_csv(ip / "index.csv")
    assert a.scene_id.is_unique and (a.epsg == 5186).all() and (a.width_m == 500).all()
    return a[a.part == split].reset_index(drop=True)


def prepare(split):
    ids = frame(split).scene_id.tolist()
    pos = {s: i for i, s in enumerate(ids)}
    if split == "training":
        orig = {x["scene_ids"][0]: (x, g) for p in sorted(ip.glob("orig/*.pt")) for x, g in load(p)}
        items = (orig[s] for s in ids)
    else:
        items = (load(p)[0] for p in sorted(ip.glob("val/*.pt")))
    groups = {k: [] for k in kinds}
    seen = []
    for x, g in items:
        seen += x["scene_ids"]
        si = torch.tensor([pos[s] for s in x["scene_ids"]])[x["entity_scene_index"]]
        for k, name in kinds.items():
            a = parts(x, g, k)
            a["scene"] = si[x["entities"][name + "_row_index"]]
            groups[k].append(a)
    assert seen == ids
    for k, rows in groups.items():
        a = {key: torch.cat([r[key] for r in rows]) for key in rows[0]}
        assert all(v.isfinite().all() for v in a.values())
        print(split, k, len(a["xy"]), a["available"].sum(0))
        if k != "P":
            mag, c, s = a["geo"].chunk(3, 1)
            print("magnitude", mag.mean(), mag.std(), mag.max(), (c * c + s * s - 1).abs().max())
            assert (c * c + s * s - 1).abs().max() < 1e-5
        torch.save(a, root / f"{split}_{k}.pt")


if __name__ == "__main__":
    import ablation5_runtime as rt

    cfg, paths, _ = rt.parameters("FM")
    vocab = rt.build_vocabulary(paths["categories"])
    meta = {
        "model": cfg["model"]["model"],
        "vocab": vocab,
        "pre": json.loads(Path(paths["preprocessing"]).read_text()),
    }
    (root / "preprocessing.json").write_text(json.dumps(meta, ensure_ascii=False))
    prepare("training")
    prepare("validation")
    assert np.array_equal(frame("evaluation").scene_id, pd.read_csv(w / "scenes.csv").scene_id)
