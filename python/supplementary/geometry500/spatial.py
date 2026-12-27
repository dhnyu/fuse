import ctypes as ct
import multiprocessing as mp
import os
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import shapely as sh
from scipy.ndimage import gaussian_filter

W = Path(os.environ["W"])
lib = ct.CDLL(str(W / "coverage.so"))


def edges(lines, center):
    xy, ix = sh.get_coordinates(lines, return_index=True)
    xy = (xy - center) / 500 + 0.5
    valid = ix[:-1] == ix[1:]
    return np.ascontiguousarray(np.c_[xy[:-1], xy[1:]][valid]), ix[:-1][valid]


def one(i):
    b, r, p = [sh.from_wkb(v) for v in raw[i]]
    lines, ix = sh.get_rings(sh.get_parts(b), return_index=True)
    e, j = edges(lines, xy[i])
    idx = ix[j].astype("i")
    result = []
    for n in [250, 100, 50]:
        grid = np.zeros(n * n, "uint8")
        lib.polygon(
            n,
            len(e),
            ct.c_void_p(e.ctypes.data),
            ct.c_void_p(idx.ctypes.data),
            ct.c_void_p(grid.ctypes.data),
        )
        result.append(np.packbits(grid))
    e, j = edges(sh.get_parts(r), xy[i])
    grid = np.zeros(250 * 250, "uint8")
    lib.roads(250, len(e), ct.c_void_p(e.ctypes.data), ct.c_void_p(grid.ctypes.data))
    result.append(np.packbits(grid))
    v = e[:, 2:] - e[:, :2]
    hist = np.histogram(
        np.arctan2(v[:, 1], v[:, 0]) % np.pi,
        18,
        (0, np.pi),
        weights=np.linalg.norm(v, axis=1),
    )[0]
    result.append(hist / max(hist.sum(), 1e-15))
    result.append(grid.reshape(10, 25, 10, 25).mean((1, 3)).flatten())
    z = np.histogram2d(*(sh.get_coordinates(p) - xy[i]).T, 50, [[-250, 250]] * 2)[0]
    result.append(gaussian_filter(z, 2, mode="constant").flatten())
    # Positive-area overlaps, excluding shared boundaries
    u, v = sh.STRtree(b).query(b, predicate="intersects")
    k = u < v
    count = (sh.area(sh.intersection(b[u[k]], b[v[k]])) > 1e-6).sum()
    result.append(np.array([len(b), len(r), len(p), count]))
    return result


keys = ["B2", "B5", "B10", "Rbuf", "axis", "R50", "KDE"]


def load():
    return [np.load(W / (k + ".npy"), mmap_mode="r") for k in keys]


def measure(arr, i, j):
    out = []
    for k, x in enumerate(arr):
        a, b = x[i], x[j]
        if k < 4:
            num = np.bitwise_count(a & b).sum(1)
            den = np.bitwise_count(a | b).sum(1)
        else:
            num = (a * b).sum(1)
            q = (a * a).sum(1)
            r = (b * b).sum(1)
            den = np.sqrt(q * r)
            den[(den == 0) & (q + r > 0)] = 1
        out.append(np.divide(num, den, out=np.full(len(i), np.nan), where=den != 0))
    return np.array(out).T


if __name__ == "__main__":
    raw = pickle.load(open(W / "evaluation.wkb", "rb"))
    xy = pd.read_csv(W / "evaluation.csv")[["center_x", "center_y"]].values
    if "smoke" in sys.argv:
        for i in [0, 1, 2]:
            b = sh.from_wkb(raw[i][0])
            x = (np.arange(250) + 0.5) * 2 - 250
            expected = sh.contains_xy(
                sh.union_all(b), x + xy[i, 0], x[:, None] + xy[i, 1]
            )
            assert (
                expected.ravel() != np.unpackbits(one(i)[0])[:62500]
            ).mean() < 0.0001
        print("OK")
        sys.exit()
    with mp.get_context("fork").Pool(24) as pool:
        rows = pool.map(one, range(9000), 16)
    for k, x in zip(keys + ["counts"], zip(*rows)):
        a = np.stack(x)
        print(k, a.shape, a.sum())
        np.save(W / (k + ".npy"), a.astype("f") if a.dtype == float else a)
