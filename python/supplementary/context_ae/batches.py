import json

import numpy as np
import torch
import torch.nn.functional as F
from inputs import array, bank, fields, mask, seed

meta = json.loads((bank("training") / "config.json").read_text())
widths = meta["width"]


def relation(x, y, b, d, p, t):
    flags = (
        (b[:, None] >> torch.arange(5, device=b.device, dtype=torch.uint8)) & 1
    ).float()
    return torch.cat(
        [flags, d[:, None] / 50, (p[y] - p[x]).float() / 50, t[x], t[y]], 1
    )


class Data:
    def __init__(self, split, graph, dev, pre=True, start=0, end=None):
        self.split = split
        self.dev = dev
        self.graph = graph
        ptr = array(split, "ptr")
        if end is None:
            end = len(ptr) - 1
        self.start = start
        self.end = end
        a, b = ptr[start], ptr[end]
        self.a = a
        self.b = b
        self.ptr = ptr[start : end + 1] - a

        def get(key, ix=slice(a, b)):
            return torch.from_numpy(array(split, key)[ix]).to(dev)

        self.h = get("h" if pre else "h0")
        self.t = get("t").long()
        self.typ = F.one_hot(self.t, 3).float()
        self.labels = get("y").long()
        self.lane = get("lane")
        self.xy = get("xy")
        self.setgraph(graph)

    def setgraph(self, graph):
        g = str(graph)
        ptr = array(self.split, g + "ptr")[self.start : self.end + 1]
        self.eptr = ptr - ptr[0]

        def get(key):
            return torch.from_numpy(array(self.split, g + key)[ptr[0] : ptr[-1]]).to(
                self.dev
            )

        self.i = get("x").long() - self.a
        self.j = get("y").long() - self.a
        self.r = relation(self.i, self.j, get("bit"), get("d"), self.xy, self.typ)

    def args(self, m, u, v):
        a, b = self.ptr[u], self.ptr[v]
        e = slice(self.eptr[u], self.eptr[v])
        return (
            self.h[a:b],
            self.typ[a:b],
            m[a:b],
            self.i[e] - int(a),
            self.j[e] - int(a),
            self.r[e],
        )

    def batches(self, limit=100000):
        a = 0
        while a < len(self.ptr) - 1:
            b = max(
                a + 1, np.searchsorted(self.ptr, self.ptr[a] + limit, side="right") - 1
            )
            if self.ptr[a] < self.ptr[b]:
                yield a, b
            a = b

    def masks(self, ep=0):
        return torch.from_numpy(mask(self.split, ep)[self.a : self.b]).to(self.dev)

    def targets(self, m):
        return [(m & (self.t == k)).nonzero().flatten() for k in range(3)]


def loss(model, c, targets, y, lane):
    result = []
    types = []
    for k, ids in enumerate(targets):
        losses = []
        valids = []
        for j, p in enumerate(model.decode(c[ids], k)):
            if k == 1 and j == 2:
                z = lane[ids]
                ok = z.isfinite()
                v = F.huber_loss(p[:, 0], z.nan_to_num(), reduction="none") * ok
                hit = (p[:, 0] - z).abs().nan_to_num()
            else:
                z = y[ids, j]
                ok = z >= 0
                v = F.cross_entropy(p, z, reduction="none", ignore_index=-1)
                hit = p.detach().argmax(1) == z
            count = ok.sum()
            total = v.sum()
            result.append(torch.stack([total.detach(), count, hit.detach().sum()]))
            losses.append(total / count.clamp_min(1))
            valids.append(count > 0)
        if len(ids):
            types.append(
                torch.stack(losses).sum() / torch.stack(valids).sum().clamp_min(1)
            )
    return torch.stack(types).mean(), torch.stack(result)


def summarize(stats):
    stats = stats.cpu().numpy()
    out = {}
    p = 0
    for k, keys in zip("BRP", fields):
        vals = []
        for key in keys:
            total, n, hits = stats[p]
            p += 1
            if n:
                out[key] = float(total / n)
                vals.append(total / n)
                out[key + ("_stdmae" if key == "lanes" else "_acc")] = float(hits / n)
        if vals:
            out[k] = float(np.mean(vals))
    out["loss"] = float(np.mean([out[k] for k in "BRP" if k in out]))
    return out


def config(name):
    arch, graph, level, pre, rs, region = name.split("_")
    return {
        "arch": arch,
        "graph": int(graph),
        "level": int(level),
        "pre": bool(int(pre)),
        "seed": int(rs),
        "region": region,
    }


def key(arch, g=7, l=3, pre=1, rs=seed, region="all"):
    return f"{arch}_{g}_{l}_{pre}_{rs}_{region}"
