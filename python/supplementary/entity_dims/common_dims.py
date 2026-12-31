"""Frozen representations and targets shared by probes, retrieval and the existing inspector."""

from functools import lru_cache

import numpy as np
import pandas as pd
import torch
from data import load, move, raw, root, take
from dimensions import fixed_data, out, restore, runs
from encoder import fields
from evaluate import restore as original
from fixed import POIInputs
from panel import legacy, metadata, path
from taxonomy import base, paths
from torch.nn import functional as F

old = ["E3", "E4", "E5"]
baselines = ["Raw"] + legacy + old
trials = baselines + runs
m = load(root / "E3/e0.pt")["meta"]


def folder(v):
    return (root if v in old else out) / v


def best(v):
    return int(load(folder(v) / "encoder.pt")["epoch"])


def states(v):
    if v in ["Raw"] + legacy:
        return {"reference": 0 if v in ["Raw", "E0"] else 15 if v == "E2-15" else 60}
    return {"init": 0, "best": best(v), "final": 60}


def read_net(v, ep, device="cpu"):
    return (original if v in old else restore)(v, ep, device)


@lru_cache
def poi(cap=6):
    return POIInputs(cap)


@lru_cache
def source_rows(split):
    return np.load(base / f"{split}_rows.npy", mmap_mode="r")


@lru_cache
def classes(cap):
    unique = sorted({p[:cap] for p in paths})
    lookup = {p: j for j, p in enumerate(unique)}
    return np.array([lookup[p[:cap]] for p in paths])


@lru_cache
def official():
    p = poi().encode(np.arange(len(paths)))
    return {f"L{j + 1}": p["official"][:, j] for j in range(6)} | {
        "path5": classes(5),
        "path6": classes(6),
    }


def targets_p(split, ix):
    rows = source_rows(split)[ix]
    return {key: y[rows] for key, y in official().items()}


@lru_cache
def freq(k):
    if k == "P":
        hist = np.bincount(source_rows("training"), minlength=len(paths))
        return {
            key: np.bincount(y[y >= 0], weights=hist[y >= 0], minlength=1 + y.max())
            for key, y in official().items()
        }
    a = raw("training", k)
    return {
        key: np.bincount(a["cat"][:, j].numpy(), minlength=m["vocab"][key]["size"])
        for j, key in enumerate(fields[k])
    }


def categorical(k, split, ix, a):
    if k == "P":
        return targets_p(split, ix)
    return {
        key: np.where(x < m["vocab"][key]["missing"], x, -1)
        for key, x in zip(fields[k], a["cat"].numpy().T)
    }


def shape(k, split, ix):
    if split == "evaluation":
        return metadata(split, k)[ix]
    if k == "B" and split == "training":
        return metadata(split, k)[ix]
    return pd.read_parquet(out / f"{split}_{k}.parquet").iloc[ix].to_records(index=False)


def raw_repr(k, a, rows=None):
    if k == "P":
        # Full corrected dictionary one-hot, zero for absent levels.
        x = poi().official[rows]
        D = [int(c.max()) + 1 for c in poi().official.T]
        s = torch.zeros((len(x), sum(D)))
        for y, d, offset in zip(x.T, D, np.cumsum([0] + D)):
            ok = y >= 0
            s[ok, y[ok].astype(int) + offset] = 1
        return {"semantic": s, "fused": s}
    blocks = [
        F.one_hot(a["cat"][:, j].long(), m["vocab"][key]["size"]).float()
        for j, key in enumerate(fields[k])
    ]
    s = torch.cat([*blocks, a["num"]], 1)
    return {"geometry": a["geo"], "semantic": s, "fused": torch.cat([a["geo"], s], 1)}


def inputs(v, e, k, split, ix, a):
    if v in old:
        return move(take(a, ix), "cpu")
    return fixed_data(k, split, ix, e.cfg, a)


@torch.inference_mode()
def features(v, ep, k, split, ix):
    if v in legacy:
        saved = load(path(v, split, k))
        return {s: x[: len(ix)] for s, x in saved.items() if s in ("semantic", "geometry", "fused")}
    a = raw(split, k)
    if v == "Raw":
        return raw_repr(k, take(a, ix), source_rows(split)[ix] if k == "P" else None)
    e, _ = read_net(v, ep)
    x = e.encode_type(k, inputs(v, e, k, split, ix, a))
    return {s: z for s, z in x.items() if s in ("semantic", "fused") or (s == "geometry" and k != "P")}


def deltas(frame, keys):
    if "init" not in frame.state.values:
        return frame
    ref = frame[frame.state == "init"].set_index(keys)
    for key in frame.select_dtypes("number"):
        if key in [*keys, "epoch", "n"] or key.endswith("_n"):
            continue
        frame["delta_" + key] = (
            frame[key].values - ref[key].reindex(pd.MultiIndex.from_frame(frame[keys])).values
        )
    return frame
