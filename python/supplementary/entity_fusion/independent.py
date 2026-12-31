"""E8. Each decoder consumes just its own bottleneck. The fixed type vector is optional."""

import json
import math
from pathlib import Path

import pandas as pd
import torch
from dimensions import load_encoder as previous
from dimensions import out
from encoder import fields, mlp
from objective import hub, phase_mask
from stages import root, run_name, seed_of
from torch import nn
from torch.nn import functional as F

widths = json.loads(Path(__file__).with_name("config.json").read_text())["widths"]


class Independent(nn.Module):
    def __init__(self, c, m):
        super().__init__()
        self.cfg = c
        self.meta = m
        self.register_buffer("magscale", torch.tensor(m["magscale"]))
        self.type_code = nn.Embedding(3, 16).requires_grad_(False)
        self.geometry = nn.Linear(384, c["geometry"])
        self.lookup = nn.ModuleDict()
        self.sem = nn.ModuleDict()
        for k in "BRP":
            dims = [32, 32] if k != "P" else [8, 12, 16, 16, 24]
            for j, d in enumerate(dims):
                key = fields[k][j]
                n = len(m["poi"][j]) + 1 if k == "P" else m["vocab"][key]["size"]
                self.lookup[key] = nn.Embedding(n, d)
            self.sem[k] = mlp(sum(dims) + {"B": 4, "R": 2, "P": 0}[k], 64, c["semantic"])

    def geometry_code(self, k, a):
        assert k in "BR"
        return self.geometry(
            torch.cat([a["geo"][:, :128] / self.magscale["BR".index(k)], a["geo"][:, 128:]], 1)
        )

    def semantic_code(self, k, a):
        cat = a["cat"]
        if k == "P":
            x = [
                self.lookup[name](cat[:, j].clamp_min(0)) * a["valid"][:, j, None]
                for j, name in enumerate(fields[k][:5])
            ]
        else:
            x = [self.lookup[name](cat[:, j]) for j, name in enumerate(fields[k])] + [a["num"]]
        return self.sem[k](torch.cat(x, 1))

    def encode_type(self, k, a):
        s = self.semantic_code(k, a)
        g = self.geometry_code(k, a) if k != "P" else s.new_zeros(len(s), self.cfg["geometry"])
        return {"geometry": g, "semantic": s, "fused": torch.cat([g, s], 1)}

    def forward(self, k, a, normalized=False, include_type=False):
        z = self.encode_type(k, a)
        if not normalized and not include_type:
            return z["fused"]
        parts = [z["geometry"], z["semantic"]]
        if normalized:
            parts = [F.normalize(t) for t in parts]
        if include_type:
            if self.cfg["entity"] != 96:
                raise ValueError("Type diagnostic is defined for 64+32 only")
            parts.append(self.type_code.weight["BRP".index(k)].expand(len(parts[0]), -1))
        return torch.cat(parts, 1)


class Heads(nn.Module):
    def __init__(self, c, m):
        super().__init__()
        self.register_buffer("scale", torch.tensor(m["magscale"]))
        self.geo = mlp(c["geometry"], 128, 384)
        self.width = {k: [m["vocab"][key]["missing"] for key in fields[k]] for k in "BR"}
        self.width["P"] = [len(v) for v in m["poi"]]
        self.sem = nn.ModuleDict(
            {
                k: mlp(c["semantic"], 64, sum(v) + {"B": 2, "R": 1, "P": 0}[k])
                for k, v in self.width.items()
            }
        )
        self.threshold = c["phase_threshold"]
        self.g = c["geometry"]

    def attributes(self, k, s):
        x = self.sem[k](s)
        n = sum(self.width[k])
        return x[:, :n].split(self.width[k], 1), x[:, n:]

    def forward(self, h, k):
        # Exact inverse of the unweighted concatenation, used only in the evaluation adapter.
        logits, num = self.attributes(k, h[:, self.g :])
        r = {"cat": logits}
        if k != "P":
            r.update(geo=self.geo(h[:, : self.g]), num=num)
        return r


def geometry_loss(e, d, k, a):
    p = d.geo(e.geometry_code(k, a))
    mag = a["geo"][:, :128]
    mask = phase_mask(mag, d.threshold)
    phase = 1 - F.cosine_similarity(
        p[:, 128:].reshape(-1, 2, 128), a["geo"][:, 128:].reshape(-1, 2, 128), dim=1
    )
    return (
        (
            hub(p[:, :128], mag / d.scale["BR".index(k)]).mean(1)
            + (phase * mask).sum(1) / mask.sum(1).clamp_min(1)
        )
        / 2
    ).mean()


def semantic_loss(e, d, k, a):
    s = e.semantic_code(k, a)
    logits, num = d.attributes(k, s)
    total = s.new_zeros(len(s))
    count = torch.zeros_like(total)
    for j, v in enumerate(logits):
        y = a["cat"][:, j]
        n = v.shape[1]
        if k == "P":
            y = y.masked_fill(~a["supervise"][:, j], n)
        total += F.cross_entropy(v, y, ignore_index=n, reduction="none") / math.log(n)
        count += y != n
    if k != "P":
        y, miss = a["num"].chunk(2, 1)
        total += (hub(num, y) * (1 - miss)).sum(1)
        count += (1 - miss).sum(1)
    return (total / count.clamp_min(1)).mean()


def init(v, dev):
    seed = seed_of(v)
    ref = previous(out / run_name("E7-96", seed) / "e0.pt")
    width = v.split("_")[0][3:]
    g, s = widths[width]
    c = dict(ref.cfg, model="E8-" + width, entity=int(width), geometry=g, semantic=s)
    torch.manual_seed(seed)
    e = Independent(c, ref.meta)
    d = Heads(c, ref.meta)
    for i, (name, layer) in enumerate(list(e.named_modules()) + list(d.named_modules())):
        if isinstance(layer, nn.Linear):
            torch.manual_seed(seed + i * 109)
            layer.reset_parameters()
    base = ref.state_dict()
    for key, t in e.state_dict().items():
        if key in base and base[key].shape == t.shape:
            t.copy_(base[key])
    return e.to(dev), d.to(dev)


def epochs(v):
    a = pd.read_csv(root / v / "history.csv")
    g, s = [int(a["val_" + key].idxmin()) for key in ["geo", "sem"]]
    return {"init": 0, "best": g if g == s else 61, "joint": int(a.val_loss.idxmin()), "final": 60}


def load_entity_encoder(file, dev="cpu"):
    ck = torch.load(file, map_location="cpu", weights_only=True)
    e = Independent(ck["config"], ck["meta"])
    e.load_state_dict(ck["encoder"])
    return e.eval().requires_grad_(False).to(dev)


def restore(v, ep, dev="cpu"):
    file = root / v / ("best.pt" if ep == 61 else f"e{ep}.pt")
    e = load_entity_encoder(file, dev)
    d = Heads(e.cfg, e.meta)
    d.load_state_dict(torch.load(file, weights_only=True, map_location="cpu")["decoder"])
    return e, d.eval().requires_grad_(False).to(dev)
