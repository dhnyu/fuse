import json
import pickle

import numpy as np
import pandas as pd
import shapely as sh
import torch
from bank import O
from scene import U, V, arrays, blocks, free, inputs, semantic, start
from spectral import coeff, synthetic

rng = np.random.default_rng(123)
errors = {}


def check(k, a, b, tol=1e-8):
    e = float(np.max(abs(a - b)))
    errors[k] = max(e, errors.get(k, 0))
    assert e < tol, (k, e)


def verify(g, j, c):
    if not len(g):
        return
    z = np.stack([coeff([q], j, 0) for q in g])
    y = np.eye(c.max() + 1)[c]
    agg = y.T @ z
    check("sum", agg.sum(0), coeff(g, j, 0))
    check("order", coeff(g[::-1], j, 0), coeff(g, j, 0))
    for k in np.unique(c):
        check("cat", agg[k], coeff(g[c == k], j, 0))
        check(
            "mass",
            agg[k, 0],
            (
                [sh.area, sh.length, lambda x: np.ones(len(x))][j](g[c == k]).sum()
                / [250000, 500, 1][j]
            ),
        )
    null = agg[:, :1] * agg.sum(0) / agg[:, 0].sum()
    check("dc", null[:, 0], agg[:, 0])
    check("margin", null.sum(0), agg.sum(0))
    e = torch.tensor(rng.normal(size=(y.shape[1], 4)), requires_grad=True)

    def calc(x):
        return torch.view_as_real(torch.tensor(x)).flatten(1)

    direct = (torch.tensor(y) @ e).T @ calc(z)
    cached = e.T @ calc(agg)
    check("forward", direct.detach().numpy(), cached.detach().numpy())

    def grad(x):
        return torch.autograd.grad(x.square().mean(), e)[0].numpy()

    check("gradient", grad(direct), grad(cached))
    a = y @ e.detach().numpy()
    b = rng.normal(size=a.shape)
    check(
        "inner",
        np.vdot(a.T @ z, b.T @ z[::-1]).real,
        ((a @ b.T) * (z.conj() @ z[::-1].T).real).sum(),
        1e-6,
    )


for j, g in enumerate(synthetic()):
    verify(g, j, np.arange(len(g)))
raw = pickle.load(open(next((U / "parts").glob("*")), "rb"))
for r in list(raw.values())[:5]:
    for j, x in enumerate(r):
        if x:
            verify(sh.from_wkb(x[0][:60]), j, x[2][:60] + 1)
g, h = inputs(torch.zeros(2, 67, 129, dtype=torch.complex64))
for k in free:
    assert not semantic(h, torch.zeros(2, 67, 16), k).any()
for s in ["training", "validation", "evaluation"]:
    x = pd.read_csv(U / (s + "_bank.csv"), index_col=0)
    assert list(x.index) == list(pd.read_csv(O / (s + ".csv")).scene_id)
    print(s, (x.iloc[:, 3:] > 0).sum().values, x.iloc[:, 3:].sum().values)
    z, t = arrays(s, True)
    assert np.isfinite(z).all() and np.isfinite(t).all()
    check(
        s + " original",
        np.add.reduceat(z[:, 0].astype("complex128"), start, 1),
        np.load(O / (s + ".npy"), mmap_mode="r")[:, 0],
        0.001,
    )
    print(
        "diversity",
        [(np.count_nonzero(z[:, 0, a:b, 0], axis=1) > 1).mean() for a, b in blocks],
    )
print(errors)
json.dump(errors, open(V / "checks.json", "w"))
