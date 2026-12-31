"""No scene inputs. The E7 forward signature accepts only corrected semantic and intrinsic data."""

import json
import math
import os
from pathlib import Path

import torch
import torch.nn.functional as F
from data import load, raw, root
from encoder import fields, mlp, position
from fixed import POIInputs
from objective import config, hub, phase_mask
from torch import nn

out = Path(os.environ["ED"])
plan = json.loads(Path(__file__).with_name("config.json").read_text())
seeds = plan["seeds"]
widths = plan["widths"]
models = ["E3-Fixed-L6", "E3-Fixed-L5"] + ["E7-" + str(d) for d in widths]
runs = models + [f"E7-{d}_{s}" for s in seeds[1:] for d in widths]


def settings(run):
    v, _, s = run.partition("_")
    assert run in runs
    full = v.startswith("E3")
    c = dict(
        config,
        model=v,
        seed=int(s or seeds[0]),
        entity=128 if full else int(v[3:]),
        cap=6 if v.endswith("L6") else 5,
        full=full,
    )
    if not full:
        c.update(position=0, environment=0)
    return c


def metadata(c):
    m = load(root / "E3/e0.pt")["meta"]
    m["poi"] = json.loads((Path(os.environ["PH"]) / "training_vocab.json").read_text())[: c["cap"]]
    m["vocab"] = {k: v for k, v in m["vocab"].items() if not k.startswith("CLASS_")}
    if not c["full"]:
        del m["xy"], m["wave"]
    return m


def fixed_data(k, split, idx, c, a=None):
    if a is None and (k != "P" or c["full"]):
        a = raw(split, k)
    b = {}
    if c["full"]:
        b.update(xy=a["xy"][idx], bg=a["bg"][idx])
    if k == "P":
        p = POIInputs(c["cap"]).batch(split, idx)
        b.update(
            cat=torch.from_numpy(p["lookup"]).long(),
            valid=torch.from_numpy(p["valid"]),
            supervise=torch.from_numpy(p["supervise"]),
            terminal=torch.from_numpy(p["terminal"]),
        )
    else:
        b.update(cat=a["cat"][idx].long(), geo=a["geo"][idx], num=a["num"][idx])
    return b


class Entity(nn.Module):
    def __init__(self, c, m):
        super().__init__()
        self.cfg = c
        self.meta = m
        self.register_buffer("magscale", torch.tensor(m["magscale"]))
        if c["full"]:
            self.register_buffer("wave", torch.tensor(m["wave"]))
            self.pos = nn.Linear(64, 32)
            self.env = nn.Linear(26, 16)
        self.type_code = nn.Embedding(3, 16)
        self.geometry = nn.Linear(384, 64)
        self.lookup = nn.ModuleDict()
        self.sem = nn.ModuleDict()
        for k in "BRP":
            dims = [32, 32] if k != "P" else [8, 12, 16, 16, 24, 32][: c["cap"]]
            for j, d in enumerate(dims):
                key = fields[k][j]
                n = len(m["poi"][j]) + 1 if k == "P" else m["vocab"][key]["size"]
                self.lookup[key] = nn.Embedding(n, d)
            self.sem[k] = mlp(sum(dims) + {"B": 4, "R": 2, "P": 0}[k], 64, 32)
        self.fuse = nn.Sequential(
            nn.Linear(160 if c["full"] else 112, c["entity"]), nn.LayerNorm(c["entity"])
        )

    def encode_type(self, k, a):
        i = "BRP".index(k)
        cat = a["cat"]
        codes = []
        if k == "P":
            for j, key in enumerate(fields[k][: self.cfg["cap"]]):
                # No trainable padding. A safe index is masked out before the linear layer.
                codes.append(self.lookup[key](cat[:, j].clamp_min(0)) * a["valid"][:, j, None])
            g = self.type_code.weight.new_zeros(len(cat), 64)
        else:
            codes = [self.lookup[key](cat[:, j]) for j, key in enumerate(fields[k])]
            codes.append(a["num"])
            g = self.geometry(torch.cat([a["geo"][:, :128] / self.magscale[i], a["geo"][:, 128:]], 1))
        s = self.sem[k](torch.cat(codes, 1))
        z = {"geometry": g, "semantic": s}
        parts = [g, s]
        if self.cfg["full"]:
            z.update(position=self.pos(position(a["xy"], self.wave)), environment=self.env(a["bg"]))
            parts = [z["position"], g, s, z["environment"]]
        z["fused"] = self.fuse(torch.cat(parts + [self.type_code.weight[i].expand(len(cat), -1)], 1))
        return z

    def forward(self, k, a):
        return self.encode_type(k, a)["fused"]


