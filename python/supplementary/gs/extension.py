"""Extra field per type, ID join only. Preserve original categorical inputs."""

import json
import multiprocessing as mp
import pickle
import time

import bank as b
import cache as c
import numpy as np
import pandas as pd
from bank import O, sh
from orig import v
from scene import U
from spectral import coeff


def extra_scene(i):
    item = c.raw.get(c.ids[i], [None] * 3)
    center = c.xy[i]
    z = np.zeros((n, edge[-1], 129), "complex64")

    def write(h, j, g, idx):
        a = extra[j][idx]
        for k in np.unique(a):
            z[h, k] = coeff(g[a == k], j, 0)
        assert np.allclose(
            z[h, edge[j] : edge[j + 1]].astype(complex).sum(0),
            expected[i, h, base[j] : base[j + 1]].astype(complex).sum(0),
            atol=0.0006,
        )

    for j, y in enumerate(item):
        if y:
            g = sh.transform(sh.from_wkb(y[0]), lambda p: p - center)
            idx = lookup[j].get_indexer(y[1])
            assert (idx >= 0).all()
            write(0, j, g, idx)
            if n == 1:
                np.save(U / "extra_maps" / f"{i}_{j}.npy", extra[j][idx])
    if n > 1:
        q = sh.box(*(center - 510), *(center + 510))
        idx = [np.sort(t.query(q)) for t in b.trees]
        src = b.around(center)
        for h in range(n - 1):
            g, m, u = b.sample(src, c.split, i, "S" + str(h // stride + 1), h % stride)
            for j in range(3):
                write(h + 1, j, g[j], idx[j][sorted(u[j])])
    return i, z


if __name__ == "__main__":
    (U / "extra_maps").mkdir(exist_ok=True)
    c.raw = {}
    for f in (U / "parts").glob("*"):
        c.raw.update(pickle.load(open(f, "rb")))
    b.extra()
    base = json.load(open(U / "keys.json"))[0] + [67]
    lookup = []
    extra = []
    edge = [0]
    categories = []
    ids = pd.read_csv(O / "training.csv").scene_id
    for j, k in enumerate("BRP"):
        df = pd.read_pickle(U / (k + "_extended.pkl"))
        lookup.append(pd.Index(df.id))
        a = np.concatenate([c.raw[s][j][1] for s in ids if s in c.raw and c.raw[s][j]])
        vals = df.extra.values[lookup[j].get_indexer(a)]
        seen = np.unique(vals[vals >= 0])
        key = ["A11", "ROAD_TYPE", "CLASS_L3"][j]
        categories += [v[key]["keys"][i] for i in seen] + ["MISSING", "OOV"]
        code = np.full(len(v[key]["keys"]) + 1, len(categories) - 1, int)
        code[seen] = np.arange(edge[-1], len(categories) - 2)
        code[-1] = len(categories) - 2
        extra.append(code[df.extra.values])
        edge.append(len(categories))
        print(k, len(vals), len(seen), (vals < 0).sum())
    json.dump([edge, categories], open(U / "extended.json", "w"))
    for c.split, n, stride in [
        ("training", 9, 8),
        ("validation", 7, 2),
        ("evaluation", 1, 2),
    ]:
        p = pd.read_csv(O / (c.split + ".csv"))
        c.xy = p[["center_x", "center_y"]].values
        c.ids = p.scene_id.values
        expected = np.load(
            U / (c.split + ("_bank.npy" if n > 1 else "_orig.npy")), mmap_mode="r"
        )
        extra_scene(0)
        path = U / (c.split + "_extra.npy")
        if path.exists():
            continue
        out = np.lib.format.open_memmap(
            path.with_suffix(".tmp"), "w+", "complex64", (len(p), n, edge[-1], 129)
        )
        with mp.get_context("fork").Pool(24) as pool:
            for i, z in pool.imap_unordered(extra_scene, range(len(p)), chunksize=2):
                out[i] = z
        out.flush()
        path.with_suffix(".tmp").rename(path)
        print(c.split, time.ctime())
