"""Frozen E8 rows in the original scene-local order. Targets and metadata are separate."""

import itertools
import json
import os
import pickle
import sys
import time

import numpy as np
import torch
from data import raw
from data import root as ae
from dimensions import fixed_data
from independent import Heads, load_entity_encoder
from independent import root as cf
from links import base, frame, offset

seed = 152973715
fields = [
    ["use", "structure"],
    ["rank", "roadtype", "lanes"],
    ["L1", "L2", "L3", "L4", "L5"],
]


def bank(split):
    return base / "bank" / split


def array(split, key):
    return np.load(bank(split) / (key + ".npy"), mmap_mode="c")


def edge(num):
    return pickle.loads((base / "edges" / str(num)).read_bytes())


def inputs(split):
    dest = bank(split)
    dest.mkdir(exist_ok=True)
    enc, init, check = [
        load_entity_encoder(cf / "E8-96" / p) for p in ["encoder.pt", "e0.pt", "e60.pt"]
    ]
    assert all(
        torch.equal(t, check.state_dict()[k]) for k, t in enc.state_dict().items()
    )
    m = enc.meta
    width = Heads(enc.cfg, m).width
    cfg = {
        "width": [width["B"], width["R"] + [1], width["P"]],
        "lanes": m["pre"]["fields"]["road_lanes"],
        "vocab": m["vocab"],
        "poi": m["poi"],
    }
    (dest / "config.json").write_text(json.dumps(cfg, ensure_ascii=False))
    samples = [raw(split, k) for k in "BRP"]
    count = np.bincount(
        np.concatenate([a["scene"].numpy() for a in samples]),
        minlength=sum(frame.part == split),
    )
    ptr = np.r_[0, count.cumsum()]
    n = int(ptr[-1])
    np.save(dest / "ptr", ptr)
    h, h0 = [
        np.lib.format.open_memmap(
            dest / (key + ".npy"), mode="w+", shape=(n, 96), dtype="f4"
        )
        for key in ["h", "h0"]
    ]
    t = np.full(n, -1, "i1")
    y = np.full((n, 5), -1, "i4")
    lane = np.full(n, np.nan, "f4")
    new = np.zeros(n, bool)
    for j, (k, a) in enumerate(zip("BRP", samples)):
        loc = ptr[a["scene"].numpy()] + a["local"].numpy()
        assert (t[loc] == -1).all() and len(np.unique(loc)) == len(loc)
        t[loc] = j
        np.save(dest / k, loc)
        new[loc] = np.load(ae / f"{split}_{k}_new.npy")
        for start in range(0, len(loc), 131072):
            ix = slice(start, start + 131072)
            batch = fixed_data(k, split, ix, enc.cfg, a)
            for model, z in [(enc, h), (init, h0)]:
                z[loc[ix]] = model(k, batch).numpy()
            cat = batch["cat"].numpy()
            if k == "P":
                cat[~batch["supervise"].numpy()] = -1
                assert not h[loc[ix], :64].any()
            else:
                cat[cat >= np.array(width[k])] = -1
            y[loc[ix], : cat.shape[1]] = cat
            if k == "R":
                num = batch["num"].numpy()
                lane[loc[ix]] = np.where(num[:, 1] == 0, num[:, 0], np.nan)
        print(split, k, len(loc))
    assert min(t) >= 0
    for name, z in {"t": t, "y": y, "lane": lane, "new": new}.items():
        np.save(dest / name, z)
    for ep in range(61 if split == "training" else 1):
        rng = np.random.default_rng(seed + ep + offset[split] * 100)
        mask = np.zeros(n, bool)
        for j in range(3):
            idx = np.where(t == j)[0]
            mask[rng.choice(idx, round(0.2 * len(idx)), replace=False)] = True
        np.save(dest / f"mask{ep}", np.packbits(mask))
    (dest / "ready").touch()


def pack(split):
    dest = bank(split)
    ptr = array(split, "ptr")
    n = int(ptr[-1])
    xy = np.empty((n, 2))
    host = np.full(n, -1, np.int64)
    size = np.empty(n, np.float32)
    shape = np.empty(n, np.float32)
    t = array(split, "t")
    graphs = [0, 4, 7, 8] + ([101, 202] if split == "evaluation" else [])
    parts = {j: [] for j in graphs}
    for i, (a, b) in enumerate(itertools.pairwise(ptr)):
        num = offset[split] + i
        while not (base / "edges" / str(num)).exists():
            time.sleep(1)
        e = edge(num)
        assert np.array_equal(e["type"], t[a:b])
        xy[a:b] = e["xy"]
        size[a:b] = e["size"]
        shape[a:b] = e["shape"]
        host[a:b] = np.where(e["host"] >= 0, e["host"].astype("i8") + a, -1)
        for j in graphs:
            parts[j].append(e[j])
    xykeys = np.rec.fromarrays(
        [np.repeat(np.arange(len(ptr) - 1), np.diff(ptr)), *xy.T]
    )
    _, groups = np.unique(xykeys, return_inverse=True)
    for name, z in {
        "xy": xy,
        "host": host,
        "groups": groups,
        "size": size,
        "shape": shape,
    }.items():
        np.save(dest / name, z)
    for j in [7] + [v for v in graphs if v != 7]:
        rows = parts.pop(j)
        x, y = [
            np.concatenate(
                [r[k].astype(np.int32) + np.int32(a) for r, a in zip(rows, ptr)]
            )
            for k in range(2)
        ]
        bit, dist = [np.concatenate([r[k] for r in rows]) for k in [2, 3]]
        eptr = np.searchsorted(x, ptr)
        if split == "training":
            import pandas as pd

            g = pd.read_csv(os.environ["REL"] + "/graphs.csv")
            assert np.array_equal(np.diff(eptr), g[g.graph == j].edges)
        print(split, j, len(x))
        for name, z in {"x": x, "y": y, "bit": bit, "d": dist, "ptr": eptr}.items():
            np.save(dest / f"{j}{name}", z)
        (dest / f"done{j}").touch()


def mask(split, ep=0):
    return np.unpackbits(
        array(split, f"mask{ep}"), count=len(array(split, "t"))
    ).astype(bool)


if __name__ == "__main__":
    torch.set_num_threads(3)
    for split in sys.argv[1:]:
        inputs(split)
        pack(split)
