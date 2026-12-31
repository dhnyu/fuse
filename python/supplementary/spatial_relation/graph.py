"""Rows receive from columns, as in FM. All distances in EPSG:5186 metres."""

import os
import pickle
import time
from pathlib import Path

import numpy as np
import pandas as pd
import shapely as sh
from scipy.sparse import csr_matrix

root = Path(os.environ["REL"])
scenes = pd.read_csv(root / "scenes.csv")
settings = [
    (100, 16, "old"),
    (100, 16, "sym"),
    (100, 16, "global"),
    (50, 16, "global"),
    (50, 8, "global"),
    (25, 8, "global"),
    (25, 4, "global"),
    (50, 8, "type"),
    (25, 8, "type"),
]
bits = {"SN": 1, "CNT": 2, "WIT": 4, "INT": 8, "CON": 16}
radii = [10, 25, 50, 75, 100, 150]


def rows(i, n):
    return np.bincount(i, minlength=n)


def rank(i, n):
    return np.arange(len(i)) + 1 - (rows(i, n).cumsum() - rows(i, n))[i]


class Scene:
    def __init__(self, num, root=root, scenes=scenes):
        self.num = num
        self.center = scenes.loc[num, ["center_x", "center_y"]].to_numpy(float)
        a, e, road = pickle.loads((root / "input" / str(num)).read_bytes())
        self.a = a
        n = self.n = len(a)
        assert (
            np.array_equal(a.local_entity_id, np.arange(n))
            and a.scene_id.eq(scenes.scene_id[num]).all()
        )
        g = self.g = sh.from_wkb(a.observed_geometry.values)
        self.xy = a[["observed_center_x_5186", "observed_center_y_5186"]].to_numpy(
            float
        )
        t = self.t = np.searchsorted(list("BPR"), a.kind.values.astype(str))
        start = time.perf_counter()
        tree = sh.STRtree(g)
        bounds = sh.bounds(g) + [-150, -150, 150, 150]
        i, j = tree.query(sh.box(*bounds.T))
        i, j = i[i < j], j[i < j]
        self.index = time.perf_counter() - start
        start = time.perf_counter()
        d = sh.distance(g[i], g[j])
        self.distance = time.perf_counter() - start
        start = time.perf_counter()
        ok = d <= 150
        i, j, d = i[ok], j[ok], d[ok]
        i, j, d = np.r_[i, j], np.r_[j, i], np.r_[d, d]
        order = np.lexsort((j, np.rint(d / 1e-9), i))
        self.i, self.j, self.d = i[order], j[order], d[order]
        self.rank = rank(self.i, n)
        self.sort = time.perf_counter() - start
        start = time.perf_counter()
        b, p = np.where(t == 0)[0], np.where(t == 1)[0]
        host = self.host = np.full(n, -1)
        if len(b) and len(p):
            u, v = sh.STRtree(g[b]).query(g[p], predicate="within")
            u, v = p[u], b[v]
            seq = np.lexsort(
                (v, a.source_entity_id.values[v], a.observed_area_m2.values[v], u)
            )
            first = np.unique(u[seq], return_index=True)[1]
            host[u[seq[first]]] = v[seq[first]]
        inside = np.where(host >= 0)[0]
        physical = (d == 0) & (t[i] != 1) & (t[j] != 1)
        x, y = i[physical], j[physical]
        self.top = csr_matrix(
            (
                np.repeat(
                    np.array([8, 2, 4], np.uint8), [len(x), len(inside), len(inside)]
                ),
                (np.r_[x, host[inside], inside], np.r_[y, inside, host[inside]]),
            ),
            shape=(n, n),
        )
        con = set()
        for _, s in road[
            (
                np.abs(
                    road[["original_node_x_5186", "original_node_y_5186"]].values
                    - self.center
                )
                <= 250
            ).all(1)
        ].groupby("original_node_id"):
            ids = set(s.road_local_entity_id)
            con.update((u, v) for u in ids for v in ids if u != v)
        if con:
            x, y = np.array(sorted(con)).T
            self.top += csr_matrix(
                (np.full(len(x), 16, np.uint8), (x, y)), shape=(n, n)
            )
        self.top.sort_indices()
        self.top_time = time.perf_counter() - start
        self.saved = e
        self.old = (host[self.i] < 0) & (host[self.j] < 0)
        self.old_rank = np.zeros(len(i), np.int32)
        self.old_rank[self.old] = rank(self.i[self.old], n)
        self.type_rank = np.zeros(len(i), np.int32)
        for k in range(3):
            q = t[self.j] == k
            self.type_rank[q] = rank(self.i[q], n)

    def select(self, r, k, mode):
        valid = self.d <= r
        if mode == "old":
            valid &= self.old & ((self.old_rank <= k) if k else True)
        elif mode == "type":
            valid &= self.type_rank <= np.array([3, 3, 2])[self.t[self.j]]
        elif k:
            valid &= self.rank <= k
        return valid

    def graph(self, r, k, mode):
        v = self.select(r, k, mode)
        sn = csr_matrix(
            (np.ones(v.sum(), np.uint8), (self.i[v], self.j[v])), shape=self.top.shape
        )
        if mode in ("old", "sym"):
            sn = sn.maximum(sn.T)
        a = sn + self.top
        a.sort_indices()
        return a

    def verify(self):
        a = self.graph(*settings[0])
        e = self.saved
        x, y = a.nonzero()
        assert (
            np.array_equal(x, e.source_local_entity_id)
            and np.array_equal(y, e.destination_local_entity_id)
            and np.array_equal(a.data, e.relation_mask)
        ), self.num
        valid = self.select(*settings[0])
        order = np.lexsort((self.j[valid], self.i[valid]))
        m = e.sn_source_rank.notna()
        assert np.array_equal(self.old_rank[valid][order], e.sn_source_rank[m]), (
            self.num
        )
        assert np.allclose(self.d[valid][order], e.distance_m[m], rtol=0, atol=1e-8)
