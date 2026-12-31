"""Independent probes per target. Encoder outputs have no autograd graph."""

import sys

import pandas as pd
import torch
from common_dims import deltas, freq, m
from data import device
from native import scores
from panel import splits
from probe import metrics
from readout import panel_data, ridge
from stages import features, fresh, prior, root, states
from torch import nn


def small(x, y, ok, n, b, cat, dev):
    torch.manual_seed(2301)
    X = x.to(dev)
    Y = y.to(dev)
    tr = ok[:n].to(dev)
    va = ok[n : n + b].to(dev)
    mx = X[:n][tr].mean(0)
    sd = X[:n][tr].std(0, unbiased=False)
    X = (X - mx) / torch.where(sd < 1e-7, 1, sd)
    X[:, sd < 1e-7] = 0
    model = nn.Sequential(nn.Linear(x.shape[1], 64), nn.GELU(), nn.Linear(64, y.shape[1])).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=0.006, weight_decay=0.0001, fused=True)
    if cat:
        Y = Y.argmax(1)
    loss = nn.CrossEntropyLoss() if cat else nn.MSELoss()
    ids = tr.nonzero().flatten()
    rng = torch.Generator(device=dev).manual_seed(2301)
    best = float("inf")
    for ep in range(1, 21):
        for ix in ids[torch.randperm(len(ids), device=dev, generator=rng)].split(4096):
            opt.zero_grad(set_to_none=True)
            loss(model(X[ix]), Y[ix]).backward()
            opt.step()
        with torch.no_grad():
            val = loss(model(X[n : n + b][va]), Y[n : n + b][va]).item()
            if val < best:
                best = val
                chosen = ep
                pred = model(X[n:]).cpu()
    return pred, chosen


def run(k, vs, dev=None):
    idx, tasks, groups = panel_data(k)
    n, b = map(len, idx[:2])
    method = "linear" if dev is None else "mlp"
    for v in vs:
        target = root / f"{method}_{k}_{v}.csv"
        if target.exists():
            continue
        records = []
        params = []
        for ep in sorted(set(states(v).values())):
            zs = [features(v, ep, k, s, ii) for s, ii in zip(splits, idx)]
            for stage in zs[0]:
                x = torch.cat([a[stage] for a in zs])
                assert not x.requires_grad
                rec = {
                    g: {"model": v, "epoch": ep, "kind": k, "stage": stage, "group": g, "n": len(rows)}
                    for g, rows in groups.items()
                }
                for source, key, y, ok, cat in tasks:
                    if stage in ["geometry", "semantic"] and stage != source:
                        continue
                    if key in ("L6", "path6") or not ok[n : n + b].any():
                        continue
                    if dev is not None:
                        if key not in ["A9", "A11", "ROAD_RANK", "path5", "fourier"]:
                            continue
                        p, choice = small(x, y, ok, n, b, cat, dev)
                    else:
                        p, choice = ridge(x, y, ok, n, b)
                    params.append(
                        {
                            "model": v,
                            "epoch": ep,
                            "kind": k,
                            "stage": stage,
                            "target": key,
                            "choice": choice,
                        }
                    )
                    for g, rows in groups.items():
                        ix = rows[ok[rows].numpy()]
                        if not len(ix):
                            continue
                        if cat:
                            labels, codes = cat
                            values = scores(
                                labels[ix], codes[p[ix - n].argmax(1).numpy()], freq(k)[key]
                            )
                            rec[g].update({key + "_" + metric: val for metric, val in values.items()})
                        else:
                            rec[g].update(metrics(key, y[ix], p[ix - n], None, None, m))
                for state, val in states(v).items():
                    if ep == val:
                        records.extend([dict(**r, state=state) for r in rec.values()])
            print(method, k, v, ep)
        pd.DataFrame(params).to_csv(root / f"choice{method}_{k}_{v}.csv", index=False)
        deltas(pd.DataFrame(records), ["model", "kind", "stage", "group"]).to_csv(target, index=False)


if __name__ == "__main__":
    vs = prior if sys.argv[1] == "A" else fresh
    i = int(sys.argv[2])
    if sys.argv[3] == "gpu":
        lock, dev = device(i)
        for k in "BRP":
            run(k, vs[i::2], dev)
    else:
        for k in "PBR":
            run(k, vs[i :: int(sys.argv[3])])
