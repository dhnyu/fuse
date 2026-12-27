"""Separate actual last-step observations from matched, post-epoch probes."""

import numpy as np
import pandas as pd
from assess import Y, ready
from run_obj import O, X
from scipy.spatial.distance import cdist
from scipy.special import softmax

xy = pd.read_csv(O / "training.csv")[["center_x", "center_y"]].values
valid = cdist(xy, xy) >= 750
geo = np.load(X / "independent.npy", mmap_mode="r")


def fixed(d, e, ix):
    m = d.name.rsplit("-", 1)[0]
    z = np.load(d / f"t{e}.npy", mmap_mode="r")
    ref = z[:, 2]
    ss = z[ix, 1] @ ref.T
    tt = ref[ix] @ ref.T
    ok = valid[ix]
    s = ss.copy()
    t = tt.copy()
    s[~ok] = -np.inf
    t[~ok] = -np.inf
    lam = {"O1": 1.0, "O3": 0.25, "O4": 0.5, "O4-M": 0.5, "O5": 0.75}.get(m, 0)
    teacher = softmax(t / (0.05 if m in ("O3", "O4", "O5", "O4-M") else 0.04), axis=1)
    student = (
        softmax(s * 10, axis=1)
        if not lam
        else softmax(np.column_stack([ss[np.arange(len(ix)), ix], s]) * 10, axis=1)[
            :, 1:
        ]
    )
    target = teacher * (1 - lam)
    return tt, ss, teacher, student, target, (student - target) * 10


def top(x):
    return np.argpartition(-x, 4, axis=1)[:, :5]


def common(a, b):
    return (a[:, :, None] == b[:, None, :]).any(2).mean()


def actual(d, e):
    with np.load(d / f"queue{e}.npz") as f:
        n = len(f["ids"])
        ids = f["ids"]
        i = int(f["i"])
        p = f["p"][-n:]
        y = f["y"][-n:]
        assert np.isclose(f["p"].sum(), 1) and np.isclose(f["y"].sum(), 1)
        assert not p[~valid[i, ids]].any()
        return i, int(f["view"]), ids, f["t"], p, y, (p - y) * 10


if __name__ == "__main__":
    ix = np.random.default_rng(402).choice(len(xy), 64, replace=False)
    np.save(X / "queries.npy", ix)
    vals = geo[ix].mean(2)
    ok = np.isfinite(vals) & valid[ix]
    high = (
        vals >= np.nanquantile(np.where(ok, vals, np.nan), 0.95, axis=1)[:, None]
    ) & ok
    lo = ok & ~high
    for d in ready():
        if (d / "relations.csv").exists():
            continue
        rows = []
        for e in range(201):
            tt, ss, t, p, y, g = fixed(d, e, ix)
            a = top(t)
            b = top(p)
            z = np.load(d / f"t{e}.npy", mmap_mode="r")
            actualsim = z[ix, 0] @ z[:, 0].T
            if not e:
                init = prev = a
                orig = actualsim
                pushed = (
                    fixed(d.parent / ("O1-" + d.name.split("-")[-1]), 0, ix)[5]
                    if (d.parent / ("O1-" + d.name.split("-")[-1]) / "t0.npy").exists()
                    else g
                )
                pushed = high & (pushed >= np.quantile(pushed, 0.95, axis=1)[:, None])
            above = geo[ix[:, None], a]
            r = dict(
                epoch=e,
                init=common(a, init),
                stability=common(a, prev),
                student=common(a, b),
                drift=1 - (z[ix, 0] * z[ix, 2]).sum(1).mean(),
                teacherGeo=np.nanmean(above[:, :, 0]),
                teacherJoint=np.nanmean(above[:, :, 1]),
                push=g[high].mean(),
                other=g[lo].mean(),
                pull=(g[high] < 0).mean(),
                delta=(actualsim - orig)[high].mean(),
                strong=(actualsim - orig)[pushed].mean(),
                fraction=pushed.sum() / high.sum(),
                top=t.max(1).mean(),
                sim=actualsim[high].mean(),
                sim0=orig[high].mean(),
            )
            prev = a
            if e and not d.name.startswith("O6-"):
                i, v, ids, teacher, p0, y0, force = actual(d, e)
                h = geo[i, ids].mean(1)
                avail = valid[i, ids] & np.isfinite(h)
                if not avail.any():
                    rows.append(r)
                    continue
                near = (h >= np.quantile(h[avail], 0.95)) & avail
                if near.any():
                    r.update(
                        realID=i,
                        realHigh=force[near].mean(),
                        realRest=force[avail & ~near].mean(),
                        realPull=(force[near] < 0).mean(),
                        realTop=h[p0.argmax()],
                    )
            rows.append(r)
        pd.DataFrame(rows).to_csv(d / "relations.csv", index=False)
        print(d.name)
    pd.concat(
        [
            pd.read_csv(d / "relations.csv").assign(run=d.name)
            for d in ready()
            if not d.name.startswith("O6-")
        ]
    ).to_csv(Y / "relations.csv", index=False)
