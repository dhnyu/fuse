"""Native decoder metrics. Evaluate each observation once, with overlap strata."""

import itertools
import sys

import numpy as np
import pandas as pd
import torch
from data import device, kinds, load, move, raw, root, take
from encoder import fields, load_entity_encoder
from objective import Decoder, phase_mask
from objective import config as cfg
from panel import metadata, splits
from torch.nn import functional as F

nums = {
    "B": ["building_observed_area_m2", "building_observed_gross_floor_area_m2"],
    "R": ["road_lanes"],
    "P": [],
}
dem = ["object_dem_mean_m", "object_dem_sd_m"]


def invert(x, key, m):
    stat = m["pre"]["fields"][key]
    v = x.double() * stat["scale"] + stat["mean"]
    return v.expm1() if key.startswith("building") else v


def restore(v, ep, dev):
    file = root / v / f"e{ep}.pt"
    net = load_entity_encoder(file, dev)
    dec = Decoder(net.cfg, net.meta)
    dec.load_state_dict(load(file)["decoder"])
    return net, dec.eval().to(dev)


def predict(k, a, net, d):
    i = "BRP".index(k)
    p = d(net.encode_type(k, a)["fused"], k)
    p["xy"] = p["xy"] * d.coords[i, 1] + d.coords[i, 0]
    p["bg"][:, :22] = p["bg"][:, :22].softmax(1)
    p["cat"] = torch.stack([v.argmax(1) for v in p["cat"]], 1)
    if k != "P":
        p["geo"][:, :128] *= d.scale[i]
        p["geo"][:, 128:] = F.normalize(p["geo"][:, 128:].reshape(-1, 2, 128), dim=1).flatten(1)
    return p


def geo_error(y, p):
    m, c, s = y.chunk(3, 1)
    a, b, d = p.chunk(3, 1)
    good = phase_mask(m, cfg["phase_threshold"])
    sim = c * b + s * d
    phase = ((sim.clamp(-1, 1).acos() * good).sum(1) / good.sum(1).clamp_min(1)).rad2deg()
    v = m.expm1()
    u = a.clamp_min(0).expm1()
    score = (v * u * sim).sum(1) / (v.norm(dim=1) * u.norm(dim=1)).clamp_min(1e-24)
    return {"mag_mse": (m - a).square().mean(1), "phase": phase, "fourier": score}


def errors(k, a, p, m):
    x, y = (p["xy"] - a["xy"]).abs().T
    out = {
        "x": x,
        "y": y,
        "dist": torch.hypot(x, y),
        "lc": (p["bg"][:, :22] - a["bg"][:, :22]).abs().sum(1) / 2,
        "support": (p["bg"][:, 22::3] - a["bg"][:, 22::3]).abs().mean(1),
    }
    for j, key in enumerate(fields[k]):
        out[key] = p["cat"][:, j]
    if k != "P":
        out.update(geo_error(a["geo"], p["geo"]))
    for key in nums[k] + dem:
        if key in dem:
            j = 23 + dem.index(key)
            t = "bg"
            valid = a[t][:, 25] > 0
        else:
            j = nums[k].index(key)
            t = "num"
            valid = a[t][:, j + len(nums[k])] == 0
        out[key] = invert(p[t][:, j], key, m)
        out[key + "_y"] = invert(a[t][:, j], key, m).masked_fill(~valid, torch.nan)
    return out


def classify(y, p, n):
    valid = y < n
    y = y[valid].astype(int)
    p = p[valid].astype(int)
    if not len(y):
        return [0, np.nan, np.nan]
    tp = np.bincount(y[y == p], minlength=n)
    support = np.bincount(y, minlength=n)
    freq = np.bincount(p, minlength=n)
    return [len(y), (y == p).mean(), (2 * tp / (support + freq).clip(1))[support > 0].mean()]


def reg(y, p):
    ok = np.isfinite(y)
    y = y[ok]
    p = p[ok]
    if not len(y):
        return np.nan, np.nan
    mse = np.mean((p - y) ** 2)
    return np.mean(abs(y - p)), 1 - mse / np.var(y) if np.var(y) > 0 else np.nan


def summarize(k, idx, a, out, m):
    r = {"n": len(out["x"][idx])}
    for key in ["x", "y", "dist", "lc", "support"] + ([] if k == "P" else ["phase", "fourier"]):
        r[key] = out[key][idx].mean()
    r.update(zip(["median", "p90", "p95"], np.quantile(out["dist"][idx], [0.5, 0.9, 0.95])))
    if k != "P":
        r["mag"] = np.sqrt(out["mag_mse"][idx].mean())
    for j, key in enumerate(fields[k]):
        vals = classify(a["cat"][:, j].numpy()[idx], out[key][idx], m["vocab"][key]["missing"])
        r.update(zip([key + s for s in ("_n", "_acc", "_f1")], vals))
    for key in nums[k] + dem:
        r[key + "_mae"], r[key + "_r2"] = reg(out[key + "_y"][idx], out[key][idx])
    return r


@torch.inference_mode()
def evaluate(v, dev):
    records = []
    strata = []
    for ep in (0, load(root / v / "encoder.pt")["epoch"]):
        e, d = restore(v, ep, dev)
        for split in splits:
            for k in kinds:
                a = raw(split, k)
                n = len(a["cat"])
                out = {}
                for j in range(0, n, 16384):
                    idx = slice(j, j + 16384)
                    b = move(take(a, idx), dev)
                    x = errors(k, b, predict(k, b, e, d), e.meta)
                    for key, t in x.items():
                        if key not in out:
                            out[key] = np.empty(n, dtype=t.cpu().numpy().dtype)
                        out[key][idx] = t.cpu().numpy()
                base = {"model": v, "epoch": ep, "split": split, "kind": k}
                masks = {"all": slice(None)}
                if split != "training":
                    masks["new"] = np.load(root / f"{split}_{k}_new.npy")
                    masks["separate"] = np.load(root / f"{split}_independent.npy")[a["scene"].numpy()]
                for label, mask in masks.items():
                    if label != "all" and not mask.any():
                        continue
                    records.append(dict(**base, group=label, **summarize(k, mask, a, out, e.meta)))
                print(base, records[-1]["dist"])
                if split == "evaluation" and k != "P":
                    meta = metadata(split, k)
                    for name, bounds in [
                        ("size", [0, 50, 150, 500, np.inf]),
                        ("angle", range(0, 181, 30)),
                    ]:
                        for lo, hi in itertools.pairwise(bounds):
                            ok = (meta[name] >= lo) & (meta[name] < hi)
                            strata.append(
                                dict(
                                    **base,
                                    by=name,
                                    lower=lo,
                                    n=ok.sum(),
                                    phase=out["phase"][ok].mean(),
                                    fourier=out["fourier"][ok].mean(),
                                    mag=np.sqrt(out["mag_mse"][ok].mean()),
                                )
                            )
    pd.DataFrame(records).to_csv(root / v / "native.csv", index=False)
    pd.DataFrame(strata).to_csv(root / v / "strata.csv", index=False)


if __name__ == "__main__":
    lock, dev = device(int(sys.argv[1]))
    for v in sys.argv[2:]:
        evaluate(v, dev)
