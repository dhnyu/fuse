import json
import multiprocessing as mp
import pickle
import sys
import time

import bank as b
from bank import A, O, np, pd, sh
from orig import U, v
from spectral import coeff


def grid(g, j, a, n):
    if j == 2:
        x, y = np.clip(((sh.get_coordinates(g) + 250) / 125).astype(int), 0, 3).T
        return np.bincount(a * 16 + x + 4 * y, minlength=n * 16).reshape(n, 16)
    cells = np.arange(16)
    x, y = cells % 4 * 125 - 250, cells // 4 * 125 - 250
    boxes = sh.box(x, y, x + 125, y + 125)
    i, k = sh.STRtree(g).query(boxes)
    h = sh.intersection(g[k], boxes[i])
    mass = sh.length(h) / 500 if j else sh.area(h) / 250000
    return np.bincount(a[k] * 16 + i, mass, minlength=n * 16).reshape(n, 16)


def aggregate(groups, attrs, tiles):
    z = np.zeros((end[-1], 129), complex)
    grid4 = np.zeros((end[-1], 16))
    for j, (g, a) in enumerate(zip(groups, attrs)):
        if not len(g):
            continue
        for k in np.unique(a):
            z[k] = coeff(g[a == k], j, 0)
        if tiles:
            grid4 += grid(g, j, a, len(z))
    if tiles:
        assert np.allclose(grid4.sum(1), z[:, 0], atol=1e-7), np.max(
            abs(grid4.sum(1) - z[:, 0])
        )
    return z, grid4


def one(i):
    c = xy[i]
    item = raw.get(ids[i], [None] * 3)
    groups = []
    attrs = []
    for j, y in enumerate(item):
        w, id0, a = y if y else ([], [], np.array([], int))
        groups.append(sh.transform(sh.from_wkb(w), lambda x: x - c))
        attrs.append(maps[j][a])
    out = [aggregate(groups, attrs, True)]
    if aug:
        q = sh.box(*(c - 510), *(c + 510))
        idx = [np.sort(t.query(q)) for t in b.trees]
        src = [sh.transform(g[k], lambda x: x - c) for k, g in zip(idx, b.data)]
        check = []
        initial = b.draw(src, None, "base")[2]
        for j, y in enumerate(item):
            if y:
                rows = srclook[j].get_indexer(y[1])
                assert (rows >= 0).all() and np.array_equal(
                    labels[j][rows], attrs[j]
                ), (j, ids[i], (rows < 0).sum())
            else:
                rows = []
            check.append(len(set(rows) ^ set(idx[j][sorted(initial[j])])))
        for k in ["S1"] if split == "training" else ["S1", "S2", "S3"]:
            for h in range(8 if split == "training" else 2):
                g, m, u = b.sample(src, split, i, k, h)
                a = [labels[j][idx[j][sorted(r)]] for j, r in enumerate(u)]
                out.append(aggregate(g, a, split != "training"))
    else:
        check = [0] * 3
    z, t = map(np.stack, zip(*out))
    pure = np.add.reduceat(z, start, axis=1)
    err = np.max(abs(pure[0] - base[i]), 1)
    if aug:
        err = np.maximum(err, np.max(abs(pure[1:] - views[i, : len(z) - 1]), (0, 2)))
    assert err.max() < 1e-6, (i, err)
    return i, z.astype("complex64"), t.astype("f"), [*err, *check]


if __name__ == "__main__":
    raw = {}
    for f in (U / "parts").glob("*.tar"):
        raw.update(pickle.load(open(f, "rb")))

    def panel(s):
        return pd.read_csv(O / (s + ".csv"))

    start = []
    end = []
    names = []
    maps = []
    for j, k in enumerate(["A9", "ROAD_RANK", "CLASS_L2"]):
        seen = sorted(
            {
                int(a)
                for i in panel("training").scene_id
                if raw.get(i) and raw[i][j]
                for a in raw[i][j][2]
                if a >= 0
            }
        )
        start.append(len(names))
        names.extend([v[k]["keys"][a] for a in seen] + ["MISSING", "OOV", "MASK"])
        end.append(len(names))
        m = np.full(len(v[k]["keys"]) + 1, len(names) - 2, int)
        m[seen] = np.arange(start[-1], end[-1] - 3)
        m[-1] = len(names) - 3
        maps.append(m)
    print(start, end, names)
    json.dump([start, end, names], open(U / "keys.json", "w"))
    aug = "aug" in sys.argv
    if aug:
        b.extra()
        srclook = []
        labels = []
        for j, k in enumerate("BRP"):
            df = pd.read_pickle(U / (k + ".pkl"))
            srclook.append(pd.Index(df.id))
            assert srclook[-1].is_unique
            labels.append(maps[j][df.code.values])
    for split in (
        ["training", "validation", "evaluation"]
        if aug
        else ["evaluation", "validation", "training"]
    ):
        p = panel(split)
        ids = p.scene_id.values
        xy = p[["center_x", "center_y"]].values
        base = np.load(O / (split + ".npy"), mmap_mode="r")[:, 0]
        views = np.load(A / (split + ".npy"), mmap_mode="r").reshape(
            len(ids), -1, 3, 129
        )
        n = (9 if split == "training" else 7) if aug else 1
        prefix = split + ("_bank" if aug else "_orig")
        if (U / (prefix + ".csv")).exists():
            continue
        one(0)
        print("smoke", prefix)
        z = np.empty((len(ids), n, end[-1], 129), "complex64")
        t = np.empty(z.shape[:-1] + (16,), "f")
        audit = np.empty((len(ids), 6))
        with mp.get_context("fork").Pool(32) as pool:
            for i, h, l, a in pool.imap_unordered(one, range(len(ids)), chunksize=4):
                z[i] = h
                t[i] = l
                audit[i] = a
        np.save(U / (prefix + ".npy"), z)
        np.save(U / (prefix + "grid.npy"), t)
        pd.DataFrame(audit, index=ids).to_csv(U / (prefix + ".csv"))
        print(prefix, audit.max(0), time.ctime())
