"""Same full observation counts as 1.1-B, with separate branch checkpoints."""

import sys
import time

import numpy as np
import pandas as pd
import torch
from common_dims import categorical, deltas, inputs, source_rows
from data import device, kinds, move, raw, take
from independent import restore as read_net
from native import class_rows, decode, decode_labels, summarize
from panel import metadata, splits
from stages import root as out
from stages import states


@torch.inference_mode()
def compute(v, ep, dev, split, k):
    e, d = read_net(v, ep, dev)
    a = raw(split, k)
    simple = k == "P" and v.startswith("E8")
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
