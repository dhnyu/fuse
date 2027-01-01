"""Only h, entity type, mask and sparse receiver-neighbor relations enter the model."""

import zlib

import torch
import torch.nn.functional as F
from torch import nn

depths = {
    "C0": 0,
    "C1a": 1,
    "C1b": 2,
    "C2": 1,
    "C3": 2,
    "C3-3L": 3,
    "C4": 2,
    "C5": 2,
    "C5-1L": 1,
    "C5-3L": 3,
}


def mean(x, i, n, den):
    return x.new_zeros(n, x.shape[1]).index_add_(0, i, x) * den


def attention(q, k, v, bias, i, j, n):
    score = (q[i].reshape(-1, 4, 8) * k[j].reshape(-1, 4, 8)).sum(2) * (8**-0.5) + bias
    mx = score.new_full((n, 4), -torch.inf).index_reduce_(0, i, score.detach(), "amax")
    e = (score - mx[i]).exp()
    w = e / e.new_zeros(n, 4).index_add_(0, i, e)[i]
    msg = (w[:, :, None] * v.reshape(-1, 4, 8)).reshape(-1, 32)
    return msg.new_zeros(n, 32).index_add_(0, i, msg), w


class Layer(nn.Module):
    def __init__(self, style, level):
        super().__init__()
        self.fm = style.startswith("C5")
        self.att = self.fm or style == "C4"
        d = 100 + 32 * int(level > 0)
        self.value = nn.Linear(d, 32)
        self.space = nn.Linear(16, 32, bias=False)
        if self.att:
            self.q = nn.Linear(68 + 32 * int(level > 0), 32)
            self.key = nn.Linear(d, 32)
            self.bias = nn.Linear(16, 4, bias=False)
        if self.fm:
            if level == 0:
                self.residual = nn.Linear(68, 32)
            self.output = nn.Linear(32, 32)
            self.norm = nn.LayerNorm(32)
            self.ffn = nn.Sequential(nn.Linear(32, 64), nn.GELU(), nn.Linear(64, 32))
        else:
            self.update = nn.Linear(100, 32)
        self.out = nn.LayerNorm(32)

    def forward(self, h, own, prev, i, j, rel, den):
        x = h if prev is None else torch.cat([h, prev], 1)
        val = self.value(x)[j] + self.space(rel)
        if not self.fm:
            val = F.gelu(val)
        w = None
        if self.att:
            q = self.q(own if prev is None else torch.cat([own, prev], 1))
            a, w = attention(q, self.key(x), val, self.bias(rel), i, j, len(x))
        else:
            a = mean(val, i, len(x), den)
        if self.fm:
            z = self.norm(
                (self.residual(own) if prev is None else prev) + self.output(a)
            )
            return self.out(z + self.ffn(z)), w
        return self.out(F.gelu(self.update(torch.cat([own, a], 1)))), w


class Context(nn.Module):
    def __init__(self, arch, level=3):
        super().__init__()
        self.arch = arch
        self.level = level
        if arch == "C0" or arch.startswith("C1"):
            self.proj = nn.Sequential(
                nn.Linear(68 if arch == "C0" else 168, 32), nn.GELU(), nn.LayerNorm(32)
            )
        else:
            self.rel = nn.Linear(14, 16)
            self.layers = nn.ModuleList([Layer(arch, l) for l in range(depths[arch])])

    def forward(self, h, typ, mask, i, j, r):
        masked = h[:, 64:].masked_fill(mask[:, None], 0)
        own = torch.cat([h[:, :64], typ, mask[:, None]], 1)
        if self.arch == "C0":
            return [self.proj(own)], []
        x = torch.cat([own, masked], 1)
        den = (
            x.new_zeros(len(h))
            .index_add_(0, i, x.new_ones(len(i)))
            .clamp_min_(1)
            .reciprocal_()[:, None]
        )
        layers = []
        weights = []
        if self.arch.startswith("C1"):
            for _ in range(depths[self.arch]):
                x = mean(x[j], i, len(h), den)
                layers.append(self.proj(torch.cat([own, x], 1)))
            return layers, []
        if self.level < 3:
            r = r.clone()
            r[:, [0, 5, 6][self.level] : 8] = 0
        rel = self.rel(r)
        z = None
        for layer in self.layers:
            z, w = layer(x, own, z, i, j, rel, den)
            layers.append(z)
            if w is not None:
                weights.append(w)
        return layers, weights

    @torch.inference_mode()
    def encode(self, h, t, edges, point, mask=None):
        if mask is None:
            mask = torch.zeros(len(h), dtype=torch.bool, device=h.device)
        c = self(h, F.one_hot(t.long(), 3).float(), mask, *edges)[0][-1]
        entity = torch.cat([h[:, :64], h[:, 64:].masked_fill(mask[:, None], 0)], 1)
        return {
            "geometry_embedding": entity[:, :64],
            "semantic_embedding": entity[:, 64:],
            "entity_embedding": entity,
            "context_embedding": c,
            "contextualized_entity_embedding": torch.cat([entity, c], 1),
            "entity_type": t,
            "representative_point": point,
        }


class Model(nn.Module):
    def __init__(self, cfg, widths):
        super().__init__()
        self.encoder = Context(cfg["arch"], cfg["level"])
        self.head = nn.ModuleList([nn.Linear(32, sum(ws)) for ws in widths])
        self.widths = widths
        for name, m in self.named_modules():
            if isinstance(m, nn.Linear):
                torch.manual_seed(cfg["seed"] + zlib.crc32(name.encode()))
                m.reset_parameters()

    def decode(self, c, k):
        return self.head[k](c).split(self.widths[k], 1)


def load_context_encoder(path, device="cpu"):
    ck = torch.load(path, map_location="cpu", weights_only=True)
    cfg = ck["config"]
    encoder = Context(cfg["arch"], cfg["level"])
    encoder.load_state_dict(ck["encoder"])
    encoder.config = cfg
    return encoder.to(device).requires_grad_(False).eval()
