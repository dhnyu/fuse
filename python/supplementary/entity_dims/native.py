"""Physical-unit checks for the co-trained reconstruction heads."""

import sys
import time

import numpy as np
import pandas as pd
import torch
from common_dims import (
    categorical,
    deltas,
    freq,
    inputs,
    m,
    official,
    old,
    poi,
    read_net,
    source_rows,
    states,
)
from data import device, kinds, move, raw, take
from dimensions import out
from encoder import fields
from evaluate import geo_error, invert, nums, reg
from objective import phase_mask
from panel import metadata, splits
from taxonomy import paths
from torch.nn import functional as F


def scores(y, p, f):
    valid = y >= 0
    y = y[valid].astype(int)
    p = p[valid].astype(int)
    n = max(len(f), int(max(p.max(initial=0), y.max(initial=0))) + 1)
    support = np.bincount(y, minlength=n)
    pred = np.bincount(p, minlength=n)
    hit = np.bincount(y[y == p], minlength=n)
    f = np.pad(f, (0, n - len(f)))

    def group(ok):
        ok = ok & (support > 0)
        den = support[ok].sum()
        return (
            int(den),
            hit[ok].sum() / den if den else np.nan,
            (2 * hit[ok] / (support[ok] + pred[ok])).mean() if den else np.nan,
        )

    return {
        prefix + metric: value
        for prefix, ok in [
            ("", support > 0),
            ("rare_", (f > 0) & (f < 10)),
            ("common_", f >= 10),
            ("unknown_", f == 0),
        ]
        for metric, value in zip(["n", "acc", "f1"], group(ok))
    }


def class_rows(k, gt, pred, mask, info):
    for key, y in gt.items():
        if key not in pred:
            continue
        yield dict(**info, key=key, **scores(y[mask], pred[key][mask], freq(k)[key]))


def decode(k, b, e, d):
    p = d(e.encode_type(k, b)["fused"], k)
    classes = torch.stack([v.argmax(1) for v in p["cat"]], 1)
    if k == "P":
        return classes, {}, {}
    v = p["geo"]
    v[:, :128] *= d.scale["BR".index(k)]
    v[:, 128:] = F.normalize(v[:, 128:].reshape(-1, 2, 128), dim=1).flatten(1)
    y = b["geo"]
    z = geo_error(y, v)
    mag, c, s = y.chunk(3, 1)
    a, u, w = v.chunk(3, 1)
    mask = phase_mask(mag, 0.05)
    fr = {
        "mag": (mag - a).square().sum(0),
        "phase": (((u * c + w * s).clamp(-1, 1).acos().rad2deg()) * mask).sum(0),
        "n": mask.sum(0),
    }
    for j, key in enumerate(nums[k]):
        z[key] = invert(p["num"][:, j], key, m)
        z[key + "_y"] = invert(b["num"][:, j], key, m).masked_fill(
            b["num"][:, j + len(nums[k])] > 0, torch.nan
        )
    return classes, z, fr


def summarize(z, ix):
    r = {
        "mag": np.sqrt(z["mag_mse"][ix].mean()),
        "phase": z["phase"][ix].mean(),
        "fourier": z["fourier"][ix].mean(),
    }
    for key in z:
        if key.endswith("_y"):
            name = key[:-2]
            r[name + "_mae"], r[name + "_r2"] = reg(z[key][ix], z[name][ix])
    return r


def decode_labels(k, v, t):
    if k != "P":
        return dict(zip(fields[k], t.T))
    pred = {}
    for j, y in enumerate(t.T):
        key = f"L{j + 1}"
        if v in old:
            # A legacy code prefix cannot disambiguate two different official labels.
            lut = {}
            seen = set()
            for path_i, pathval in enumerate(paths):
                if len(pathval) <= j:
                    continue
                code = "/".join(c for c, _ in pathval[: j + 1])
                val = official()[key][path_i]
                if code in lut and lut[code] != val:
                    seen.add(code)
                lut[code] = val
            vocab = m["vocab"][fields["P"][j]]["keys"]
            pred[key] = np.array(
                [len(paths) if code in seen else lut.get(code, len(paths)) for code in vocab]
            )[y]
        else:
            d = poi(t.shape[1])
            reverse = np.full(int(d.unk[j]), -1, int)
            ok = d.ids[:, j] >= 0
            reverse[d.ids[ok, j]] = d.official[ok, j]
            assert (reverse >= 0).all()
            pred[key] = reverse[y]
    return pred


