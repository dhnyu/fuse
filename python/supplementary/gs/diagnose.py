import json
import pickle
import time

import numpy as np
import pandas as pd
import torch
from compare import encode
from evaluate import dest, getnet
from learn import cols, seeds
from scene import U, V, arrays, blocks, equal, free, inputs, mix, semantic, unit
from selection import cpnames, epochs
from train_gs import Encoder, jobs


def network(d, e):
    k, s = d.name.split("-")
    net = Encoder(k, int(s))
    net.load_state_dict(
        torch.load(d / f"{e}.pt", map_location="cpu", weights_only=True)
    )
    return net.eval()


def raw(k, g, h, t):
    z = equal(g)
    if k in free:
        return mix(z, semantic(h, t, k))
    if k == "G0":
        return g.flatten(-2)
    if k == "G1":
        return torch.tensor(encode(k, 0, g.flatten(-2).numpy()), dtype=g.dtype)
    return z


def perturb(key, panel, k=None, net=None):
    rows = []
    out = {}
    for label, (ids, z, t) in panel.items():
        g, h = inputs(z)
        x = torch.cat([g, h], -2)
        if net is None:
            y = raw(k, g, h, t)
        else:
            y = net(x)
        out[label] = unit(y)
        if label == "original":
            d = h[:, :, 0:1]
            null = torch.cat(
                [d[:, a:b] * h[:, a:b].sum(1, keepdim=True) for a, b in blocks], 1
            )
            if net is not None:
                for a in ["geo", "sem", "mean"]:
                    out["drop_" + a] = unit(net(x, remove=a))
                out["null"] = unit(net(torch.cat([g, null], 1)))
            elif k == "GS2":
                out["null"] = raw("Null", g, h, t)
    for label, y in out.items():
        ids = panel[label][0] if label in panel else panel["original"][0]
        ref = "roadbase" if label.startswith("P3") else "original"
        baseline = out[ref][np.searchsorted(panel[ref][0], ids)]
        q = (1 - (baseline * y).sum(-1)).numpy()
        rows.append([key, label, len(q), q.mean(), *np.quantile(q, [0.1, 0.5, 0.9])])
    return rows


def cross(key, z):
    # query chunks, fixed row-index tie rule
    n = len(z)
    z = unit(z.float())
    rows = []
    for a in range(1, 7):
        parts = []
        for i in range(0, n, 1000):
            score = z[i : i + 1000, a] @ z[:, 0].T
            idx = torch.arange(i, i + len(score))
            j = torch.arange(len(score))
            pos = score[j, idx]
            rank = (
                1
                + (score > pos[:, None]).sum(1)
                + ((score == pos[:, None]) & (torch.arange(n) < idx[:, None])).sum(1)
            )
            neg = (score.sum(1) - pos) / (n - 1)
            ce = (score * 10).logsumexp(1) - 10 * pos
            score[j, idx] = -torch.inf
            parts.append(
                torch.stack(
                    [
                        ce,
                        pos,
                        neg,
                        pos - score.amax(1),
                        1 / rank,
                        rank == 1,
                        rank <= 5,
                        rank <= 10,
                    ],
                    1,
                )
            )
        rows.append(torch.cat(parts).double().mean(0).numpy())
    return [
        [key, k, *y]
        for k, y in zip(["S1", "S2", "S3"], np.array(rows).reshape(3, 2, -1).mean(1))
    ]


@torch.no_grad()
def main():
    torch.set_num_threads(9)
    path = U / "diagnosis"
    path.mkdir(exist_ok=True)
    data = pickle.load(open(U / "pert.pkl", "rb"))
    panel = {}
    for label in [
        "original",
        *sorted(set.union(*(set(x) for x in data.values())) - {"original"}),
    ]:
        ids = sorted(i for i in data if label in data[i])
        z, t = zip(*(data[i][label] for i in ids))
        panel[label] = (
            np.array(ids),
            torch.tensor(np.stack(z)),
            torch.tensor(np.stack(t)),
        )
    del data
    z, t = arrays("evaluation", True)
    g, h = inputs(torch.tensor(z))
    t = torch.tensor(t)
    x = torch.cat([g, h], -2)

    def save(key, y, rows):
        c = cross(key, y)
        pd.DataFrame(
            rows, columns=["model", "test", "n", "mean", "p10", "median", "p90"]
        ).to_csv(path / (key + ".csv"), index=False)
        pd.DataFrame(c, columns=["model", "family", *cols]).to_csv(
            path / (key + ".cross"), index=False
        )
        print(key, c[0][2], flush=True)

    for k in ["G0", "G0-equal", "G1", *free]:
        if not (path / (k + ".cross")).exists():
            save(k, raw(k, g, h, t), perturb(k, panel, k))
    for s in seeds:
        for label, e in [
            ("G5-Init", 0),
            ("G5", json.load(open(dest("G5", s) / "done"))["best"]),
        ]:
            key = f"{label}_{s}"
            if (path / (key + ".cross")).exists():
                continue
            model = getnet("G5", s, e)

            def geom(q, remove=""):
                return model(
                    q[:, :3].flatten(1)
                    if remove != "geo"
                    else torch.zeros_like(q[:, :3]).flatten(1)
                )

            save(key, model(g.flatten(-2)), perturb(key, panel, net=geom))
    while True:
        pending = 0
        for k, s in jobs:
            d = U / "runs" / f"{k}-{s}"
            if not (d / "done").exists():
                pending += 1
                continue
            for c, e in zip(cpnames, epochs(d)):
                key = d.name + "_" + c
                if (path / (key + ".cross")).exists():
                    continue
                net = network(d, e)
                save(
                    key,
                    torch.cat([net(y) for y in x.split(256)]),
                    perturb(key, panel, net=net),
                )
        if pending == 0:
            break
        time.sleep(4)
    for ext, file in [("csv", "perturbation"), ("cross", "cross")]:
        pd.concat(
            [
                pd.read_csv(f, keep_default_na=False)
                for f in sorted(path.glob("*." + ext))
            ]
        ).to_csv(V / (file + ".csv"), index=False)


if __name__ == "__main__":
    main()
