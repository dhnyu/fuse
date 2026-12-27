import json

import numpy as np
import pandas as pd
import torch
from bank import O
from evaluate import dest
from learn import seeds
from scene import (
    U,
    V,
    arrays,
    blocks,
    device,
    equal,
    free,
    inputs,
    mask,
    mix,
    names,
    save_rank,
    semantic,
    weights,
)

dev = device(0)
d = U / "base"
d.mkdir(exist_ok=True)
m = mask("evaluation", dev)


def write(name, z):
    assert z.isfinite().all()
    np.save(d / (name + ".npy"), z.cpu().numpy())
    save_rank(d / (name + "_rank.npy"), z, m)
    print(name)


z, t = [torch.tensor(x[:, 0], device=dev) for x in arrays("evaluation")]
g, h = inputs(z)
geo = equal(g)
assert torch.allclose(
    geo,
    torch.tensor(np.load(O / "vectors/G0-equal_0.npy"), device=dev, dtype=torch.float),
    atol=2e-6,
)
stats = []
for k in free:
    y = semantic(h, t, k)
    np.save(d / (k + "_semantic.npy"), y.cpu().numpy())
    for w in weights[1:]:
        write(k + "_" + str(w), mix(geo, y, w))
for a, b in blocks:
    x = h[:, a:b]
    null = x[:, :, 0:1] * x.sum(1, keepdim=True)
    for name, v in [("GS2", x), ("Null", null), ("Residual", x - null)]:
        for i, l in enumerate(v.norm(dim=2).square().mean(0).tolist()):
            stats.append([a, name, names[a + i], l])
pd.DataFrame(stats, columns=["start", "model", "category", "energy"]).to_csv(
    V / "energy.csv", index=False
)
for k in ["G0", "G0-equal", "G1", "FM", "FM-Init"]:
    write(k, torch.tensor(np.load(O / "vectors" / (k + "_0.npy")), device=dev))
for s in seeds:
    p = dest("G5", s)
    for e, k in [(0, "G5-Init"), (json.load(open(p / "done"))["best"], "G5")]:
        write(
            k + "_" + str(s),
            torch.tensor(np.load(p / "emb.npy", mmap_mode="r")[e], device=dev),
        )
print("rank done")
