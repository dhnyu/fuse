import resource
import sys
import time
import warnings
from multiprocessing import Pool

import numpy as np
import pandas as pd
import shapely as sh
from graph import Scene, bits, radii, root, rows, settings
from scipy.sparse import SparseEfficiencyWarning
from scipy.sparse.csgraph import connected_components

warnings.filterwarnings("ignore", category=SparseEfficiencyWarning)


def summary(x, d, n, quant=True):
    cnt = rows(x, n)
    out = {"mean": np.bincount(x, d, minlength=n) / np.maximum(cnt, 1)}
    out["mean"][cnt == 0] = np.nan
    if quant:
        sorted_d = np.r_[d[np.lexsort((d, x))], np.nan]
        for q in [50, 90]:
            m = (cnt - 1) * (q / 100)
            idx = np.where(cnt, cnt.cumsum() - cnt + np.floor(m).astype(int), -1)
            out[str(q)] = sorted_d[idx] + (
                sorted_d[idx + (m % 1 > 0)] - sorted_d[idx]
            ) * (m % 1)
    for k, fn in [("max", np.fmax), ("min", np.fmin)]:
        z = np.full(n, np.nan)
        fn.at(z, x, d)
        out[k] = z
    return out


def measure(num):
    dest = root / "measure" / str(num)
    if dest.exists():
        return
    s = Scene(num)
    s.verify()
    t, n, i, j, d = s.t, s.n, s.i, s.j, s.d
    # Reuse true distances, lazily completing pairs beyond the search envelope.
    mat = np.full((n, n), np.nan, np.float32)
    mat[i, j] = d

    def distances(x, y):
        lack = np.isnan(mat[x, y])
        if lack.any():
            u, v = x[lack], y[lack]
            mat[u, v] = mat[v, u] = sh.distance(s.g[u], s.g[v])
        return mat[x, y], np.hypot(*(s.xy[x] - s.xy[y]).T)

    o = {
        "scene": num,
        "local": np.arange(n),
        "source": s.a.source_entity_id,
        "kind": s.a.kind,
        "inside": s.host >= 0,
        "host": s.host,
        "hosted": rows(s.host[s.host >= 0], n),
        "clip": s.a.is_clipped,
        "border": np.maximum(0, 250 - np.abs(s.xy - s.center).max(1)),
        "size": np.where(t == 0, s.a.observed_area_m2, s.a.observed_length_m),
    }
    for name, q in [("old", s.old), ("all", np.ones(len(i), bool))]:
        u, v, z = i[q], j[q], d[q]
        c = rows(u, n)
        for r in radii:
            o[name + str(r)] = rows(u[z <= r], n)
        for k in [1, 4, 8, 16, 32]:
            idx = c.cumsum() - c + k - 1
            ok = c >= k
            for label, vals in [
                ("d", z[idx[ok]]),
                ("p", np.linalg.norm(s.xy[v[idx[ok]]] - s.xy[ok], axis=1)),
            ]:
                a = np.full(n, np.nan)
                a[ok] = vals
                o[name + label + str(k)] = a
    for r in [0, 1]:
        q = (t[i] == 1) & (t[j] == 1) & (d <= r)
        o["dup" + str(r)] = rows(i[q], n)
    sensitivity = []
    # Off-diagonal topology is always present, regardless of radius and K.
    tx, ty = s.top.nonzero()
    topo = np.zeros((n, n), bool)
    topo[tx, ty] = True
    only = ~topo[i, j]
    for k in [4, 8, 16, 32, 0]:
        q = only & ((s.rank <= k) if k else True)
        u, v, z = i[q], j[q], d[q]
        for r in radii:
            m = z <= r
            x, y = np.r_[u[m], tx], np.r_[v[m], ty]
            deg = rows(x, n)
            div = (rows(x * 3 + t[y], 3 * n).reshape(n, 3) > 0).sum(1)
            mx = np.zeros(n)
            np.maximum.at(mx, x, np.r_[z[m], mat[tx, ty]])
            sensitivity.append(
                {
                    "scene": num,
                    "r": r,
                    "k": k,
                    "n": n,
                    "edges": len(x),
                    "isolated": (deg == 0).sum(),
                    "div": div.sum(),
                    "maxsum": mx.sum(),
                    "farthest": mx.max(initial=0),
                }
            )
    graphs = []
    for id, params in enumerate(settings):
        start = time.perf_counter()
        a = s.graph(*params)
        elapsed = time.perf_counter() - start
        x, y = a.nonzero()
        deg = rows(x, n)
        g = {"degree": deg, "sent": rows(y, n)}
        sn = (a.data & 1) > 0
        selected = s.select(*params)
        g["selected"] = rows(i[selected], n)
        g["sn"] = rows(x[sn], n)
        dt, dr = distances(x, y)
        cc, labs = connected_components(a, directed=False)
        rec = dict(
            scene=num,
            graph=id,
            n=n,
            edges=len(x),
            pairs=a.maximum(a.T).nnz // 2,
            components=cc,
            largest=rows(labs, cc).max(initial=0) / max(n, 1),
            index_s=s.index,
            distance_s=s.distance,
            sort_s=s.sort,
            top_s=s.top_time,
            select_s=elapsed,
            multi=((a.data & (a.data - 1)) != 0).sum(),
            zero=(dt == 0).sum(),
            nodir=(dr == 0).sum(),
            far=((dt <= 5) & (dr >= 100)).sum(),
            cross=(
                (t[x] == 2) & (t[y] == 2) & ((a.data & 8) > 0) & ((a.data & 16) == 0)
            ).sum(),
            maxdegree=deg.max(initial=0),
            hub=deg.argmax() if n else -1,
            **{k: ((a.data & v) > 0).sum() for k, v in bits.items()},
        )
        for h, k in enumerate("BPR"):
            g[k] = rows(x[t[y] == h], n)
            g[k + "sn"] = rows(x[sn & (t[y] == h)], n)
            for l in range(h, 3):
                rec[k + "BPR"[l]] = (
                    ((t[x] == h) & (t[y] == l)) | ((t[x] == l) & (t[y] == h))
                ).sum()
        for key, arr in [("geo", dt), ("rep", dr)]:
            for label, value in summary(x, arr, n, False).items():
                g[key + label] = value
        if id == 0:
            for key, arr in [("sngeo", dt), ("snrep", dr)]:
                for label, value in summary(x[sn], arr[sn], n, False).items():
                    o[key + label] = value
        if id in [7, 8]:
            raw = s.select(params[0], 8, "global")
            rec["lost_global"] = int(
                raw.sum()
                - np.count_nonzero(
                    topo[i[raw], j[raw]]
                    | (s.type_rank[raw] <= np.array([3, 3, 2])[t[j[raw]]])
                )
            )
        reach = a.astype(bool)
        adj = reach.copy()
        prev = 0
        for hop in range(1, 4):
            if hop > 1:
                reach = reach.maximum(reach @ adj)
                reach.setdiag(False)
                reach.eliminate_zeros()
            u, v = reach.nonzero()
            count = rows(u, n)
            key = "h" + str(hop)
            g[key] = count
            g[key + "new"] = count - prev
            prev = count
            g[key + "share"] = count / max(n - 1, 1)
            for l, k in enumerate("BPR"):
                g[key + k] = rows(u[t[v] == l], n)
            g[key + "other"] = rows(u[(s.host[v] >= 0) & (s.host[u] != s.host[v])], n)
            dist, rep = distances(u, v)
            for label, arr in [("d", dist), ("p", rep)]:
                for suffix, value in summary(u, arr, n, id == 0).items():
                    if suffix != "min":
                        g[key + label + suffix] = value
            if id == 0:
                # Jaccard on adjacent anchors, excluding each anchor from its own set.
                common = (
                    np.asarray((reach.astype(np.int32) @ reach.T)[x, y]).ravel()
                    if len(x)
                    else np.array([])
                )
                g[key + "jac"] = np.bincount(
                    x, common / np.maximum(1, count[x] + count[y] - common), minlength=n
                ) / np.maximum(1, deg)
        o.update({str(id) + "_" + k: v for k, v in g.items()})
        rec["rss_MiB"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        graphs.append(rec)
    tab = pd.DataFrame(o)
    tmp = dest.with_suffix(".tmp")
    tab.to_parquet(tmp, index=False, compression="zstd")
    pd.DataFrame(graphs).to_csv(dest.with_suffix(".csv"), index=False)
    pd.DataFrame(sensitivity).to_csv(dest.with_suffix(".grid"), index=False)
    tmp.rename(dest)
    print(num, n, graphs[0]["edges"])


if __name__ == "__main__":
    with Pool(int(sys.argv[1])) as pool:
        list(pool.imap_unordered(measure, list(map(int, sys.argv[2:])) or range(2421)))
