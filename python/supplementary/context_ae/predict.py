"""Streaming native evaluation, fixed source-unique galleries and layer snapshots."""

import sys
import time

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F
from batches import Data, config, meta, widths
from data import device
from inputs import array, fields, mask
from links import base
from native import scores
from runtime import load_model, positions, samples, states


def predicted(net, c, ids, y, lane):
    result = []
    for k, q in enumerate(ids):
        columns = []
        for l, z in enumerate(net.decode(c[q], k)):
            if k == 1 and l == 2:
                columns.append(z[:, 0])
            else:
                labels = y[q, l]
                columns.extend(
                    [
                        z.argmax(1),
                        F.cross_entropy(z, labels, ignore_index=-1, reduction="none"),
                        (z.topk(min(z.shape[1], 5), 1).indices == labels[:, None]).any(
                            1
                        ),
                    ]
                )
        result.append(torch.stack(columns, 1))
    return result


def pathcode(v, ws):
    z = np.zeros(len(v), np.int64)
    for i, n in enumerate(ws):
        z = z * (n + 1) + v[:, i].astype(np.int64) + 1
    return z


def measures(y, p, ce, top, count):
    ok = y >= 0
    y, p = y[ok], p[ok]
    f = scores(y, p, count)
    if len(y):
        _a, b = np.unique(y, return_inverse=True)
        f.update(
            balanced=(np.bincount(b, weights=y == p) / np.bincount(b)).mean(),
            ce=ce[ok].mean(),
            top5=top[ok].mean(),
        )
    return f


def metrics(split, idx, preds, groups):
    y = array(split, "y")
    lane = array(split, "lane")
    out = []
    for k, (ii, pred) in enumerate(zip(idx, preds)):
        vals = y[ii]
        for l, name in enumerate(fields[k]):
            if name == "lanes":
                z = lane[ii]
                v = pred[:, 6]
                for group, filt in groups.items():
                    good = filt[ii] & np.isfinite(z)
                    a, b = z[good], v[good]
                    if len(a):
                        out.append(
                            {
                                "group": group,
                                "target": name,
                                "n": len(a),
                                "mae": np.abs(a - b).mean() * meta["lanes"]["scale"],
                                "r2": 1
                                - ((a - b) ** 2).sum() / ((a - a.mean()) ** 2).sum()
                                if a.std()
                                else np.nan,
                            }
                        )
                continue
            guess, ce, top = pred[:, l * 3 : l * 3 + 3].T
            freq = frequencies[k, l]
            for group, filt in groups.items():
                ok = filt[ii]
                if ok.any():
                    out.append(
                        dict(
                            group=group,
                            target=name,
                            **measures(
                                vals[ok, l],
                                guess[ok].astype(int),
                                ce[ok],
                                top[ok],
                                freq,
                            ),
                        )
                    )
        if k == 2:
            known = vals >= 0
            ycode = pathcode(vals, widths[2])
            pcode = pathcode(np.where(known, pred[:, ::3], -1), widths[2])
            for group, filt in groups.items():
                ok = filt[ii] & known.any(1)
                if ok.any():
                    codes, inv = np.unique(
                        np.r_[ycode[ok], pcode[ok]], return_inverse=True
                    )
                    left, right = np.split(inv, 2)
                    f = scores(
                        left,
                        right,
                        pd.Series(pathcounts).reindex(codes, fill_value=0).values,
                    )
                    out.append(dict(group=group, target="path", **f))
    return out


def init_freq():
    global frequencies, pathcounts
    y = array("training", "y")
    t = array("training", "t")
    frequencies = {}
    for k in range(3):
        vals = y[t == k]
        for l, n in enumerate(widths[k]):
            v = vals[:, l]
            frequencies[k, l] = np.bincount(v[v >= 0], minlength=n)
    pathcounts = pd.Series(pathcode(y[t == 2], widths[2])).value_counts()


def groups(split):
    n = len(array(split, "t"))
    out = {"all": np.ones(n, bool)}
    if split in ["validation", "evaluation"]:
        out["new"] = array(split, "new")
        ids = array(split, "groups")
        out["coincident"] = np.bincount(ids)[ids] > 1
        out["single"] = ~out["coincident"]
        out["indoor"] = array(split, "host") >= 0
    return out


def prior(split):
    idx = []
    pred = []
    for k in range(3):
        q = np.where(mask(split) & (array(split, "t") == k))[0]
        y = array(split, "y")[q]
        cols = []
        for l, n in enumerate(widths[k]):
            if k == 1 and l == 2:
                cols.append(np.full(len(q), np.nanmedian(array("training", "lane"))))
                continue
            p = frequencies[k, l]
            cols.extend(
                [
                    np.full(len(q), p.argmax()),
                    -np.log((p + 0.5) / (p.sum() + 0.5 * n))[y[:, l]],
                    np.isin(y[:, l], np.argsort(-p, kind="stable")[:5]),
                ]
            )
        idx.append(q)
        pred.append(np.column_stack(cols))
    return metrics(split, idx, pred, groups(split))


def artifacts(name):
    return base / name / "inference"


def panel_file(name, ep, split):
    return artifacts(name) / f"{ep}-{split}.npy"


