import gzip
import json
import pickle
import traceback
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import bank
import numpy as np
import pandas as pd
import shapely as sh
import torch
import viewer as old
from assess import Y, cp, epochs
from audit import sim, unit
from observations import aggregate, mapping
from relations import actual, fixed, geo, valid, xy
from run_obj import O, U, X, models, seeds
from scene import blocks, names
from viewer import arr, ids, row, tile, track

refs = [
    "O0",
    "FM",
    "FM-Init",
    "G0-equal",
    "G5",
    "GS0",
    "GS1",
    "GS2",
    "Null",
    "A",
    "B",
    "D",
    "Dp",
]
cache = np.memmap(X / "spatial.bin", mode="r", dtype="f", shape=(9000, 9000, 22))


def results(i, m, s, c, n, mode):
    alias = m
    if m == "O0":
        m, c = "O1", "init"
    if m in models:
        d = X / "runs" / f"{m}-{s}"
        ep = epochs(d)[cp.index(c)]
        r = arr(X / "selected" / (d.name + "_" + c + "_rank.npy"))[mode, i, :n]
        z = arr(d / f"z{ep}.npy")
        out = row(alias, ep, i, r, sim(z[r].astype(float), z[i].astype(float)))
    else:
        out = old.results(i, m, s, "best", n, mode)
    for item in out["items"]:
        a = cache[min(i, item[0]), max(i, item[0])]
        item.extend(
            [
                float(np.nanmean([a[1], np.nanmean(a[3:6]), a[6]])),
                float(np.nanmean(a[[9, 14, 19]])),
            ]
        )
    return out


@lru_cache(512)
def trainmap(i, v):
    c = xy[i]
    if v:
        g, _, sets = bank.sample(bank.around(c), "training", i, "S1", v - 1)
        box = sh.box(*(c - 510), *(c + 510))
        a = [
            labels[j][np.sort(bank.trees[j].query(box))[sorted(idx)]]
            for j, idx in enumerate(sets)
        ]
    else:
        g = []
        a = []
        for j, x in enumerate(raw.get(train_ids[i], [None] * 3)):
            w, _, attr = x if x else ([], [], np.array([], int))
            g.append(sh.transform(sh.from_wkb(w), lambda p: p - c))
            a.append(mapping[j][attr])
    assert np.allclose(
        aggregate(g, a, False)[0], arr(U / "training_bank.npy")[i, v], atol=1e-6
    )
    ret = []
    for j, h in enumerate(g):
        group = []
        for k in np.unique(a[j]):
            y = h[a[j] == k]
            if j == 2:
                obj = np.round(sh.get_coordinates(y) * [1, -1] + 250, 1).tolist()
            else:
                parts, idx = sh.get_parts(y, return_index=True)
                if not j:
                    rings, ix = sh.get_rings(
                        sh.orient_polygons(parts), return_index=True
                    )
                    parts = rings
                    idx = idx[ix]
                z, q = sh.get_coordinates(parts, return_index=True)
                lines = np.split(
                    np.round(z * [1, -1] + 250, 1), np.where(np.diff(q))[0] + 1
                )
                obj = [l.tolist() for l in lines]
            group.append([int(k), obj])
        ret.append(group)
    return ret


def probe(d, e, i, live):
    if live:
        i, v, r, t, p, y, g = actual(d, e)
        t, p, y, g = [np.bincount(r, weights=u, minlength=2421) for u in (t, p, y, g)]
    else:
        v = 1
        _, _, t, p, y, g = fixed(d, e, [i])
        t, p, y, g = t[0], p[0], y[0], g[0]
    init = arr(d / "t0.npy")[:, 0]
    base = init @ init[i]
    base[~valid[i]] = -np.inf

    def top(z):
        return np.argsort(-z)[:5].tolist()

    ranks = [top(x) for x in [t, p, base]]
    return dict(
        i=i,
        v=v,
        ranks=ranks,
        values={
            j: [float(x[j]) for x in (t, p, y, g)] + geo[i, j].tolist()
            for j in set(sum(ranks, []))
        },
    )


def lookup(d, e, j):
    a, b = blocks[j]

    def mat(n):
        x = unit(
            torch.load(d / f"{n}.pt", map_location="cpu")["lookup"].numpy()[a : b - 3]
        )
        return x @ x.T

    return dict(labels=names[a : b - 3], x=mat(e).tolist(), init=mat(0).tolist())


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        path = u.path[1:]
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            s = int(q.get("s", 101))
            i = int(q.get("i", 0))
            m = q.get("m", "O1")
            c = q.get("e", "best")
            e = int(q.get("at", 0))
            assert s in seeds and 0 <= i < 9000 and c in cp and 0 <= e <= 200
            mime = "application/json"
            if path in ("", "FINAL_REPORT.html"):
                mime = "text/html; charset=utf-8"
                data = (
                    Y / path if path else Path(__file__).with_name("index.html")
                ).read_bytes()
            elif path in ("FINAL_REPORT.md", "REPRODUCIBILITY.md"):
                mime = "text/plain; charset=utf-8"
                data = (Y / path).read_bytes()
            elif path == "favicon.ico":
                data = b""
            elif path.endswith(".csv") and path in [f.name for f in Y.glob("*.csv")]:
                data = (Y / path).read_bytes()
                mime = "text/csv"
            else:
                if path == "meta":
                    val = dict(
                        ids=ids,
                        models=models,
                        refs=refs,
                        names=names,
                        training=train_ids,
                    )
                elif path == "tile":
                    val = tile(i)
                elif path == "train":
                    v = int(q.get("v", 0))
                    assert 0 <= v <= 8 and i < 2421
                    val = trainmap(i, v)
                elif path == "models":
                    val = [
                        results(i, k, s, c, int(q["n"]), int(q["mode"]))
                        for k in m.split(",")
                        if k in refs + models
                    ]
                elif m in models:
                    d = X / "runs" / f"{m}-{s}"
                    if path == "track":
                        val = track(i, d)
                    elif path == "rel" and i < 2421 and m != "O6":
                        val = probe(d, e, i, q.get("live") == "1" and e > 0)
                    elif path == "lookup":
                        val = lookup(d, e, int(q["type"]))
                    else:
                        return self.send_error(404)
                else:
                    return self.send_error(404)
                data = (
                    json.dumps(val, separators=(",", ":"))
                    .replace("NaN", "null")
                    .encode()
                )
            payload = gzip.compress(data, compresslevel=1)
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            traceback.print_exc()
            self.send_error(400)


if __name__ == "__main__":
    train_ids = pd.read_csv(O / "training.csv").scene_id.tolist()
    raw = {}
    train_set = set(train_ids)
    for f in (U / "parts").glob("*.tar"):
        raw.update(
            {k: v for k, v in pickle.load(open(f, "rb")).items() if k in train_set}
        )
    bank.extra()
    labels = [
        mapping[j][pd.read_pickle(U / (k + ".pkl")).code.values]
        for j, k in enumerate("BRP")
    ]
    ThreadingHTTPServer(("127.0.0.1", 8908), Handler).serve_forever()
