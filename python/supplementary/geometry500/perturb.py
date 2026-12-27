import multiprocessing as mp
import pickle

import numpy as np
import pandas as pd
import shapely as sh
from audit import sim
from compare import F, W, coords, encode, jobs
from spectral import features, ft, synthetic


def move(g, delta):
    xy, ix = sh.get_coordinates(g, return_index=True)
    return sh.set_coordinates(g.copy(), xy + delta[ix])


def inside(g):
    return (
        len(g) > 0
        and sh.is_valid(g).all()
        and (abs(sh.get_coordinates(g)) <= 250.000001).all()
    )


def experiments(a, rng):
    b, r, p = a
    yield "original", a
    yield "P1", [g[::-1] for g in a]
    for n, f in [
        ("P4_90", lambda x: x[:, ::-1] * [-1, 1]),
        ("P4_180", lambda x: -x),
        ("P4_270", lambda x: x[:, ::-1] * [1, -1]),
        ("P5_x", lambda x: x * [-1, 1]),
        ("P5_y", lambda x: x * [1, -1]),
    ]:
        yield n, [sh.transform(g, f) for g in a]
    # Same movable roads and direction at every distance, or a pair of restricted baseline and view.
    span = sh.bounds(r)
    limits = [
        span[:, 2] <= 150,
        span[:, 0] >= -150,
        span[:, 3] <= 150,
        span[:, 1] >= -150,
    ]
    k = np.argmax([m.sum() for m in limits])
    roads = r[limits[k]]
    if len(roads):
        yield "roadbase", [b, roads, p]
        for d in [5, 10, 25, 50, 100]:
            shift = d * np.array([(1, 0), (-1, 0), (0, 1), (0, -1)][k])
            yield "P3_" + str(d), [b, sh.transform(roads, lambda x: x + shift), p]
    bounds = sh.bounds(b)
    cent = (bounds[:, :2] + bounds[:, 2:]) / 2
    eligible = np.flatnonzero(abs(bounds).max(1) < 195)
    if len(eligible) >= 2:
        pairs = rng.choice(eligible, len(eligible) // 2 * 2, replace=False).reshape(
            -1, 2
        )
        delta = np.zeros_like(cent)
        ii = pairs.ravel()
        delta[ii] = cent[pairs[:, ::-1].ravel()] - cent[ii]
        z = move(b, delta)
        if inside(z):
            yield "P6", [z, r, p]
    # Area preserving, bbox centre unchanged.
    xy, ix = sh.get_coordinates(b, return_index=True)
    t = (xy - cent[ix]) * [1.25, 0.8] + cent[ix]
    keep = (
        abs(
            np.c_[
                cent[:, 0] - (bounds[:, 2] - bounds[:, 0]) * 0.625,
                cent[:, 0] + (bounds[:, 2] - bounds[:, 0]) * 0.625,
            ]
        ).max(1)
        < 250
    )
    t[~keep[ix]] = xy[~keep[ix]]
    if keep.any():
        yield "P7", [sh.set_coordinates(b.copy(), t), r, p]
    yield "P8", [b, r, sh.points(rng.uniform(-250, 250, (len(p), 2)))]
    parts = sh.get_parts(r)
    yield "P9", [b, sh.segmentize(parts, 5), p]
    if len(b) > 1:
        yield "P10_drop", [np.delete(b, np.argmin(sh.area(b))), r, p]
    # Bounded vertex perturbation. Copy the closing coordinate of every ring.
    rings = sh.get_rings(sh.get_parts(b))
    u = xy + rng.uniform(-0.4, 0.4, xy.shape)
    ends = np.cumsum(sh.get_num_coordinates(rings))
    u[ends - 1] = u[np.r_[0, ends[:-1]]]
    z = sh.set_coordinates(b.copy(), u.clip(-250, 250))
    invalid = ~sh.is_valid(z)
    z[invalid] = b[invalid]
    yield "P10_jitter", [z, r, p]
    out = []
    for g in a:
        box = sh.bounds(g)
        out.append(
            move(
                g,
                rng.uniform(
                    -250 - box[:, :2], np.maximum(-250 - box[:, :2], 250 - box[:, 2:])
                ),
            )
        )
    yield "P11", out


