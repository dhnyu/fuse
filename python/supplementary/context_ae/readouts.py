"""Matched source-unique Stage 1 readouts, including masked targets only."""

import sys
import time

import numpy as np
import pandas as pd
import torch
from batches import config
from common_dims import freq, m
from data import device
from inputs import array, mask
from native import scores
from panel import splits
from predict import artifacts, panel_file
from probe import metrics
from probes import small
from readout import panel_data, ridge
from runtime import panels, states
from torch import nn


def small_gpu(x, y, ok, n, b, cat, dev):
    torch.manual_seed(2301)
    X = x.to(dev)
    Y = y.to(dev)
    tr = ok[:n].to(dev)
    va = ok[n : n + b].to(dev)
    mx = X[:n][tr].mean(0)
    sd = X[:n][tr].std(0, unbiased=False)
    X = (X - mx) / torch.where(sd < 1e-7, 1, sd)
    X[:, sd < 1e-7] = 0
    model = nn.Sequential(
        nn.Linear(x.shape[1], 64), nn.GELU(), nn.Linear(64, y.shape[1])
    ).to(dev)
    opt = torch.optim.AdamW(
        model.parameters(), lr=0.006, weight_decay=0.0001, fused=True
    )
    if cat:
        Y = Y.argmax(1)
    loss = nn.CrossEntropyLoss() if cat else nn.MSELoss()
    ids = tr.nonzero().flatten()
    rng = torch.Generator().manual_seed(2301)
    best = float("inf")
    for ep in range(1, 21):
        for ix in ids[torch.randperm(len(ids), generator=rng).to(dev)].split(4096):
            opt.zero_grad(set_to_none=True)
            loss(model(X[ix]), Y[ix]).backward()
            opt.step()
        with torch.no_grad():
            val = loss(model(X[n : n + b][va]), Y[n : n + b][va]).item()
            if val < best:
                best = val
                chosen = ep
                best_state = {k: t.clone() for k, t in model.state_dict().items()}
    model.load_state_dict(best_state)
    with torch.no_grad():
        return model(X[n:]).cpu(), chosen


def read(name, k, dev="cpu", output_dir=None):
    output_dir = artifacts(name) if output_dir is None else output_dir
    kind = "BRP".index(k)
    ix, tasks, groups = panel_data(k)
    ids = [panels(s)[kind] for s in splits]
    ms = torch.from_numpy(np.concatenate([mask(s)[i] for s, i in zip(splits, ids)]))
    n, b = map(len, ix[:2])
    enc = config(name)["pre"]
    h = torch.from_numpy(
        np.concatenate([array(s, "h" if enc else "h0")[i] for s, i in zip(splits, ids)])
    )
    off = [sum(map(len, panels(s)[:kind])) for s in splits]
    out = []
    opts = []
    for ep in sorted(set(states(name).values())):
        layers = torch.from_numpy(
            np.concatenate(
                [
                    np.load(panel_file(name, ep, s), mmap_mode="r")[
                        :, :, a : a + len(i)
                    ]
                    for a, i, s in zip(off, ids, splits)
                ],
                2,
            )
        )
        views = {
            "context": layers[0, -1],
            "masked": layers[1, -1],
            "combined": torch.cat([h, layers[0, -1]], 1),
        }
        if not ep and (name.startswith("C0_") or not enc):
            views["entity"] = h
        for j, z in enumerate(layers[0, :-1]):
            views["layer" + str(j + 1)] = z
        for stage, x in views.items():
            for method in ("linear", "mlp"):
                rec = {
                    g: {
                        "name": name,
                        "ep": ep,
                        "kind": k,
                        "stage": stage,
                        "method": method,
                        "group": g,
                    }
                    for g in groups
                }
                for source, key, y, valid, cat in tasks:
                    ok = valid & ms if stage == "masked" else valid
                    if key in ("L6", "path6") or not ok[n : n + b].any():
                        continue
                    if method == "linear":
                        p, choice = ridge(x, y, ok, n, b)
                    else:
                        if key not in [
                            "A9",
                            "A11",
                            "ROAD_RANK",
                            "ROAD_TYPE",
                            "path5",
                            "fourier",
                            "L1",
                            "L2",
                            "L3",
                            "L4",
                            "L5",
                            "size",
                            "angle",
                            "bend",
                            "compact",
                            "straight",
                            "aspect",
                        ]:
                            continue
                        target = y.clone()
                        if key == "fourier":
                            target[:, :128] /= m["magscale"][kind]
                        p, choice = (small if dev == "cpu" else small_gpu)(
                            x, target, ok, n, b, cat, dev
                        )
                        if key == "fourier":
                            p[:, :128] *= m["magscale"][kind]
                    opts.append([ep, stage, method, key, choice])
                    for g, rows in groups.items():
                        sel = rows[ok[rows].numpy()]
                        if not len(sel):
                            continue
                        if cat:
                            labels, codes = cat
                            vals = scores(
                                labels[sel],
                                codes[p[sel - n].argmax(1).numpy()],
                                freq(k)[key],
                            )
                            rec[g].update(
                                {
                                    key + "_" + metric: value
                                    for metric, value in vals.items()
                                }
                            )
                        else:
                            rec[g].update(
                                metrics(key, y[sel], p[sel - n], None, None, m)
                            )
                out.extend(rec.values())
                print(name, k, ep, stage, method, flush=True)
    pd.DataFrame(opts, columns=["ep", "stage", "method", "key", "choice"]).to_csv(
        output_dir / ("params" + k + ".csv"), index=False
    )
    pd.DataFrame(out).to_csv(output_dir / ("probe" + k + ".csv"), index=False)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "gpu":
        lock, dev = device(int(sys.argv[2]))
        for name in sys.argv[3:]:
            while not (artifacts(name) / "evaluation.done").exists():
                time.sleep(2)
            if not (artifacts(name) / "probeP.csv").exists():
                read(name, "P", dev)
    elif len(sys.argv) > 1:
        name, k = sys.argv[1:]
        read(name, k)
    else:
        raise SystemExit("readouts.py RUN TYPE or readouts.py gpu GPU RUN ...")
