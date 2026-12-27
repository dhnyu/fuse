import os
import pickle
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from assess import cp, epochs, ready
from diagnose import perturb
from run_obj import Encoder, O, U, arrays, inputs, unit
from scene import blocks, names
from scipy.stats import spearmanr

Y = Path(os.environ["Y"])
warnings.simplefilter("ignore", RuntimeWarning)
torch.set_num_threads(3)
torch.set_grad_enabled(False)
data = pickle.load(open(U / "pert.pkl", "rb"))
panel = {}
for label in [
    "original",
    *sorted(set.union(*(set(x) for x in data.values())) - {"original"}),
]:
    i = sorted(i for i in data if label in data[i])
    z, t = zip(*(data[j][label] for j in i))
    panel[label] = (np.array(i), torch.tensor(np.stack(z)), torch.tensor(np.stack(t)))
del data
obs = np.load(U / "training_origgrid.npy")[:, 0].sum(-1) > 0
co = unit(torch.tensor(obs.T, dtype=torch.float))
co = (co @ co.T).numpy()
counts = np.load(O / "counts.npy")[:, :3]
g = np.load(U / "evaluation_origgrid.npy")[:, 0]
miss = g[:, 34].sum(1) / np.maximum(g[:, :37].sum((1, 2)), 1e-12)
ix = np.random.default_rng(202).integers(0, 9000, (2, 100000))
i, j = ix[:, (counts.sum(1) > 0)[ix].all(0)]
z0 = arrays("evaluation")[0][:, 0]
x0 = torch.cat(inputs(torch.tensor(z0[:1024])), -2)
p = []
cols = "model test n mean q10 median q90".split()


def bands(x):
    for k in range(3):
        y = x.clone()
        a, b = blocks[k]
        y[:, k] = 0
        y[:, 3 + a : 3 + b] = 0
        yield "BRP"[k], y
    for k, (a, b) in enumerate([(0, 48), (48, 96), (96, 128)]):
        y = x.clone()
        for off in [1, 129]:
            y[:, :, off + a : off + b] = 0
        yield ["low", "mid", "high"][k], y


def equalmass():
    for j, (a, b) in enumerate(blocks):
        mass = z0[:, a : b - 3, 0].real
        idx = np.random.default_rng(204).choice(
            np.flatnonzero((mass > 0).sum(1) >= 2), 256, replace=False
        )
        z = torch.tensor(z0[idx], dtype=torch.complex128)
        c, u = np.argsort(-mass[idx], axis=1)[:, :2].T + a
        l = np.arange(256)
        y = z.clone()
        d = (z[l, c] * (z[l, u, 0].real / z[l, c, 0].real)[:, None] - z[l, u]) * 0.5
        y[l, c] -= d
        y[l, u] += d
        assert torch.allclose(y[:, :, 0], z[:, :, 0])
        yield "exchange" + "BRP"[j], torch.cat(inputs(torch.cat([z, y])), -2).float()


ex = list(equalmass())
for d in ready():
    if (d / "look.csv").exists():
        continue
    net = Encoder("A", 101)
    diag = []
    rows = []
    p = []
    for c, e in zip(cp, epochs(d)):
        key = d.name + "_" + c
        net.load_state_dict(torch.load(d / f"{e}.pt", map_location="cpu"))
        p.extend(perturb(key, panel, net=net))
        for k, y in [*bands(x0), *ex]:
            v, w = (
                unit(net(y)).chunk(2)
                if k.startswith("exchange")
                else (unit(net(x0)), unit(net(y)))
            )
            r = (1 - (v * w).sum(1)).numpy()
            p.append([key, k, len(r), r.mean(), *np.quantile(r, [0.1, 0.5, 0.9])])
        z = unit(torch.tensor(np.load(d / f"z{e}.npy"))).numpy()
        cosine = np.einsum("ij,ij->i", z[i], z[j])
        info = dict(
            model=key,
            cosine=cosine.mean(),
            sd=cosine.std(),
            count=spearmanr(
                cosine,
                -np.linalg.norm(np.log1p(counts[i]) - np.log1p(counts[j]), axis=1),
            ).statistic,
            missing=spearmanr(cosine, -abs(miss[i] - miss[j])).statistic,
        )
        l = net.lookup
        if not e:
            initial = l.clone()
        for t, (a, b) in zip("BRP", blocks):
            ix2 = np.triu_indices(b - a - 3, 1)
            u = unit(l[a : b - 3])
            m = (u @ u.T).numpy()
            info[t + "co"] = spearmanr(co[a : b - 3, a : b - 3][ix2], m[ix2]).statistic
            info[t + "mean"] = m[ix2].mean()
            info[t + "sd"] = m[ix2].std()
            np.fill_diagonal(m, -np.inf)
            for r in range(a, b - 3):
                h = m[r - a].argmax()
                rows.append(
                    [
                        key,
                        t,
                        names[r],
                        obs[:, r].sum(),
                        names[a + h],
                        m[r - a, h],
                        co[r, a + h],
                        (l[r] - initial[r]).norm().item(),
                    ]
                )
        diag.append(info)
    pd.DataFrame(p, columns=cols).to_csv(d / "pert.csv", index=False)
    pd.DataFrame(diag).to_csv(d / "diag.csv", index=False)
    pd.DataFrame(
        rows,
        columns=[
            "model",
            "type",
            "label",
            "frequency",
            "nearest",
            "cos",
            "cooccur",
            "move",
        ],
    ).to_csv(d / "look.csv", index=False)
    print(d.name)
for k in ["look", "diag", "pert"]:
    pd.concat([pd.read_csv(d / (k + ".csv")) for d in ready()]).to_csv(
        Y / (k + ".csv"), index=False
    )