class Recovery(nn.Module):
    def __init__(self, c, m):
        super().__init__()
        self.full = c["full"]
        h = c["entity"]
        self.register_buffer("scale", torch.tensor(m["magscale"]))
        self.threshold = c["phase_threshold"]
        if self.full:
            self.xy = nn.Linear(h, 2)
            self.bg = nn.Linear(h, 26)
            self.register_buffer("coords", torch.tensor([m["xy"][k] for k in "BRP"]))
        self.geo = mlp(h, 128, 384)
        self.width = {k: [m["vocab"][key]["missing"] for key in fields[k]] for k in "BR"}
        self.width["P"] = [len(v) for v in m["poi"]]
        self.sem = nn.ModuleDict(
            {k: mlp(h, 64, sum(v) + {"B": 2, "R": 1, "P": 0}[k]) for k, v in self.width.items()}
        )

    def forward(self, h, k):
        s = self.sem[k](h)
        n = sum(self.width[k])
        r = {"cat": s[:, :n].split(self.width[k], 1)}
        if k != "P":
            r.update(num=s[:, n:], geo=self.geo(h))
        if self.full:
            r.update(xy=self.xy(h), bg=self.bg(h))
        return r


def losses(d, k, a, h):
    i = "BRP".index(k)
    pred = d(h, k)
    sem = h.new_zeros(len(h))
    count = torch.zeros_like(sem)
    for j, v in enumerate(pred["cat"]):
        n = v.shape[1]
        y = a["cat"][:, j]
        if k == "P":
            y = y.masked_fill(~a["supervise"][:, j], n)
        sem += F.cross_entropy(v, y, ignore_index=n, reduction="none") / math.log(n)
        count += y != n
    geom = torch.zeros_like(sem)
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
    sem = sem / count.clamp_min(1)
    denom = (count > 0).float() + int(k != "P")
    if not d.full:
        return (torch.stack([geom, sem], 1) / denom[:, None].clamp_min(1)).mean(0)
    mu, sd = d.coords[i]
    rel = hub(pred["xy"], (a["xy"] - mu) / sd).mean(1)
    b = a["bg"]
    v = pred["bg"]
    lc = -(b[:, :22] * F.log_softmax(v[:, :22], 1)).sum(1) / math.log(22)
    dem = hub(v[:, 23:25], b[:, 23:25]).mean(1)
    env = (lc * (b[:, 22] > 0) + dem * (b[:, 25] > 0) + hub(v[:, 22::3], b[:, 22::3]).mean(1)) / (
        1.0 + (b[:, 22] > 0) + (b[:, 25] > 0)
    )
    return (torch.stack([rel, geom, sem, env], 1) / (denom[:, None] + 2)).mean(0)


def initialize(run, dev):
    c = settings(run)
    m = metadata(c)
    torch.manual_seed(c["seed"])
    e = Entity(c, m)
    d = Recovery(c, m)
    # Use the saved E3 initialization wherever shapes and vocabulary semantics agree.
    prior = load(root / "E3/e0.pt")
    for module, key in [(e, "encoder"), (d, "decoder")]:
        for name, layer in module.named_modules():
            if not isinstance(layer, (nn.Embedding, nn.Linear, nn.LayerNorm)):
                continue
            torch.manual_seed(
                c["seed"] + int.from_bytes((key + "." + name).encode(), "big") % 2147483647
            )
            layer.reset_parameters()
            shared = prior[key].get(name + ".weight")
            if (
                c["seed"] == seeds[0]
                and shared is not None
                and shared.shape == layer.weight.shape
                and not name.startswith("lookup.CLASS")
            ):
                layer.load_state_dict({p: prior[key][name + "." + p] for p in layer.state_dict()})
            if isinstance(layer, nn.Linear) and layer.bias is not None:
                bias = prior[key].get(name + ".bias")
                if c["seed"] == seeds[0] and bias is not None and bias.shape == layer.bias.shape:
                    layer.bias.data.copy_(bias)
                elif c["seed"] != seeds[0]:
                    torch.manual_seed(
                        c["seed"]
                        + int.from_bytes((key + "." + name + ".bias").encode(), "big") % 2147483647
                    )
                    bound = (shared.shape[1] if shared is not None else layer.in_features) ** -0.5
                    nn.init.uniform_(layer.bias, -bound, bound)
    return e.to(dev), d.to(dev)


def load_encoder(file, dev="cpu"):
    data = torch.load(file, map_location="cpu", weights_only=True)
    e = Entity(data["config"], data["meta"])
    e.load_state_dict(data["encoder"])
    return e.to(dev).requires_grad_(False).eval()


def restore(run, epoch, dev="cpu"):
    file = out / run / f"e{epoch}.pt"
    e = load_encoder(file, dev)
    d = Recovery(e.cfg, e.meta)
    d.load_state_dict(load(file)["decoder"])
    return e, d.to(dev).eval().requires_grad_(False)
