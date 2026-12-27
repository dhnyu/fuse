import json
import sys
import time

import numpy as np
import torch
from audit import unit as l2
from compare import coords
from learn import seeds
from scene import U, mix, unit
from scipy.spatial.distance import cdist
from train_gs import jobs

cpnames = ["init", "best", "semantic", "final"]
selected = U / "selected"


def epochs(d):
    m = json.load(open(d / "done"))
    return [0, m["best"], m["semantic"], 200]


def vector(d, e):
    p = d / f"full{e}.npy"
    return np.load(p if p.exists() else d / f"z{e}.npy", mmap_mode="r")


def both(z):
    x = unit(torch.as_tensor(np.array(z, dtype=np.float64)))
    scores = x @ x.T
    scores.fill_diagonal_(-torch.inf)
    r = []
    for j in range(2):
        if j:
            scores.masked_fill_(near, -torch.inf)
        v, i = scores.topk(11)
        tie = (v[:, 1:] == v[:, :-1]).any(1)
        if tie.any():
            i[tie] = scores[tie].argsort(dim=1, descending=True, stable=True)[:, :11]
        r.append(i[:, :10].numpy().astype("i"))
    return np.stack(r)


def process(d):
    nns = []
    scores = []
    for e in range(201):
        q = np.load(d / f"r{e}.npz")
        nns.append(q["id"])
        scores.append(q["score"])
    nns = np.stack(nns)
    assert not near.numpy()[np.arange(9000)[:, None], nns].any()
    np.save(d / "ids.npy", nns)
    np.save(d / "cos.npy", scores)
    for c, e in [*zip(cpnames, epochs(d)), ("verify", 37)]:
        nm = d.name + "_" + c
        z = vector(d, e)
        r = both(z)
        diff = (r[1, :, :5] != nns[e]).any(1)
        # Preserve the GPU ordering within exact-score ties, including empty scenes.
        if diff.any():
            a = l2(z[diff].astype(float))
            b = l2(z[r[1, diff, :5]].astype(float))
            err = np.max(abs((a[:, None] * b).sum(-1) - scores[e][diff]))
            print("ties", nm, diff.sum(), err, flush=True)
            assert err < 1e-12
            for i in np.flatnonzero(diff):
                r[1, i] = list(dict.fromkeys([*nns[e, i], *r[1, i]]))[:10]
        if c == "verify":
            continue
        np.save(selected / (nm + "_rank.npy"), r)
        if z.shape[1] > 128:
            u = torch.tensor(np.load(d / f"z{e}.npy"))
            g = torch.tensor(np.load(d / "geometry.npy"))
            for w in [0.25, 0.75, 1.0] if c == "best" else [1.0]:
                np.save(
                    selected / (nm + "_" + str(w) + "_rank.npy"), both(mix(g, u, w))
                )
    print(d.name, epochs(d), flush=True)
    (selected / d.name).touch()


if __name__ == "__main__":
    torch.set_num_threads(7)
    selected.mkdir(exist_ok=True)
    near = torch.tensor(cdist(coords, coords) < 2000)
    while True:
        pending = []
        for k, s in [("Ext", s) for s in seeds] if "ext" in sys.argv else jobs:
            d = U / "runs" / f"{k}-{s}"
            if (selected / d.name).exists():
                continue
            if (d / "done").exists():
                process(d)
            else:
                pending.append(d)
        if not pending:
            break
        time.sleep(2)
    (selected / ("extra_complete" if "ext" in sys.argv else "complete")).touch()
