import os
from functools import lru_cache
from pathlib import Path

import torch
import torch.nn.functional as F
from common_dims import states as old_states
from data import raw
from dimensions import fixed_data, load_encoder, out, runs, seeds

root = Path(os.environ["CF"])
prior = runs[2:]


def run_name(name, seed):
    return name if seed == seeds[0] else name + "_" + str(seed)


fresh = [run_name("E8-" + str(d), seed) for seed in seeds for d in (96, 64, 48)]


def seed_of(v):
    return int(v.partition("_")[2] or seeds[0])


@lru_cache
def states(v):
    if v in prior:
        return old_states(v)
    from independent import epochs

    return epochs(v)


@lru_cache(maxsize=4)
def encoder(v, ep):
    if v in prior:
        return load_encoder(out / v / f"e{ep}.pt")
    from independent import restore

    return restore(v, ep)[0]


@lru_cache(maxsize=9)
def data(split, k):
    return raw(split, k)


def extract(e, k, b):
    z = e.encode_type(k, b)
    g, s = z["geometry"], z["semantic"]
    gs = torch.cat([g, s], 1)
    norm = torch.cat([F.normalize(g), F.normalize(s)], 1)
    t = e.type_code.weight["BRP".index(k)].expand(len(g), -1)
    values = {"geometry": g, "semantic": s, "GS": gs, "normalized": norm}
    if hasattr(e, "fuse") or e.cfg["entity"] == 96:
        values["GST"] = torch.cat([gs, t], 1)
    if hasattr(e, "fuse"):
        v = e.fuse[0](values["GST"])
        h = e.fuse[1](v)
        assert torch.equal(h, z["fused"])
        values.update(pre=v, fused=h)
    elif e.cfg["entity"] == 96:
        values["normalizedT"] = torch.cat([norm, t], 1)
    if k == "P":
        assert not torch.count_nonzero(g)
        del values["geometry"]
    return values


@torch.inference_mode()
def features(v, ep, k, split, ix):
    e = encoder(v, ep)
    b = fixed_data(k, split, ix, e.cfg, data(split, k))
    return extract(e, k, b)
