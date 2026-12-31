"""Fixed evaluation panel perturbations and paired, leave-one-out diagnostics."""

import json
from multiprocessing import get_context

import numpy as np
import pandas as pd
import torch
from batches import Data, config, key
from inputs import array, mask
from links import base
from predict import artifacts, groups, init_freq, metrics, predicted, prior
from runtime import forward, groupmask, load_model
from scipy.sparse import csr_matrix
from search_context import labels, order, unit
from torch.nn import functional as F

s = "evaluation"


def tie(d, z, tag):
    t = d.t.numpy()
    rows = []

    def hist(g):
        end = array(s, str(g) + "ptr")[d.end]
        x, y = [array(s, str(g) + k)[:end] for k in ["x", "y"]]
        mat = csr_matrix((np.ones(end), (x, y)), shape=(len(t), len(t)))
        sem = csr_matrix(
            (np.ones(end), (x, semantic[y])), shape=(len(t), semantic.max() + 1)
        )
        return mat, sem.multiply(1 / np.maximum(1, np.asarray(mat.sum(axis=1))))

    a, b = hist(7)
    c, e = hist(tag)
    diff = (a != c).getnnz(axis=1) > 0
    tv = 0.5 * np.asarray(abs(b - e).sum(axis=1)).ravel()
    for k in range(3):
        sel = t == k
        old, new = [unit(v[sel].astype(float)) for v in [ref, z]]
        cos = (old * new).sum(1)
        rows0 = np.where(sel)[0]
        sid = np.searchsorted(d.ptr, rows0, "right") - 1
        for group, test in [("all", np.ones(len(cos), bool)), ("changed", diff[sel])]:
            if not test.any():
                continue
            q = np.where(test)[0][:512]
            overlap = []
            for j in q:
                x, y = [
                    order(np.round(u @ u[j], 7), sid != sid[j], 10) for u in [old, new]
                ]
                overlap.append(len(np.intersect1d(x, y)) / 10)
            rows.append(
                {
                    "seed": tag,
                    "kind": "BRP"[k],
                    "group": group,
                    "n": test.sum(),
                    "changed": diff[sel][test].mean(),
                    "tv": tv[sel][test].mean(),
                    "cos": cos[test].mean(),
                    "top10": np.mean(overlap),
                }
            )
    return rows


@torch.inference_mode()
def run(name):
    global ref, semantic
    g = config(name)["graph"]
    d = Data(s, g, "cpu", True, 0, 160)
    net = load_model(name)
    mask1 = d.masks()
    ids = d.targets(mask1)
    groups0 = groups(s)
    groups0["outdoor"] = ~groups0["indoor"]
    host = array(s, "host")
    groups0["sharedhost"] = (host >= 0) & (
        np.bincount(host[host >= 0], minlength=len(host))[host] > 1
    )
    results = []
    changes = []

    def record(mode, c, idx):
        pred = predicted(net, c, idx, d.labels, d.lane)
        for row in metrics(
            s, [q.numpy() for q in idx], [v.numpy() for v in pred], groups0
        ):
            results.append(dict(name=name, mode=mode, **row))

    baseZ = forward(net, d, mask1)[0]
    record("M1", baseZ[-1], ids)
    for mode in ["M2", "M3", "geo", "sem", "flags", "dist", "rotate", "rewire", "none"]:
        m = mask1
        if mode.startswith("M"):
            m = torch.from_numpy(groupmask(s, mode, mask(s))[: d.b])
        z = forward(net, d, m, mode)[0]
        record(mode, z[-1], ids)
        for layer, (a, b) in enumerate(zip(z, baseZ), 1):
            for i, q in enumerate(ids):
                changes.append(
                    {
                        "name": name,
                        "mode": mode,
                        "layer": layer,
                        "kind": "BRP"[i],
                        "cos": F.cosine_similarity(a[q], b[q]).mean().item(),
                        "L2": (a[q] - b[q]).norm(dim=1).mean().item(),
                    }
                )
    z = forward(net, d, torch.zeros_like(mask1))[0][-1]
    ref = z.numpy()
    rows = []
    for k in range(3):
        # One target per scene, no inter-scene edges.
        m = torch.zeros_like(mask1)
        for a, b in zip(d.ptr, d.ptr[1:]):
            q = ids[k][(ids[k] >= a) & (ids[k] < b)]
            if len(q):
                m[q[0]] = True
        ii = d.targets(m)
        ix = ii[k]
        if not len(ix):
            continue
        loo = forward(net, d, m)[0][-1]
        # Isolate the contribution of self semantics without changing the mask flag.
        old = d.h
        d.h = old.clone()
        d.h[m, 64:] = 0
        alt = forward(net, d, torch.zeros_like(m))[0][-1]
        d.h = old
        rows.append(
            {
                "name": name,
                "kind": "BRP"[k],
                "n": len(ix),
                "loo": F.cosine_similarity(loo[ix], z[ix]).mean().item(),
                "no_self": F.cosine_similarity(alt[ix], z[ix]).mean().item(),
            }
        )
        for mode, view in [("LOO", loo), ("unmasked", z), ("pairedM1", baseZ[-1])]:
            record(mode, view, ii)
    if g == 7 and name.startswith(choice["arch"] + "_"):
        semantic = labels(s)[: d.b] + 1
        ties = []
        for tag in [101, 202]:
            d.setgraph(tag)
            record(str(tag), forward(net, d, mask1)[0][-1], ids)
            ties += tie(d, forward(net, d, torch.zeros_like(mask1))[0][-1].numpy(), tag)
        pd.DataFrame(ties).to_csv(base / "ties.csv", index=False)
    for file, records in [
        ("loo", rows),
        ("changes", changes),
        ("intervention", results),
    ]:
        pd.DataFrame(records).to_csv(artifacts(name) / (file + ".csv"), index=False)
    print(name, flush=True)


if __name__ == "__main__":
    choice = json.loads((base / "choice.json").read_text())
    init_freq()
    names = list(
        dict.fromkeys(
            [key(a) for a in ["C0", "C1b", "C3", choice["arch"]]]
            + [key(choice["arch"], choice["graph"])]
        )
    )
    with get_context("fork").Pool(len(names)) as pool:
        pool.map(run, names)
    for split in ["validation", "evaluation"]:
        pd.DataFrame(prior(split)).to_csv(base / (split + "-prior.csv"), index=False)
