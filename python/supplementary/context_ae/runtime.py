"""Read-only classifiers, panel indices, intervention support."""

from functools import lru_cache

import numpy as np
import torch
from batches import config, widths
from inputs import array
from links import base
from network import Model
from panel import indices


def load_model(name, state="best", dev="cpu"):
    file = base / name / (str(state) + ".pt")
    ck = torch.load(file, weights_only=True, map_location="cpu")
    model = Model(ck["config"], widths)
    model.load_state_dict(ck["model"])
    return model.eval().requires_grad_(False).to(dev)


def states(name):
    best = int((base / name / "done").read_text())
    return {"init": 0, "best": best, "final": 60}


@lru_cache
def panels(split):
    return [array(split, k)[indices(split, k)["ix"]] for k in "BRP"]


@lru_cache
def positions(split):
    return np.concatenate(panels(split))


def samples(split, maximum=100000):
    ptr = array(split, "ptr")
    a = 0
    while a < len(ptr) - 1:
        b = max(a + 1, np.searchsorted(ptr, ptr[a] + maximum, side="right") - 1)
        if ptr[b] > ptr[a]:
            yield a, b
        a = b


def groupmask(split, mode, m):
    if mode == "M1":
        return m
    poi = array(split, "t") == 2
    key = array(split, "groups" if mode == "M2" else "host")
    ok = poi & (key >= 0)
    take = np.zeros(len(m), bool)
    take[key[ok & m]] = True
    return m | (ok & take[key])


def forward(net, d, m, mode="", rs=0):
    """Shuffle only unmasked inputs. Masked anchors keep their own geometry."""
    h, t, _z, i, j, r = d.args(m, 0, len(d.ptr) - 1)
    rng = torch.Generator(device=h.device).manual_seed(551 + rs)

    def perm(n):
        return torch.randperm(n, device=h.device, generator=rng)

    if mode in ("sem", "geo"):
        h = h.clone()
        cols = slice(64, None) if mode == "sem" else slice(0, 64)
        for k in range(3):
            a = torch.where((d.t == k) & ~m)[0]
            h[a, cols] = h[a[perm(len(a))], cols]
    if mode in ("flags", "dist", "rotate", "rewire"):
        r = r.clone()
        if mode == "rotate":
            theta = torch.rand(len(i), generator=rng, device=h.device) * 6.283185
            x, y = r[:, 6].clone(), r[:, 7].clone()
            r[:, 6] = theta.cos() * x - theta.sin() * y
            r[:, 7] = theta.sin() * x + theta.cos() * y
        else:
            j = j.clone()
            pair = d.t[i] * 3 + d.t[j]
            for k in range(9):
                a = torch.where(pair == k)[0]
                b = a[perm(len(a))]
                if mode == "rewire":
                    repl = j[b]
                    j[a] = torch.where(i[a] == repl, j[a], repl)
                elif mode == "dist":
                    r[a, 5] = r[b, 5]
                else:
                    r[a, :5] = r[b, :5]
    if mode == "none":
        i, j, r = i[:0], j[:0], r[:0]
    return net.encoder(h, t, m, i, j, r)


def setting(name):
    return config(name)
