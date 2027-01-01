"""Reuse the audited neighborhood constructor. No hidden channels in the edge cache."""

import os
import pickle
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
import shapely as sh
from graph import Scene, rank, settings
from scipy.sparse import csr_matrix

from fuse_paths import path

base = path("CX")
frame = pd.read_csv(base / "scenes.csv")
offset = {"training": 0, "validation": 2421, "evaluation": 3421}


def scene(num):
    return Scene(num, base, frame)


def ties(s, seed):
    # Within each receiver and provider type only the secondary key changes.
    q = s.d <= 50
    u, v, d = s.i[q], s.j[q], s.d[q]
    p = np.random.default_rng(seed + s.num * 1000).permutation(s.n)
    order = np.lexsort((p[v], np.rint(d / 1e-9), u * 3 + s.t[v]))
    u, v = u[order], v[order]
    ok = rank(3 * u + s.t[v], s.n * 3) <= np.array([3, 3, 2])[s.t[v]]
    return (
        csr_matrix((np.ones(ok.sum(), np.uint8), (u[ok], v[ok])), shape=s.top.shape)
        + s.top
    )


def process(num):
    path = base / "edges" / str(num)
    if path.exists():
        return
    s = scene(num)
    s.verify()
    # Distances for pairs retained by any condition.
    mat = np.zeros((s.n, s.n), np.float32)
    q = s.d <= 100
    mat[s.i[q], s.j[q]] = s.d[q]
    data = {}
    for j in [0, 4, 7, 8, 101, 202] if num >= 3421 else [0, 4, 7, 8]:
        a = s.graph(*settings[j]) if j < 10 else ties(s, j)
        a.sort_indices()
        x, y = a.nonzero()
        assert not np.any(x == y)
        data[j] = (x.astype(np.int16), y.astype(np.int16), a.data, mat[x, y])
    assert s.n < 32768
    data["xy"] = s.xy
    data["host"] = s.host.astype(np.int16)
    data["type"] = np.array([0, 2, 1], np.int8)[s.t]
    data["size"] = np.nan_to_num(s.a.observed_area_m2.values) + np.nan_to_num(
        s.a.observed_length_m.values
    )
    data["shape"] = sh.get_num_coordinates(s.g)
    tmp = path.with_suffix(".part")
    tmp.write_bytes(pickle.dumps(data, protocol=5))
    tmp.rename(path)
    if num % 100 == 0:
        print(num)


if __name__ == "__main__":
    with Pool(int(sys.argv[1])) as p:
        list(
            p.imap_unordered(
                process,
                map(int, sys.argv[2:]) if len(sys.argv) > 2 else range(len(frame)),
            )
        )