@torch.inference_mode()
def evaluate(names, dev, split):
    names = [
        name for name in names if not (artifacts(name) / (split + ".done")).exists()
    ]
    if not names:
        return
    cfg = config(names[0])
    graph = cfg["graph"]
    pre = cfg["pre"]
    panel = positions(split) if split != "west" else None
    ms = mask(split)
    models = {}
    for name in names:
        assert (config(name)["graph"], config(name)["pre"]) == (graph, pre)
        artifacts(name).mkdir(exist_ok=True)
        for ep in sorted(set(states(name).values())):
            models[name, ep] = load_model(name, "e" + str(ep), dev)
    timings = {k: 0.0 for k in models}
    preds = {k: [[] for _ in range(3)] for k in models}
    panels = {}
    diag = []
    for start, end in samples(split, 115000):
        d = Data(split, graph, dev, pre, start, end)
        a, b = d.a, d.b
        m = torch.from_numpy(ms[a:b]).to(dev)
        ids = d.targets(m)
        if panel is not None:
            sl = np.where((panel >= a) & (panel < b))[0]
            pp = torch.from_numpy(panel[sl] - a).to(dev)
        if split in ["evaluation", "validation"]:
            ii, jj = d.i, d.j
            count = torch.bincount(ii, minlength=len(d.h))
            pairs = torch.arange(len(d.h), device=dev)
            size = torch.tensor(np.repeat(np.diff(d.ptr), np.diff(d.ptr)), device=dev)
            low = torch.tensor(np.repeat(d.ptr[:-1], np.diff(d.ptr)), device=dev)
            peer = low + (pairs - low + size // 2) % size
            keys = ii * len(pairs) + jj
            pair = pairs * len(pairs) + peer
            ok = pairs != peer
            if len(keys):
                ok &= (
                    keys[torch.searchsorted(keys, pair).clamp_max(len(keys) - 1)]
                    != pair
                )
        for tag, net in models.items():
            name, ep = tag
            for masked in [True, False] if panel is not None else [True]:
                arg = d.args(m if masked else torch.zeros_like(m), 0, end - start)
                if dev.type == "cuda":
                    torch.cuda.synchronize()
                then = time.perf_counter()
                zs, ws = net.encoder(*arg)
                if dev.type == "cuda":
                    torch.cuda.synchronize()
                if masked:
                    timings[tag] += time.perf_counter() - then
                    if split != "training":
                        pred = predicted(net, zs[-1], ids, d.labels, d.lane)
                        for k, x in enumerate(pred):
                            preds[tag][k].append(x.cpu().numpy())
                if panel is not None:
                    if tag not in panels:
                        panels[tag] = np.empty((2, len(zs), len(panel), 32), np.float32)
                    panels[tag][int(masked)][:, sl] = (
                        torch.stack([z[pp] for z in zs]).cpu().numpy()
                    )
                if not masked and split in ["evaluation", "validation"]:
                    for l, z in enumerate(zs):
                        val = F.normalize(z)
                        row = {
                            "name": name,
                            "ep": ep,
                            "layer": l + 1,
                            "chunk": start,
                            "n": len(z),
                            "edges": len(ii),
                            "eligible": int(ok.sum()),
                            "neighbor": (val[ii] * val[jj]).sum(1).mean().item(),
                            "nonneighbor": (val[ok] * val[peer[ok]])
                            .sum(1)
                            .mean()
                            .item(),
                        }
                        if l:
                            row["change"] = (
                                1 - F.cosine_similarity(z, zs[l - 1]).mean().item()
                            )
                        if ws:
                            w = ws[l]
                            use = count >= 2
                            mx = w.new_zeros(len(z), 4).index_reduce_(0, ii, w, "amax")
                            ent = w.new_zeros(len(z), 4).index_add_(
                                0, ii, -w * w.clamp_min(1e-30).log()
                            )
                            row.update(
                                peak=mx[use].mean().item(),
                                entropy=(ent[use] / count[use, None].log())
                                .mean()
                                .item(),
                                multi=int(use.sum()),
                            )
                        diag.append(row)
        if start % 20 == 0:
            print("chunk", split, start, names[0])
    for tag, net in models.items():
        name, ep = tag
        if panel is not None:
            np.save(panel_file(name, ep, split), panels.pop(tag))
        data = artifacts(name)
        if split != "training":
            parts = [np.concatenate(v) for v in preds.pop(tag)]
            # Store compact predictions for independent CPU scoring.
            np.savez(data / f"{ep}-{split}-pred.npz", *parts)
        pd.DataFrame([r for r in diag if r["name"] == name and r["ep"] == ep]).to_csv(
            data / f"{ep}-{split}-diag.csv", index=False
        )
        (data / f"{ep}-{split}-time").write_text(str(timings[tag]))
        print("inferred", split, name, ep, timings[tag])
    for name in names:
        (artifacts(name) / (split + ".done")).touch()


def score(name, split):
    data = artifacts(name)
    if (data / (split + "-scores.csv")).exists():
        return
    if not (data / (split + ".done")).exists():
        return
    ms = mask(split)
    target = [np.where(ms & (array(split, "t") == k))[0] for k in range(3)]
    gs = groups(split)
    rows = []
    for ep in sorted(set(states(name).values())):
        with np.load(data / f"{ep}-{split}-pred.npz") as file:
            out = metrics(split, target, [file[k] for k in file.files], gs)
        for state, v in states(name).items():
            if v == ep:
                rows.extend(
                    dict(name=name, split=split, state=state, ep=ep, **row)
                    for row in out
                )
    pd.DataFrame(rows).to_csv(data / (split + "-scores.csv"), index=False)


if __name__ == "__main__":
    if sys.argv[1] == "score":
        init_freq()
        for s in ["validation", "evaluation"]:
            pd.DataFrame(prior(s)).to_csv(base / (s + "-prior.csv"), index=False)
        for v in sys.argv[2:]:
            for s in ["validation", "evaluation", "west"]:
                score(v, s)
    else:
        if sys.argv[1] == "cpu":
            dev = torch.device("cpu")
        else:
            lock, dev = device(int(sys.argv[1]))
        evaluate(sys.argv[3:], dev, sys.argv[2])
