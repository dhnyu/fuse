"""Read-only localhost Inspector. Only gallery indices and whitelisted model names enter filenames."""

import csv
import gzip
import json
import os
import traceback
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import numpy as np

out = Path(os.environ["OUT"])
report = Path(os.environ["REPORT"])
here = Path(__file__).parent
selected = json.loads((report / "selection.json").read_text())
refs = ["FM-Init", "FM", "G0-equal", "G5", "GS1", "GS2"]
gallery = list(csv.DictReader(open(out / "gallery.csv")))
cols = [
    "G",
    "J",
    "J100",
    "agreement",
    "macroIoU",
    "elevation",
    "correlation",
    "train",
    "ce",
    "hit1",
    "mrr",
    "margin",
    "effective_rank",
    "norm",
    "overlap5",
    "turnover",
    "top1_init",
    "cosine",
    "top5",
    "gap",
]
v = {m: list(csv.DictReader(open(report / f"{m}_validation.csv"))) for m in selected}
fields = list(csv.DictReader(open(out / "main/rows/FM.csv")).fieldnames)
metrics = fields[fields.index("B2") : fields.index("G")]
mem = np.memmap(
    out / "metrics.bin", mode="r", dtype="f", shape=(9000, 9000, len(metrics))
)


def number(x):
    return float(x) if x is not None and x != "" and np.isfinite(float(x)) else None


@lru_cache(400)
def point(m, e):
    row = list(csv.DictReader(open(out / "main/rows" / f"{m}-{e}.csv")))[4]
    assert row["K"] == "5" and row["mode"] == "nonlocal"
    row.update(v[m][e])
    return {k: number(row.get(k)) for k in cols}


def meta():
    histories = {}
    for m in selected:
        a = []
        for e in range(selected[m]["final"] + 1):
            if not (out / "main/rows" / f"{m}-{e}.csv").exists():
                break
            a.append(point(m, e))
        histories[m] = a
    return dict(
        ids=[r["scene_id"] for r in gallery],
        refs=refs,
        selected=selected,
        history=histories,
    )


@lru_cache(48)
def get(m, e):
    if m in refs:
        p = out / f"{m}.npz"
    else:
        assert m in selected and 0 <= e <= selected[m]["final"]
        p = out / "main" / m / f"r{e}.npz"
    with np.load(p) as h:
        return tuple(h[k] for k in ("id", "score", "distance"))


def row(m, e, q, mode, k):
    assert k in (5, 10) and mode in (0, 1) and 0 <= q < 9000
    ids, s, d = get(m, e)
    prev = [] if e <= 0 else get(m, e - 1)[0][mode, q, :k].tolist()
    items = []
    for rank, j in enumerate(ids[mode, q, :k]):
        x = mem[min(q, j), max(q, j)]
        r = dict(zip(metrics, x))
        a = [r["B5"], np.mean([r["Rbuf"], r["axis"], r["R50"]]), r["KDE"]]
        b = [r[t + "4joint"] for t in "BRP"]
        items.append(
            dict(
                i=int(j),
                cos=float(s[mode, q, rank]),
                meters=float(d[mode, q, rank]),
                prev=(prev.index(j) + 1 if j in prev else 0),
                G=number(np.mean(a)),
                J=number(np.nanmean(b)) if np.isfinite(b).any() else None,
                lc=number(r["agreement"]),
                dem=number(r["elevation"]),
                terrain=number(r["correlation"]),
            )
        )
    return dict(m=m, e=e, items=items)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        try:
            u = urlsplit(self.path)
            p = {k: v[0] for k, v in parse_qs(u.query).items()}
            typ = "application/json"
            if u.path == "/":
                data = gzip.compress((here / "index.html").read_bytes())
                typ = "text/html"
            elif u.path == "/tile":
                data = (out / "tiles" / f"{int(p['i'])}.gz").read_bytes()
            elif u.path == "/meta":
                data = gzip.compress(json.dumps(meta(), allow_nan=False).encode())
            elif u.path == "/rows":
                rows = []
                for token in p["list"].split(",")[:330]:
                    m, _, ep = token.partition(":")
                    rows.append(
                        row(m, int(ep or -1), int(p["q"]), int(p["mode"]), int(p["k"]))
                    )
                data = gzip.compress(json.dumps(rows, allow_nan=False).encode())
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", typ + "; charset=utf-8")
            self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(data)))
            self.send_header(
                "Cache-Control",
                "private,max-age=86400" if u.path == "/tile" else "no-store",
            )
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except FileNotFoundError:
            self.send_error(404)
        except Exception:
            traceback.print_exc()
            self.send_error(400)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8911), Handler).serve_forever()
