"""Train-only standardization, matched Stage 1 panels, independent Ridge readouts."""

import sys
import time

import numpy as np
import pandas as pd
import torch
from common_dims import categorical, deltas, features, freq, m, shape, states, trials
from data import raw, root, take
from dimensions import config, out, runs
from evaluate import nums
from native import scores
from panel import indices, splits
from probe import metrics


def panel_data(k):
    idx = [indices(s, k)["ix"] for s in splits]
    n, b = [len(x) for x in idx[:2]]
    assert (n, b) == (32768, 8192)
    sides = [take(raw(s, k), ix) for s, ix in zip(splits, idx)]
    y = [categorical(k, s, ix, a) for s, ix, a in zip(splits, idx, sides)]
    tasks = []
    for key in y[0]:
        t = np.concatenate([part[key] for part in y])
        valid = t >= 0
        codes = np.unique(t[:n][valid[:n]])
        if len(codes):
            vals = torch.from_numpy((t[:, None] == codes).astype("float32"))
            tasks.append(("semantic", key, vals, torch.from_numpy(valid), (t, codes)))
    groups = {
        "validation": np.arange(n, n + b),
        "all": n + b + np.arange(config["probe_evaluation"]),
        "new": n + b + np.flatnonzero(np.load(root / f"evaluation_{k}_new.npy")[idx[2]]),
    }
    if k != "P":
        meta = [shape(k, s, ix) for s, ix in zip(splits, idx)]
        cut = meta[2]["clipped"][: config["probe_evaluation"]].astype(bool)
        groups["clipped"] = groups["all"][cut]
        groups["complete"] = groups["all"][~cut]
        num = torch.cat([a["num"] for a in sides])
        for j, key in enumerate(nums[k]):
            tasks.append(("semantic", key, num[:, j : j + 1], num[:, len(nums[k]) + j] == 0, None))
        geo = torch.cat([a["geo"] for a in sides])
        tasks.append(("geometry", "fourier", geo, torch.ones(len(geo), dtype=torch.bool), None))
        for key in ["size", "angle"] + (
            ["aspect", "perimeter", "compact"] if k == "B" else ["straight", "bend"]
        ):
            z = torch.from_numpy(np.concatenate([a[key] for a in meta])).float()[:, None]
            ok = z[:, 0].isfinite()
            if key == "angle":
                z = torch.cat([(2 * z.deg2rad()).cos(), (2 * z.deg2rad()).sin()], 1)
            tasks.append(("geometry", key, z, ok, None))
    else:
        groups["complete"] = groups["all"]
    return idx, tasks, groups


def ridge(x, y, ok, n, b):
    tr = ok[:n]
    va = ok[n : n + b]
    X = x[:n][tr]
    Y = y[:n][tr]
    mx = X.mean(0)
    sx = X.std(0, unbiased=False)
    sx[sx < 1e-7] = 1
    X = ((X - mx) / sx).double()
    my = Y.mean(0)
    gram = X.T @ X
    rhs = X.T @ (Y - my).double()
    I = torch.eye(len(gram), dtype=torch.double)
    alphas = (1, 100, 1000)
    weights = torch.stack([torch.linalg.solve(gram + r * I, rhs).float() for r in alphas])
    val = ((x[n : n + b][va] - mx) / sx) @ weights + my
    i = (val - y[n : n + b][va]).square().mean((1, 2)).argmin().item()
    return ((x[n:] - mx) / sx) @ weights[i] + my, alphas[i]


@torch.inference_mode()
def run(k, vs):
    idx, tasks, groups = panel_data(k)
    n, b = map(len, idx[:2])
    for v in vs:
        target = out / f"probe_{k}_{v}.csv"
        if target.exists():
            continue
        while v in runs and not (out / v / "done").exists():
            time.sleep(4)
        result = []
        alphas = []
        for ep in sorted(set(states(v).values())):
            t0 = time.time()
            zs = [features(v, ep, k, s, ix) for s, ix in zip(splits, idx)]
            for stage in zs[0]:
                x = torch.cat([a[stage] for a in zs])
                if v == "Raw":
                    x = x[:, x[:n].abs().sum(0) > 0]
                rec = {
                    g: {"model": v, "epoch": ep, "kind": k, "stage": stage, "group": g, "n": len(rows)}
                    for g, rows in groups.items()
                }
                for source, key, y, ok, cat in tasks:
                    if stage not in (source, "fused") or not ok[n : n + b].any():
                        continue
                    p, alpha = ridge(x, y, ok, n, b)
                    alphas.append(
                        {
                            "model": v,
                            "epoch": ep,
                            "kind": k,
                            "stage": stage,
                            "target": key,
                            "alpha": alpha,
                            "n": int(ok[:n].sum()),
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
                            rec[g][key + "_n"] = len(ix)
                            rec[g].update(metrics(key, y[ix], p[ix - n], None, None, m))
                for state, val in states(v).items():
                    if ep == val:
                        result.extend([dict(**row, state=state) for row in rec.values()])
            del zs
            print(k, v, ep, round(time.time() - t0, 2))
        pd.DataFrame(alphas).to_csv(out / f"alpha_{k}_{v}.csv", index=False)
        deltas(pd.DataFrame(result), ["model", "kind", "stage", "group"]).to_csv(target, index=False)


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2:] or trials)
