"""Read-only, loopback viewer for the Seoul panel."""

import gzip
import json
import traceback
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd
import torch
from audit import sim
from bank import O
from compare import coords
from diagnose import network, raw
from learn import seeds
from observations import aggregate, scene, sh, variants
from scene import U, V, blocks, end, free, inputs, names, start, unit
from selection import cpnames, epochs, selected, vector

torch.set_num_threads(1)
models = ["A", "B", "D", "Dp", "Random", "Ext"]
edge, extra_names = json.load(open(U / "extended.json"))
refs = ["G0", "G0-equal", "G1", "G5-Init", "G5", "FM", "FM-Init", *free]
ids = pd.read_csv(O / "evaluation.csv").scene_id.tolist()


@lru_cache(500)
def tile(i, op="original"):
    g, a = scene(i)
    if op == "extended":
        a = [
            np.load(U / "extra_maps" / f"{i}_{j}.npy") + 67 if len(x) else x
            for j, x in enumerate(a)
        ]
    if op in ["S6", "permute"]:
        a = dict(variants(g, a, i))[op]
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


@lru_cache(30)
def arr(p):
    return np.load(p, mmap_mode="r")


def row(m, e, i, r, sc, prev=()):
    return dict(
        model=m,
        e=e,
        items=[
            [
                int(j),
                float(x),
                float(np.linalg.norm(coords[j] - coords[i])),
                prev.index(j) + 1 if j in prev else 0,
            ]
            for j, x in zip(r, sc)
        ],
    )


def results(i, m, s, c, n, mode):
    if m in models:
        d = U / "runs" / f"{m}-{s}"
        ep = epochs(d)[cpnames.index(c)]
        r = arr(selected / (d.name + "_" + c + "_rank.npy"))[mode, i, :n]
        z = vector(d, ep)
    else:
        k = m + ("_0.5" if m in free else "_" + str(s) if m.startswith("G5") else "")
        ep = None
        r = arr(U / "base" / (k + "_rank.npy"))[mode, i, :n]
        z = arr(U / "base" / (k + ".npy"))
    return row(m, ep, i, r, sim(z[r].astype(float), z[i].astype(float)))


def track(i, d):
    a = arr(d / "ids.npy")[:, i]
    z = arr(d / "cos.npy")[:, i]
    return dict(
        rows=[row(d.name, e, i, x, z[e], a[e - 1].tolist()) for e, x in enumerate(a)],
        ce=pd.read_csv(d / "history.csv").ce.tolist(),
        **json.load(open(d / "done")),
    )


@lru_cache(32)
def parts(i, m, s, c):
    if m in free:
        g = arr(U / "base/G0-equal.npy")
        h = arr(U / "base" / (m + "_semantic.npy"))
    else:
        assert m in ["D", "Dp", "Random", "Ext"]
        d = U / "runs" / f"{m}-{s}"
        e = epochs(d)[cpnames.index(c)]
        g = arr(d / "geometry.npy")
        h = arr(d / f"z{e}.npy")

    def score(z):
        v = np.linalg.norm(z, axis=1)
        return (z @ z[i]) / np.maximum(v * v[i], 1e-12), (v > 0).astype(float)

    return *score(g), *score(h)


def weights_row(i, m, s, c, w):
    x, a, y, b = parts(i, m, s, c)
    mass = (1 - w) * a + w * b
    total = ((1 - w) * x + w * y) / np.maximum((mass[i] * mass) ** 0.5, 1e-12)
    total[np.linalg.norm(coords - coords[i], axis=1) < 2000] = -np.inf
    ix = np.argsort(-total, kind="stable")[:5]
    rec = row(m, None, i, ix, total[ix])
    for t, j in zip(rec["items"], ix):
        t.extend([float(x[j]), float(y[j])])
    return rec


@lru_cache(24)
def net_at(k, s, c):
    d = U / "runs" / f"{k}-{s}"
    return network(d, epochs(d)[cpnames.index(c)])


@torch.no_grad()
def perturb(i, m, s, c):
    g, a = scene(i)
    ops = ["original", "permute", "S6"]
    v = dict(variants(g, a, i))
    z, t = [
        torch.tensor(np.stack(x)) for x in zip(*(aggregate(g, v[o], True) for o in ops))
    ]
    g, h = inputs(z.to(torch.complex64))
    t = t.float()
    null = torch.cat(
        [h[:, a:b, 0:1] * h[:, a:b].sum(1, keepdim=True) for a, b in blocks], 1
    )
    if m in models:
        net = net_at(m, s, c)
        x = torch.cat([g, h], 1)
        y = net(x)
        y = torch.cat(
            [
                y,
                net(x[:1], remove="mean"),
                net(torch.cat([g[:1], null[:1]], 1)),
                net(x[:1], remove="geo"),
                net(x[:1], remove="sem"),
            ]
        )
    else:
        assert m == "GS2"
        y = raw(m, g, h, t)
        avg = torch.cat(
            [
                h[:, a:b].sum(1, keepdim=True).expand(-1, b - a, -1) / (b - a)
                for a, b in blocks
            ],
            1,
        )
        y = torch.cat([y, raw(m, g, avg, t)[:1], raw(m, g, null, t)[:1]])
    return (unit(y) @ unit(y)[0]).tolist()


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            path = u.path[1:]
            s = int(q.get("s", 101))
            i = int(q.get("i", 0))
            m = q.get("m", "A")
            c = q.get("e", "best")
            assert s in seeds and 0 <= i < 9000 and c in cpnames
            mime = "application/json"
            if not path or path == "FINAL_REPORT.html":
                mime = "text/html; charset=utf-8"
                data = (
                    V / path if path else Path(__file__).with_name("viewer.html")
                ).read_bytes()
            elif path == "favicon.ico":
                data = b""
            else:
                if path == "meta":
                    val = dict(
                        ids=ids,
                        models=models,
                        refs=refs,
                        names=names + extra_names,
                        start=start,
                        end=end,
                    )
                elif path == "tile":
                    val = tile(i, q.get("op", "original"))
                elif path == "models":
                    val = [
                        results(i, k, s, c, int(q["n"]), int(q["mode"]))
                        for k in m.split(",")
                        if k in refs + models
                    ]
                elif path == "track" and m in models:
                    val = track(i, U / "runs" / f"{m}-{s}")
                elif path == "weight":
                    val = weights_row(i, m, s, c, float(q["w"]))
                elif path == "perturb":
                    val = perturb(i, m, s, c)
                else:
                    return self.send_error(404)
                data = json.dumps(val, allow_nan=False, separators=(",", ":")).encode()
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
    ThreadingHTTPServer(("127.0.0.1", 8907), Handler).serve_forever()
