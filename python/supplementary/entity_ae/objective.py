import json
import math
from pathlib import Path

import torch
import torch.nn.functional as F
from data import root
from encoder import fields, mlp
from torch import nn

config = json.loads(Path(__file__).with_name("config.json").read_text())


def statistics(train):
    m = json.loads((root / "preprocessing.json").read_text())
    m["wave"] = torch.logspace(1, 3, 16).tolist()
    m["magscale"] = [train[k]["geo"][:, :128].std().item() for k in "BR"]
    m["xy"] = {k: [a["xy"].mean(0).tolist(), a["xy"].std(0).tolist()] for k, a in train.items()}
    return m


class Decoder(nn.Module):
    def __init__(self, c, m):
        super().__init__()
        h = c["entity"]
        self.xy = nn.Linear(h, 2)
        self.bg = nn.Linear(h, 26)
        self.geo = mlp(h, 128, 384)
        self.width = {k: [m["vocab"][key]["missing"] for key in keys] for k, keys in fields.items()}
        self.sem = nn.ModuleDict(
            {k: mlp(h, 64, sum(v) + {"B": 2, "R": 1, "P": 0}[k]) for k, v in self.width.items()}
        )
        self.register_buffer("coords", torch.tensor([m["xy"][k] for k in "BRP"]))
        self.register_buffer("scale", torch.tensor(m["magscale"]))
        self.threshold = c["phase_threshold"]

    def forward(self, h, k):
        logits = self.sem[k](h)
        n = sum(self.width[k])
        out = {"xy": self.xy(h), "bg": self.bg(h), "cat": logits[:, :n].split(self.width[k], 1)}
        if k != "P":
            out.update(geo=self.geo(h), num=logits[:, n:])
        return out


def hub(x, y):
    return F.smooth_l1_loss(x, y, reduction="none")


def phase_mask(m, t):
    amp = m.expm1()
    return (amp >= amp.amax(1, keepdim=True) * t) & (amp > 0)


def losses(d, k, a, h):
    i = "BRP".index(k)
    pred = d(h, k)
    mu, sd = d.coords[i]
    rel = hub(pred["xy"], (a["xy"] - mu) / sd).mean(1)
    sem = torch.zeros_like(rel)
    count = torch.zeros_like(rel)
    for j, v in enumerate(pred["cat"]):
        y = a["cat"][:, j]
        n = v.shape[1]
        sem += F.cross_entropy(v, y, ignore_index=n, reduction="none") / math.log(n)
        count += y != n
    geom = torch.zeros_like(rel)
    if k != "P":
        y, miss = a["num"].chunk(2, 1)
        sem += (hub(pred["num"], y) * (1 - miss)).sum(1)
        count += (1 - miss).sum(1)
        mag = a["geo"][:, :128]
        mask = phase_mask(mag, d.threshold)
        phase = 1 - F.cosine_similarity(
            pred["geo"][:, 128:].reshape(-1, 2, 128), a["geo"][:, 128:].reshape(-1, 2, 128), dim=1
        )
        geom = (
            hub(pred["geo"][:, :128], mag / d.scale[i]).mean(1)
            + (phase * mask).sum(1) / mask.sum(1).clamp_min(1)
        ) / 2
    b = a["bg"]
    v = pred["bg"]
    lc = -(b[:, :22] * F.log_softmax(v[:, :22], 1)).sum(1) / math.log(22)
    dem = hub(v[:, 23:25], b[:, 23:25]).mean(1)
    env = (lc * (b[:, 22] > 0) + dem * (b[:, 25] > 0) + hub(v[:, 22::3], b[:, 22::3]).mean(1)) / (
        1.0 + (b[:, 22] > 0) + (b[:, 25] > 0)
    )
    valid = a["available"].clone()
    valid[:, 2] &= count > 0
    terms = torch.stack([rel, geom, sem / count.clamp_min(1), env], 1) * valid
    return (terms / valid.sum(1, keepdim=True).clamp_min(1)).mean(0)
