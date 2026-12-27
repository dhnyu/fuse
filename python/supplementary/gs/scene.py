import fcntl
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from bank import O
from learn import cols, metrics, rank, rt, train
from scipy.spatial.distance import cdist
from torch.nn.functional import normalize as norm

U, V = [Path(os.environ[k]) for k in ["U", "V"]]
start, end, names = json.load(open(U / "keys.json"))
blocks = list(zip(start, end))
free = ["GS0", "GS1", "GS2", "Null", "Residual"]
weights = [0, 0.25, 0.5, 0.75, 1.0]


def device(gpu):
    global lock
    lock = open(Path(train["runtime"]["gpu_lock_root"]) / f"gpu{gpu}.lock", "a+")
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return rt.configure_process(train, gpu)


def mask(split, dev):
    x = pd.read_csv(O / (split + ".csv"))[["center_x", "center_y"]].values
    return torch.tensor(cdist(x, x) < 2000, device=dev)


def arrays(split, bank=False):
    prefix = split + ("_bank" if bank else "_orig")
    return [np.load(U / (prefix + k + ".npy"), mmap_mode="r") for k in ["", "grid"]]


def inputs(z):
    # category DC and complex AC divided by total type mass
    f = torch.cat([z.real, z.imag[..., 1:]], -1)
    hs = []
    gs = []
    for a, b in blocks:
        t = f[..., a:b, :]
        g = t.sum(-2)
        d = g[..., :1]
        hs.append(t / (d[..., None] + 1e-12))
        gs.append(torch.cat([d.log1p(), g[..., 1:] / (d + 1e-12)], -1))
    return torch.stack(gs, -2), torch.cat(hs, -2)


def unit(x):
    return norm(x, dim=-1)


def equal(g):
    return unit(unit(g).flatten(-2))


def mix(g, h, w=0.5):
    return unit(torch.cat([unit(g) * (1 - w) ** 0.5, unit(h) * w**0.5], -1))


def pyramid(x):
    l = x.reshape(*x.shape[:-1], 2, 2, 2, 2).sum((-1, -3)).flatten(-2)
    return x.sum(-1, keepdim=True), l, x


def semantic(h, t, kind):
    out = []
    for a, b in blocks:
        x = h[..., a:b, :]
        d = x[..., 0]
        if kind == "GS0":
            y = d
        elif kind == "GS1":
            y = torch.cat([unit(l.flatten(-2)) for l in pyramid(t[..., a:b, :])], -1)
        elif kind == "GS2":
            y = x.flatten(-2)
        else:
            null = d[..., None] * x.sum(-2, keepdim=True)
            r = x - null
            r[..., 0] = 0
            r = torch.where(((d > 0).sum(-1) > 1)[..., None, None], r, 0.0)
            y = (
                null.flatten(-2)
                if kind == "Null"
                else torch.cat([unit(d), unit(r.flatten(-2))], -1)
            )
        out.append(unit(y))
    return unit(torch.cat(out, -1))


def correspondence(t):
    # Bhattacharyya affinity; ratio to occupancy affinity isolates conditional marks
    out = {}
    for k, (a, b) in zip("BRP", blocks):
        x = t[:, a : b - 3, :].double()
        d = x.sum((1, 2))
        for level, l in zip([1, 2, 4], pyramid(x)):
            p = (l / d[:, None, None].clamp_min(1e-15)).sqrt()
            q = p.flatten(1)
            j = q @ q.T
            j[(d[:, None] == 0) | (d == 0)] = torch.nan
            out[k + str(level) + "joint"] = j.float()
            if level == 4:
                u = p.norm(dim=1)
                occ = u @ u.T
                out[k + "cond"] = (j / occ.masked_fill(occ == 0, torch.nan)).float()
                out[k + "disjoint"] = torch.where(
                    j.isnan(), torch.nan, (occ == 0).float()
                )
    return out


def semantic_score(tab, ids):
    ix = torch.arange(len(ids), device=ids.device)[:, None]
    return (
        torch.stack([tab[k + "4joint"][ix, ids].nanmean(1).nanmean() for k in "BRP"])
        .mean()
        .item()
    )


def save_rank(path, z, mask2):
    r = np.stack(
        [rank(z, torch.eye(len(z), device=z.device, dtype=torch.bool)), rank(z, mask2)]
    )
    np.save(path, r)


def challenge(z):
    # learned or training-free, N x 7 x D
    return {
        k + "_" + f: float(x)
        for k, r in zip(["S1", "S2", "S3"], metrics(z))
        for f, x in zip(cols, r)
    }
