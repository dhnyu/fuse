import json
import multiprocessing as mp
import pickle
import sys
from functools import lru_cache

import bank as b
import cache
import numpy as np
import pandas as pd
from bank import O, sh
from cache import aggregate
from compare import coords
from orig import v
from perturb import experiments
from scene import U

keys = json.load(open(U / "keys.json"))
start, end, names = keys
cache.end = end


def labels(j):
    k = ["A9", "ROAD_RANK", "CLASS_L2"][j]
    ix = np.full(len(v[k]["keys"]) + 1, end[j] - 2, dtype=int)
    for a in range(start[j], end[j] - 3):
        ix[v[k]["keys"].index(names[a])] = a
    ix[-1] = end[j] - 3
    return ix


mapping = [labels(j) for j in range(3)]


@lru_cache(128)
def scene(i):
    w = pickle.load(open(U / "obs" / f"{i}.pkl", "rb"))
    return [sh.transform(sh.from_wkb(x[0]), lambda p: p - coords[i]) for x in w], [
        x[1] for x in w
    ]


def variants(g, a, i):
    rng = np.random.default_rng(251227 + i)
    yield "original", a
    for j in range(3):
        x = a.copy()
        x[j] = rng.permutation(x[j])
        yield "S" + str(j + 1), x
    yield "permute", [rng.permutation(v) for v in a]
    # Same count fractions exactly, including the weights of buildings and roads
    yield "S4", [a[0], a[1], rng.permutation(a[2])]
    yield "S5", [np.array([v for v in x], int) for x in a]
    yield (
        "S6",
        [
            np.where((rng.random(len(x)) < 0.3) & (x < end[j] - 3), end[j] - 1, x)
            for j, x in enumerate(a)
        ],
    )


def test(i):
    g, a = scene(i)
    out = {}

    def add(k, h, c):
        assert all(len(x) == len(y) for x, y in zip(h, c))
        z, t = aggregate(h, c, True)
        out[k] = (z.astype("complex64"), t.astype("f"))

    for k, c in variants(g, a, i):
        add(k, g, c)
    base = None
    for k, h in experiments(g, np.random.default_rng(523 + i)):
        c = a.copy()
        if k == "original":
            shift = np.array([201000.0, 540000.0])
            add("P2", [sh.transform(x, lambda p: (p + shift) - shift) for x in g], a)
            continue
        if k == "P1":
            c = [x[::-1] for x in a]
        if k == "roadbase":
            x = sh.bounds(g[1])
            limits = [x[:, 2] <= 150, x[:, 0] >= -150, x[:, 3] <= 150, x[:, 1] >= -150]
            base = a[1][max(limits, key=sum)]
        if k == "roadbase" or k.startswith("P3"):
            c[1] = base
        if k == "P9":
            c[1] = a[1][sh.get_parts(g[1], return_index=True)[1]]
        if k == "P10_drop":
            c[0] = np.delete(a[0], np.argmin(sh.area(g[0])))
        add(k, h, c)
    out["S8"] = out["P4_90"]
    if "aug" in sys.argv:
        c = coords[i]
        q = sh.box(*(c - 510), *(c + 510))
        idx = [np.sort(t.query(q)) for t in b.trees]
        src = b.around(c)
        for k in range(1, 6):
            for strength in [5, 10, 15, 20, 30]:
                h, _, u = b.sample(src, "evaluation", i, "A" + str(k), 0, strength)
                add(
                    f"A{k}_{strength}",
                    h,
                    [codes[j][idx[j][sorted(x)]] for j, x in enumerate(u)],
                )
    return i, out


def obs(i):
    g, a = scene(i)
    result = np.zeros((end[-1], 25), "f")
    for j, x in enumerate(g):
        if not len(x):
            continue
        if j == 2:
            xx, yy = np.clip(((sh.get_coordinates(x) + 250) / 100).astype(int), 0, 4).T
            np.add.at(result, (a[j], xx + yy * 5), 1)
        else:
            k = np.arange(25)
            xx = k % 5 * 100 - 250
            yy = k // 5 * 100 - 250
            boxes = sh.box(xx, yy, xx + 100, yy + 100)
            u, r = sh.STRtree(x).query(boxes)
            np.add.at(
                result,
                (a[j][r], u),
                [sh.area, sh.length][j](sh.intersection(x[r], boxes[u])),
            )
    return result


if __name__ == "__main__":
    ids = pd.read_csv(O / "evaluation.csv").scene_id
    loc = dict(zip(ids, range(len(ids))))
    (U / "obs").mkdir(exist_ok=True)
    if not (U / "eval5.npy").exists():
        for f in (U / "parts").glob("*"):
            for sid, r in pickle.load(open(f, "rb")).items():
                if sid not in loc:
                    continue
                data = [
                    (x[0], mapping[j][x[2]]) if x else ([], np.empty(0, int))
                    for j, x in enumerate(r)
                ]
                pickle.dump(data, open(U / "obs" / f"{loc[sid]}.pkl", "wb"), 5)
        for i in range(9000):
            if not (U / "obs" / f"{i}.pkl").exists():
                pickle.dump(
                    [([], np.empty(0, int))] * 3, open(U / "obs" / f"{i}.pkl", "wb")
                )
        obs(20)
        with mp.get_context("fork").Pool(20) as p:
            np.save(U / "eval5.npy", np.stack(p.map(obs, range(9000), 8)))
        print("grid")
    if "aug" in sys.argv:
        b.extra()
        codes = [
            mapping[j][pd.read_pickle(U / (k + ".pkl")).code.values]
            for j, k in enumerate("BRP")
        ]
    ix = np.random.default_rng(204).choice(
        np.flatnonzero((np.load(O / "counts.npy")[:, :3] > 0).all(1)),
        256,
        replace=False,
    )
    test(ix[0])
    with mp.get_context("fork").Pool(18) as p:
        pickle.dump(dict(p.map(test, ix)), open(U / "pert.pkl", "wb"), 5)