def example(i):
    a = (
        synthetic()
        if i == -1
        else [sh.transform(sh.from_wkb(v), lambda x: x - coords[i]) for v in raw[i]]
    )
    rec = {}
    for label, g in experiments(a, np.random.default_rng(523 + i)):
        assert all(inside(v) for v in g), (i, label)
        z = ft(g)
        if label == "original":
            ref = z
            if i >= 0:
                assert np.allclose(z, truth[i], atol=1e-9)
            shift = np.array([201000.0, 540000.0])
            rec["P2"] = features(
                ft([sh.transform(v, lambda x: x + shift) for v in g], shift)
            )
        if label == "roadbase":
            roadref = z
        if not label.startswith("P10"):
            assert np.allclose(
                z[:, 0],
                (roadref if label.startswith("P3") or label == "roadbase" else ref)[
                    :, 0
                ],
                atol=1e-9,
            )
        rec[label] = features(z)
    return rec


if __name__ == "__main__":
    raw = pickle.load(open(W / "evaluation.wkb", "rb"))
    truth = np.load(W / "evaluation.npy")[:, 0]
    cnt = np.load(W / "counts.npy")[:, :3]
    ix = np.r_[
        -1,
        np.random.default_rng(204).choice(
            np.flatnonzero((cnt > 0).all(1)), 256, replace=False
        ),
    ]
    with mp.get_context("fork").Pool(16) as pool:
        rep = pool.map(example, ix)
    stats = []
    details = []
    band = []
    x = features(truth[ix[1:]])
    for m, s in jobs:
        if m.startswith("FM"):
            continue
        for test in sorted(
            set().union(*(r.keys() for r in rep)) - {"original", "roadbase"}
        ):
            original = "roadbase" if test.startswith("P3") else "original"
            use = [j for j, r in enumerate(rep) if test in r]
            u, v = [
                encode(m, s, np.stack([rep[j][k] for j in use])).astype(float)
                for k in (original, test)
            ]
            d = (1 - sim(u, v)).clip(0)
            for j, r in zip(use, d):
                details.append((m, s, test, ix[j], r))
            for kind, mask in [("actual", ix[use] >= 0), ("synthetic", ix[use] < 0)]:
                if not mask.any():
                    continue
                values = d[mask]
                stats.append(
                    [
                        m,
                        s,
                        test,
                        kind,
                        len(values),
                        values.mean(),
                        *np.quantile(values, [0.05, 0.25, 0.5, 0.75, 0.95]),
                    ]
                )
        ref = encode(m, s, x).astype(float)
        for k in range(12):
            xx = x.copy().reshape(-1, 3, 257)
            if k < 3:
                xx[:, k] = 0
            elif k == 3:
                xx[:, :, 0] = 0
            else:
                xx[:, :, 1:].reshape(-1, 3, 2, 8, 16)[:, :, :, k - 4, :] = 0
            y = encode(m, s, xx.reshape(-1, 771)).astype(float)
            band.append(
                [
                    m,
                    s,
                    (["B", "R", "P", "DC"] + [f"freq{i}" for i in range(8)])[k],
                    (1 - sim(ref, y)).mean(),
                ]
            )
    pd.DataFrame(
        stats, columns="model seed test kind n mean q05 q25 median q75 q95".split()
    ).to_csv(F / "perturbations.csv", index=False)
    pd.DataFrame(details, columns="model seed test row sensitivity".split()).to_csv(
        W / "sensitivity.csv", index=False
    )
    pd.DataFrame(band, columns="model seed zeroed sensitivity".split()).to_csv(
        F / "ablation.csv", index=False
    )