@torch.inference_mode()
def compute(v, ep, dev, split, k):
    e, d = read_net(v, ep, dev)
    a = raw(split, k)
    simple = k == "P" and v.startswith("E7")
    if simple:
        ix, inv = np.unique(source_rows(split), return_index=True, return_inverse=True)[1:]
    else:
        ix = slice(None)
    b = inputs(v, e, k, split, ix, a)
    size = len(b["cat"])
    result = []
    z = {}
    fr = {}
    for j in range(0, size, 16384):
        sl = slice(j, j + 16384)
        batch = move(take(b, sl), dev)
        classes, errors, frq = decode(k, batch, e, d)
        result.append(classes.cpu().numpy().astype("int16"))
        for key, x in errors.items():
            val = x.cpu().numpy()
            if key not in z:
                z[key] = np.empty(size, dtype=val.dtype)
            z[key][sl] = val
        for key, x in frq.items():
            fr[key] = fr.get(key, 0) + x.double()
    pred = np.vstack(result)
    if simple:
        pred = pred[inv]
    pred = decode_labels(k, v, pred)
    y = categorical(k, split, slice(None), a)
    return pred, y, z, fr


def evaluate(v, dev):
    tables = {name: [] for name in ["native", "classes", "frequency", "strata"]}
    for split in splits:
        for k in kinds:
            n = len(raw(split, k)["cat"])
            if k != "P" and split == "evaluation":
                meta = metadata(split, k)
                bins = {}
                for key, bounds in [("size", [50, 150, 500]), ("points", [6, 12, 24])]:
                    cat = np.digitize(meta[key], bounds)
                    for j, lo in enumerate([0] + bounds):
                        bins[key, lo] = cat == j
            for ep in set(states(v).values()):
                t = time.time()
                pred, gt, z, fr = compute(v, ep, dev, split, k)
                for state, epoch in states(v).items():
                    if ep != epoch:
                        continue
                    info = {"model": v, "state": state, "epoch": ep, "split": split, "kind": k}
                    r = dict(**info, n=n)
                    tables["classes"].extend(class_rows(k, gt, pred, slice(None), info))
                    if k != "P":
                        r.update(summarize(z, slice(None)))
                        f = {key: x.cpu().numpy() for key, x in fr.items()}
                        for j in range(128):
                            tables["frequency"].append(
                                dict(
                                    **info,
                                    index=j,
                                    mag=np.sqrt(f["mag"][j] / n),
                                    phase=f["phase"][j] / max(1, f["n"][j]),
                                    n=f["n"][j],
                                )
                            )
                        if split == "evaluation":
                            for (key, lo), mask in bins.items():
                                if mask.any():
                                    tables["strata"].append(
                                        dict(
                                            **info,
                                            variable=key,
                                            lower=lo,
                                            n=mask.sum(),
                                            **summarize(z, mask),
                                        )
                                    )
                    else:
                        ok = np.ones(n, bool)
                        for j in range(1, 7):
                            key = "L" + str(j)
                            if key not in pred:
                                break
                            ok &= (gt[key] < 0) | (gt[key] == pred[key])
                            if j == 5:
                                r["path5"] = ok.mean()
                            if j == 6:
                                r["path6"] = ok.mean()
                        long = gt["L6"] >= 0
                        r["deep5"] = np.logical_and.reduce(
                            [gt[f"L{j}"][long] == pred[f"L{j}"][long] for j in range(1, 6)]
                        ).mean()
                    tables["native"].append(r)
                print(v, split, k, ep, round(time.time() - t, 2))
    for name, keys in [
        ("native", []),
        ("frequency", ["index"]),
        ("classes", ["key"]),
        ("strata", ["variable", "lower"]),
    ]:
        df = deltas(pd.DataFrame(tables[name]), ["model", "split", "kind"] + keys)
        df.to_csv(out / f"{name}_{v}.csv", index=False)


if __name__ == "__main__":
    dev = "cpu"
    if sys.argv[1] != "cpu":
        lock, dev = device(int(sys.argv[1]))
    for v in sys.argv[2:]:
        evaluate(v, dev)
