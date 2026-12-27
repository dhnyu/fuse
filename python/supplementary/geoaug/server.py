"""Local inspection of stored ranks. Scene indices match the original gallery."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs
from functools import lru_cache
from pathlib import Path
import gzip
import json
import mimetypes
import bank as b
from bank import A, O, T, np, pd, sh, pickle, ft, features
from audit import unit, sim
from compare import top

models = "G3 G5 G6 G7 G8 G9 G10".split()
seeds = [152973715, 101, 202]
refs = [
    "G0",
    "G0-equal",
    "G1",
    "G3-Init",
    "FM-Init",
    "FM",
    "G2",
    "G4-Z",
    "G4-Q",
    "G3-old",
]
xy = pd.read_csv(O / "evaluation.csv")
ids = list(xy.scene_id)
coords = xy[["center_x", "center_y"]].values
raw = pickle.load(open(O / "evaluation.wkb", "rb"))
old = pickle.load(open(A / "evaluation.a0", "rb"))
cached = np.load(O / "evaluation.npy", mmap_mode="r")
new = np.load(A / "evaluation.npy", mmap_mode="r")


def root(m, s):
    assert m in models and s in seeds
    return A / "runs" / f"{m}-{s}"


@lru_cache(24)
def run(m, s):
    d = root(m, s)
    return (
        np.load(d / "emb.npy", mmap_mode="r"),
        np.load(d / "nn.npy", mmap_mode="r"),
        json.loads((d / "done").read_text())["best"],
        pd.read_csv(d / "history.csv").ce.tolist(),
    )


@lru_cache(48)
def ref(m, s):
    assert m in refs and s in seeds
    tag = f"{'G3' if m == 'G3-old' else m}_{0 if m in ['G0', 'G0-equal', 'G1', 'FM', 'FM-Init'] else s}.npy"
    return tuple(np.load(O / k / tag, mmap_mode="r") for k in ["vectors", "ranks"])


def results(i, s, m, e, mode, n):
    if m in models:
        a, ii, best, ce = run(m, s)
        ep = best if e == "best" else int(e)
        z = a[ep]
        jj = ii[ep, i]
        if not mode:
            u = unit(z.astype(float))
            score = u @ u[i]
            score[i] = -np.inf
            jj = top(score[None])[0]
        prev = list(ii[ep - 1, i, :5]) if ep and mode else []
    else:
        z, ii = ref(m, s)
        jj = ii[mode, i]
        prev = []
        ep = None
    return dict(
        model=m,
        e=ep,
        items=[
            [
                int(j),
                float(sim(z[i].astype(float), z[j].astype(float))),
                float(np.linalg.norm(coords[i] - coords[j])),
                prev.index(j) + 1 if j in prev else 0,
            ]
            for j in jj[:n]
        ],
    )


def path(g):
    obj = []
    for j, v in enumerate(g):
        gs = sh.get_parts(v)
        if j == 0:
            gs = sh.get_rings(sh.orient_polygons(gs))
        z, idx = sh.get_coordinates(gs, return_index=True)
        z = np.round(z * [1, -1] + 250, 2)
        obj.append(
            z.tolist()
            if j == 2
            else [
                a.tolist() for a in np.split(z, np.where(np.diff(idx))[0] + 1) if len(a)
            ]
        )
    return obj


def center(g, i):
    return [sh.transform(sh.from_wkb(x), lambda v: v - coords[i]) for x in g]


@lru_cache(512)
def tile(i):
    return path(center(raw[i], i))


@lru_cache(60)
def views(i, k, d):
    assert k in ["A0", "A1", "A2", "A3", "A4", "A5", "S1", "S2", "S3"] and d in (
        0,
        5,
        10,
        15,
        20,
    )
    src = b.around(coords[i])
    sets = b.draw(src, None, "base")[2]
    gs = [center(raw[i], i)]
    meta = [{}]
    zz = [cached[i, 0]]
    for h in range(2):
        if k == "A0":
            g = center(old[i][h], i)
            m = {"kind": "A0"}
        else:
            g, m, u = b.sample(
                src, "evaluation", i, k, h, d if k.startswith("A") else None
            )
            m.update(
                inflow=sum(len(x - y) for x, y in zip(u, sets)),
                outside=path(
                    [
                        v[[p for p, t in enumerate(sorted(x)) if t not in y]]
                        for v, x, y in zip(g, u, sets)
                    ]
                ),
            )
        z = ft(g)
        if k == "A0":
            assert np.allclose(z, cached[i, h + 1])
        if k.startswith("S"):
            assert np.allclose(z, new[i, int(k[1]) - 1, h])
        zz.append(z)
        gs.append(g)
        meta.append(m)
    x = features(np.stack(zz))
    for j, (g, m, z) in enumerate(zip(gs, meta, zz)):
        m.update(
            geometry=path(g),
            count=list(map(len, g)),
            mass=(z[:, 0].real * [250000, 500, 1]).tolist(),
            scores=[],
        )
        for h in range(j):
            m["scores"].append(
                [
                    float(sim(x[j], x[h])),
                    *sim(x[j].reshape(3, -1), x[h].reshape(3, -1)).tolist(),
                ]
            )
    return meta


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        p = {k: v[0] for k, v in parse_qs(url.query).items()}
        i = int(p.get("i", 0))
        s = int(p.get("s", seeds[0]))
        m = p.get("m", "G5")
        if not 0 <= i < 9000 or s not in seeds:
            return self.send_error(400)
        mime = "application/json"
        if url.path == "/":
            data = Path(__file__).with_name("viewer.html").read_bytes()
            mime = "text/html"
        elif url.path == "/meta":
            data = dict(seeds=seeds, models=models, refs=refs, ids=ids)
        elif url.path == "/tile":
            data = tile(i)
        elif url.path == "/views":
            data = views(i, m, int(p.get("d", 0)))
        elif url.path == "/track":
            if m not in models:
                return self.send_error(400)
            z, j, best, ce = run(m, s)
            data = dict(
                best=best, ce=ce, rows=[results(i, s, m, t, 1, 5) for t in range(201)]
            )
        elif url.path == "/models":
            names = m.split(",")
            ep = p.get("e", "best")
            if not set(names) <= set(models + refs) or ep not in ["0", "200", "best"]:
                return self.send_error(400)
            data = [results(i, s, k, ep, int(p["mode"]), int(p["n"])) for k in names]
        elif url.path == "/favicon.ico":
            data = b""
        else:
            f = Path(url.path[1:])
            if (
                len(f.parts) == 1
                and f.suffix in [".md", ".csv", ".zip", ".html", ".json"]
                or len(f.parts) == 2
                and f.parts[0] == "figures"
                and f.suffix in [".png", ".jpg"]
            ) and (T / f).is_file():
                data = (T / f).read_bytes()
                mime = mimetypes.guess_type(str(f))[0]
            else:
                return self.send_error(404)
        if not isinstance(data, bytes):
            data = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
        zipped = (
            "gzip" in self.headers.get("Accept-Encoding", "")
            and len(data) > 2048
            and len(data) < 10000000
        )
        if zipped:
            data = gzip.compress(data, compresslevel=2)
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        if zipped:
            self.send_header("Content-Encoding", "gzip")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass


if __name__ == "__main__":
    b.extra()
    ThreadingHTTPServer(("127.0.0.1", 8906), Handler).serve_forever()
