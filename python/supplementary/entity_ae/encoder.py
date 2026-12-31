"""Standalone, decoder-free inference for unmasked FM input batches."""

import torch
from torch import nn

names = {"B": "building", "R": "road", "P": "poi"}
fields = {
    "B": ["A9", "A11"],
    "R": ["ROAD_RANK", "ROAD_TYPE"],
    "P": [f"CLASS_L{i}" for i in range(1, 7)],
}


def position(x, w):
    p = 2 * torch.pi * x[:, :, None] / w[None, None, :]
    return torch.stack((p[:, 0].sin(), p[:, 0].cos(), p[:, 1].sin(), p[:, 1].cos()), 2).flatten(1)


def group(x, g, k):
    e = x["entities"]
    name = names[k]
    r = e[name + "_row_index"]
    a = {
        "xy": e["relative_position_m"][r],
        "cat": e[name + "_category"].long(),
        "bg": torch.cat([x["environment"][key][r] for key in ["LC", "DEM"]], 1),
        "local": e["local_entity_id"][r].long(),
        "available": e["modality_available"][r].bool(),
    }
    if k != "P":
        a.update(
            geo=torch.cat([v[r] for v in g], 1),
            num=torch.cat([e[name + "_numerical"], e[name + "_missing"].float()], 1),
        )
    return a


def mlp(a, b, c):
    return nn.Sequential(nn.Linear(a, b), nn.GELU(), nn.Linear(b, c))


class Encoder(nn.Module):
    def __init__(self, variant, cfg, meta):
        super().__init__()
        self.variant = variant
        self.cfg = cfg
        self.meta = meta
        p, g, s, b, t, h = [
            cfg[k] for k in ("position", "geometry", "semantic", "environment", "type", "entity")
        ]
        self.register_buffer("wave", torch.tensor(meta["wave"]))
        self.register_buffer("magscale", torch.tensor(meta["magscale"]))
        self.pos = nn.Linear(64, p)
        self.env = nn.Linear(26, b)
        self.type_code = nn.Embedding(3, t)
        self.lookup = nn.ModuleDict()
        self.sem = nn.ModuleDict()
        for k, keys in fields.items():
            dims = [32, 32] if k != "P" else meta["model"]["poi_hierarchy_dimensions"]
            for key, d in zip(keys, dims):
                self.lookup[key] = nn.Embedding(meta["vocab"][key]["size"], d)
            self.sem[k] = mlp(sum(dims) + {"B": 4, "R": 2, "P": 0}[k], 64, s)
        self.fuse = nn.Sequential(nn.Linear(p + g + s + b + t, h), nn.LayerNorm(h))
        if variant == "E3":
            self.geometry = nn.Linear(384, g)
        elif variant == "E4":
            self.geometry = mlp(384, 128, g)
        elif variant == "E5":
            self.mag = mlp(128, 64, 32)
            self.phase = mlp(256, 64, 32)
            self.geometry = mlp(64, 64, g)
        else:
            raise ValueError(variant)

    def encode_type(self, k, a):
        i = "BRP".index(k)
        p = self.pos(position(a["xy"], self.wave))
        if k == "P":
            g = p.new_zeros((len(p), self.cfg["geometry"]))
        else:
            mag = a["geo"][:, :128] / self.magscale[i]
            phase = a["geo"][:, 128:]
            if self.variant == "E5":
                mag, phase = self.mag(mag), self.phase(phase)
            g = self.geometry(torch.cat([mag, phase], 1))
        cats = [self.lookup[key](a["cat"][:, j]) for j, key in enumerate(fields[k])]
        if k != "P":
            cats.append(a["num"])
        vals = [p, g, self.sem[k](torch.cat(cats, 1)), self.env(a["bg"])]
        vals = [v * a["available"][:, j, None] for j, v in enumerate(vals)]
        h = self.fuse(torch.cat(vals + [self.type_code.weight[i].expand(len(p), -1)], 1))
        return dict(zip(["position", "geometry", "semantic", "environment", "fused"], [*vals, h]))

    def encode_modalities(self, batch):
        x, g = batch
        e = x["entities"]
        out = {
            key: self.wave.new_zeros(
                (len(e["entity_type"]), self.cfg["entity" if key == "fused" else key])
            )
            for key in ["position", "geometry", "semantic", "environment", "fused"]
        }
        for k, name in names.items():
            ix = e[name + "_row_index"]
            if not len(ix):
                continue
            for key, v in self.encode_type(k, group(x, g, k)).items():
                out[key][ix] = v
        return out

    def encode_entities(self, batch):
        return self.encode_modalities(batch)["fused"]

    def forward(self, batch):
        return self.encode_entities(batch)


def load_entity_encoder(checkpoint, device="cpu", frozen=True):
    state = torch.load(checkpoint, map_location="cpu", weights_only=True)
    net = Encoder(state["variant"], state["config"], state["meta"])
    net.load_state_dict(state["encoder"], strict=True)
    return net.to(device).train(not frozen).requires_grad_(not frozen)
