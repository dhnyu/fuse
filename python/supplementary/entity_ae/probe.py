"""Matched frozen readouts. Validation selects ridge strength separately per target."""

import json
import sys

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F
from data import device, kinds, load, move, raw, root, take
from encoder import fields, position
from evaluate import classify, dem, geo_error, invert, nums, reg
from objective import config as cfg
from panel import indices, legacy, metadata, modern, path, splits

models = ["Raw"] + legacy + [m for v in modern for m in (v + "-0", v)]


def raw_features(a, k, m):
    enc = {
        "position": position(a["xy"], torch.tensor(m["wave"], device=a["xy"].device)),
        "environment": a["bg"],
    }
    codes = [
        F.one_hot(a["cat"][:, j], m["vocab"][key]["size"]).float() for j, key in enumerate(fields[k])
    ]
    if k != "P":
        enc["geometry"] = a["geo"]
        codes.append(a["num"])
    enc["semantic"] = torch.cat(codes, 1)
    enc["fused"] = torch.cat(list(enc.values()), 1)
    return enc


def sample_data(k):
    rows = []
    geo = []
    novel = None
    for split in splits:
        idx = indices(split, k)["ix"]
        rows.append(move(take(raw(split, k), idx), "cpu"))
        if k != "P":
            geo.append(metadata(split, k)[idx])
        if split == "evaluation":
            novel = np.load(root / f"{split}_{k}_new.npy")[idx]
    return {q: torch.cat([r[q] for r in rows]) for q in rows[0]}, geo, novel


def targets(k, a, stats, m):
    for j, key in enumerate(fields[k]):
        y = a["cat"][:, j]
        n = m["vocab"][key]["missing"]
        valid = y < n
        if valid.any():
            # Drop unused output columns while retaining the original label IDs.
            codes = torch.unique(y[: cfg["probe_train"]])
            codes = codes[codes < n]
            if len(codes):
                yield "semantic", key, (y[:, None] == codes).float(), valid, (y, codes, n)
    for j, key in enumerate(nums[k]):
        yield "semantic", key, a["num"][:, j : j + 1], a["num"][:, len(nums[k]) + j] == 0, None
    yield "position", "xy", a["xy"], None, None
    yield "environment", "lc", a["bg"][:, :22], a["bg"][:, 22] > 0, None
    for j, key in enumerate(dem):
        yield "environment", key, a["bg"][:, 23 + j : 24 + j], a["bg"][:, 25] > 0, None
    yield "environment", "support", a["bg"][:, 22::3], None, None
    if k != "P":
        yield "geometry", "fourier", a["geo"], None, None
        for key in (
            ["size", "perimeter", "aspect", "compact", "angle"] if k == "B" else ["size", "angle"]
        ):
            z = torch.tensor(np.concatenate([v[key] for v in stats]), device=a["xy"].device).float()[
                :, None
            ]
            ok = z[:, 0].isfinite()
            if key == "angle":
                z = torch.cat([(2 * z.deg2rad()).cos(), (2 * z.deg2rad()).sin()], 1)
            yield "geometry", key, z, ok, None


def fit(x, y, ok):
    n = cfg["probe_train"]
    end = n + cfg["probe_validation"]
    tr = ok[:n]
    val = ok[n:end]
    X = x[:n][tr]
    Y = y[:n][tr]
    mx = X.mean(0)
    sx = X.std(0, unbiased=False)
    sx[sx < 1e-7] = 1
    X = (X - mx) / sx
    my = Y.mean(0)
    A = X.double().T @ X.double()
    B = X.double().T @ (Y - my).double()
    I = torch.eye(len(A), device=x.device, dtype=A.dtype)
    weights = torch.stack([torch.linalg.solve(A + r * I, B).float() for r in [1, 100, 1000]])
    pred = ((x[n:end][val] - mx) / sx) @ weights + my
    err = (pred - y[n:end][val]).square().mean((1, 2))
    i = err.argmin().item()
    return ((x[end:] - mx) / sx) @ weights[i] + my, [1, 100, 1000][i]


def metrics(key, y, p, cat, idx, m):
    if cat is not None:
        labels, codes, n = cat
        values = classify(labels[idx].cpu().numpy(), codes[p.argmax(1)].cpu().numpy(), n)
        return {key + "_acc": values[1], key + "_f1": values[2]}
    if key == "fourier":
        pred = torch.cat([p[:, :128], F.normalize(p[:, 128:].reshape(-1, 2, 128), dim=1).flatten(1)], 1)
        out = geo_error(y, pred)
        return {
            "mag": out["mag_mse"].mean().sqrt().item(),
            "phase": out["phase"].mean().item(),
            "fourier": out["fourier"].mean().item(),
        }
    if key == "xy":
        return {"dist": (y - p).norm(dim=1).mean().item()}
    if key == "angle":
        return {"angle": F.cosine_similarity(p, y).clamp(-1, 1).acos().rad2deg().mean().item() / 2}
    if key == "lc":
        z = p.clamp_min(0)
        s = z.sum(1, keepdim=True)
        return {"lc": (y - torch.where(s > 0, z / s, 1 / 22)).abs().sum(1).mean().item() / 2}
    if key == "support":
        return {"support": (p - y).abs().mean().item()}
    if key in dem or key in [col for cols in nums.values() for col in cols]:
        y, p = invert(y, key, m), invert(p, key, m)
    mae, r2 = reg(y.cpu().numpy(), p.cpu().numpy())
    return {key + "_mae": mae, key + "_r2": r2}


def probe(k, dev):
    m = json.loads((root / "preprocessing.json").read_text())
    m["wave"] = torch.logspace(1, 3, 16).tolist()
    a, stats, novel = sample_data(k)
    a = move(a, dev)
    end = cfg["probe_train"] + cfg["probe_validation"]
    tasks = list(targets(k, a, stats, m))
    records = []
    params = []
    for model in models:
        print(k, model)
        if model == "Raw":
            features = raw_features(a, k, m)
        else:
            allx = [load(path(model, s, k)) for s in splits]
            features = {q: torch.cat([x[q] for x in allx]).to(dev) for q in allx[0]}
        for stage, x in features.items():
            rows = {q: {"model": model, "kind": k, "stage": stage, "group": q} for q in ["all", "new"]}
            for source, key, y, ok, cat in tasks:
                if stage not in (source, "fused", "context"):
                    continue
                if ok is None:
                    ok = torch.ones(len(y), device=dev, dtype=torch.bool)
                if not ok[: cfg["probe_train"]].any() or not ok[cfg["probe_train"] : end].any():
                    continue
                p, alpha = fit(x, y, ok)
                params.append({"model": model, "stage": stage, "kind": k, "key": key, "alpha": alpha})
                for group, mask in [
                    ("all", np.arange(len(novel)) < cfg["probe_evaluation"]),
                    ("new", novel),
                ]:
                    pick = ok[end:] & torch.as_tensor(mask, device=dev)
                    if pick.any():
                        ix = torch.where(pick)[0] + end
                        rows[group][key + "_n"] = len(ix)
                        rows[group].update(metrics(key, y[ix], p[pick], cat, ix, m))
            records.extend(rows.values())
        del features
        pd.DataFrame(records).to_csv(root / f"probe_{k}.csv", index=False)
        pd.DataFrame(params).to_csv(root / f"alpha_{k}.csv", index=False)


if __name__ == "__main__":
    lock, dev = device(int(sys.argv[1]))
    for k in sys.argv[2:] or kinds:
        probe(k, dev)
