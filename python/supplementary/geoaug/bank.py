import os
import sys
import pickle
import multiprocessing as mp
from pathlib import Path
import numpy as np
import pandas as pd
import shapely as sh
from spectral import ft, features

O, A, T = [Path(os.environ[k]) for k in ("O", "A", "T")]  # noqa: E741
splits = ["training", "validation", "evaluation"]


def source():
    import pyogrio as io

    for k, layer_name in zip(
        ["B", "R", "P", "buffer400"], ["buildings", "links", "points", "research_area"]
    ):
        f = A / (k + ".pkl")
        if not f.exists():
            g = io.raw.read(
                os.environ["D"] + "/study_data/seoul_" + k + ".gpkg",
                layer=layer_name,
                columns=[],
            )[2]
            pickle.dump(g, open(f, "wb"))
        g = sh.from_wkb(pickle.load(open(f, "rb")))
        print(k, len(g), sh.is_valid(g).mean(), flush=True)
        yield g


if __name__ == "__main__" and "source" in sys.argv:
    list(source())


def setup():
    global data, trees, region
    *data, reg = source()
    trees = [sh.STRtree(g) for g in data]
    region = reg[0]
    sh.prepare(region)


def around(c):
    q = sh.box(*(c - 510), *(c + 510))
    return [
        sh.transform(g[np.sort(t.query(q))], lambda x: x - c)
        for g, t in zip(data, trees)
    ]


box = sh.box(-250, -250, 250, 250)


def draw(src, rng, kind, d=None):
    if kind == "S1":
        kind = "A" + str(rng.integers(1, 6))
    if kind == "S2":
        kind = "A" + str(rng.integers(1, 5)) + ("+A5" if rng.random() < 0.5 else "")
    if kind == "S3":
        kind = rng.choice(["A1", "A2"]) + "+" + rng.choice(["A3", "A4"]) + "+A5"

    def mag():
        return d if d else rng.uniform(5, 20)

    s = 1 + (mag() if "A1" in kind else -mag() if "A2" in kind else 0) / 100
    angle = -mag() if "A3" in kind else mag() if "A4" in kind else 0
    a = np.deg2rad(angle)
    mat = s * np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]])
    inv = sh.transform(box, lambda x: x @ mat.T / s**2)
    sh.prepare(inv)
    out = []
    sets = []
    meta = dict(kind=kind, scale=s, angle=angle)
    for j, (k, g) in enumerate(zip("BRP", src)):
        ids = np.flatnonzero(sh.intersects(inv, g))
        v = sh.transform(g[ids], lambda x: x @ mat)
        if j != 2:
            clip = ~sh.contains(box, v)
            v[clip] = sh.intersection(v[clip], box)
            for h in np.flatnonzero(sh.get_type_id(v) == 7):
                parts = sh.get_parts(v[h])
                v[h] = sh.union_all(parts[sh.get_dimensions(parts) == 2 - j])
            keep = sh.get_dimensions(v) == 2 - j
            v, ids = v[keep], ids[keep]
        assert sh.is_valid(v).all() and not sh.is_empty(v).any()
        n = len(v)
        r = mag() / 100 if "A5" in kind else 0
        drop = max(0, min(n - 1, int(n * r + 0.5)))
        keep = np.ones(n, bool)
        if drop:
            keep[rng.choice(n, drop, replace=False)] = False
        mass = [sh.area, sh.length, lambda x: np.ones(len(x))][j](v)
        meta.update(
            {
                k + "n": n,
                k + "r": r,
                k + "drop": drop,
                k + "loss": mass[~keep].sum() / max(mass.sum(), 1e-15),
            }
        )
        out.append(v[keep])
        sets.append(set(ids[keep]))
    return out, meta, sets


def check(i):
    c = xy[i]
    src = around(c)
    z = ft(draw(src, None, "base")[0])
    return [
        *np.max(abs(z - orig[i]), 1),
        sh.covers(region, sh.box(*(c - 401), *(c + 401))),
    ]


def panel(split):
    global xy, orig, df
    df = pd.read_csv(O / (split + ".csv"))
    xy = df[["center_x", "center_y"]].values
    orig = np.load(O / (split + ".npy"), mmap_mode="r")[:, 0]


if __name__ == "__main__" and "check" in sys.argv:
    setup()
    for split in splits:
        panel(split)
        with mp.get_context("fork").Pool(32) as p:
            x = np.array(p.map(check, range(len(df)), 8))
            print(split, x.max(0), (x > 1e-6).sum(0), flush=True)
            pd.DataFrame(x, columns=["B", "R", "P", "covered401"]).to_csv(
                A / (split + "_check.csv")
            )


def extra():
    setup()
    for j, k in enumerate("BRP"):
        data[j] = np.r_[
            data[j], sh.from_wkb(pickle.load(open(A / (k + "extra.pkl"), "rb")))
        ]
        trees[j] = sh.STRtree(data[j])


def sample(src, split, i, k, h, d=None):
    seed = (
        100000000 * splits.index(split)
        + i * 10000
        + (int(k[-1]) + (6 if k.startswith("S") else 0)) * 100
        + h
        + 1
    )
    g, m, u = draw(src, np.random.default_rng(seed), k, d)
    return g, dict(seed=seed, **m), u


def overlap(a, b):
    return sum(len(x & y) for x, y in zip(a, b)) / max(
        1, sum(len(x | y) for x, y in zip(a, b))
    )


def build(i):
    src = around(xy[i])
    base = draw(src, None, "base")[2]
    rows = []
    res = []
    for k in ("S1", "S2", "S3"):
        for h in range(8 if split == "training" else 2):
            g, m, u = sample(src, split, i, k, h)
            if h % 2 == 0:
                prev = u
                ang = m["angle"]
                scale = m["scale"]
            m.update(
                id=df.scene_id.iat[i],
                strategy=k,
                view=h,
                row=i,
                share0=overlap(u, base),
                inflow=sum(len(x - y) for x, y in zip(u, base)),
            )
            if h % 2:
                m.update(
                    share=overlap(u, prev),
                    angleDiff=m["angle"] - ang,
                    ratio=m["scale"] / scale,
                )
            rows.append(m)
            res.append(ft(g))
    return np.stack(res), rows


if __name__ == "__main__" and "build" in sys.argv:
    extra()
    for split in splits:
        panel(split)
        if (A / (split + ".npy")).exists():
            continue
        build(0)
        with mp.get_context("fork").Pool(34) as pool:
            zz, mm = zip(*pool.map(build, range(len(df)), 3))
        pd.DataFrame([r for rows in mm for r in rows]).to_parquet(
            A / (split + ".parquet")
        )
        z = np.stack(zz).reshape(len(df), 3, -1, 3, 129)
        assert np.isfinite(z).all()
        np.save(A / (split + "_features.npy"), features(z))
        np.save(A / (split + ".npy"), z)
        print(split, z.shape, flush=True)
