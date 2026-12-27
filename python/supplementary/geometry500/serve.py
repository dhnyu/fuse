import json
import os
import pickle
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import numpy as np
import pandas as pd
import shapely as sh

W = Path(os.environ["W"])
F = Path(os.environ["F"])
panel = pd.read_csv(W / "evaluation.csv")
xy = panel[["center_x", "center_y"]].values
raw = pickle.load(open(W / "evaluation.wkb", "rb"))
samples = pickle.load(open(W / "examples.pkl", "rb"))
changes = pd.read_csv(W / "sensitivity.csv")
changes = (
    changes[changes.test.str.startswith(("P3", "P4", "P5"))]
    .groupby(["row", "test", "model"])
    .sensitivity.mean()
)
models = list(pd.read_csv(F / "representation.csv").model.unique())
keys = {p.stem for p in (W / "vectors").glob("*.npy")}


@lru_cache(72)
def load(name, k):
    return np.load(W / name / (k + ".npy"), mmap_mode="r")


@lru_cache(256)
def tile(i, test=""):
    obj = []
    for j, g in enumerate(raw[i] if not test else samples[i][test]):
        gs = sh.get_parts(sh.from_wkb(g))
        if j == 0:
            gs = sh.get_rings(sh.orient_polygons(gs))
        z, idx = sh.get_coordinates(gs, return_index=True)
        z = np.round((z - xy[i]) * [1, -1] + 250, 2)
        obj.append(
            z.tolist()
            if j == 2
            else [
                a.tolist() for a in np.split(z, np.where(np.diff(idx))[0] + 1) if len(a)
            ]
        )
    return json.dumps(obj, separators=(",", ":")).encode()


class Handler(BaseHTTPRequestHandler):
    def send(self, data, content):
        self.send_response(200)
        self.send_header("Content-Type", content)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        url = urlparse(self.path)
        p = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/":
            return self.send(
                Path(__file__).with_name("viewer.html").read_bytes(),
                "text/html;charset=utf-8",
            )
        if url.path == "/meta":
            return self.send(
                json.dumps(
                    dict(
                        samples=list(map(int, samples)),
                        models=models,
                        ids=list(panel.scene_id),
                        counts=np.load(W / "counts.npy")[:, :3].tolist(),
                        examples=pd.read_csv(F / "examples.csv").row.tolist(),
                    )
                ).encode(),
                "application/json",
            )
        if url.path == "/favicon.ico":
            return self.send(b"", "image/png")
        f = Path(url.path.lstrip("/"))
        if (
            len(f.parts) == 1
            and f.suffix in (".html", ".md", ".csv", ".zip", ".json")
            and (F / f).is_file()
        ):
            import mimetypes

            return self.send((F / f).read_bytes(), mimetypes.guess_type(str(f))[0])
        try:
            i = int(p["i"])
            assert 0 <= i < len(raw)
            if url.path == "/map":
                return self.send(tile(i), "application/json")
            if url.path == "/change":
                test = p["test"]
                assert i in samples and test in samples[i] and test != "roadbase"
                out = dict(
                    scores=changes.loc[i, test].to_dict(),
                    before=json.loads(
                        tile(i, "roadbase" if test.startswith("P3") else "")
                    ),
                    after=json.loads(tile(i, test)),
                )
                return self.send(json.dumps(out).encode(), "application/json")
            if url.path == "/search":
                mode = int(p["mode"])
                assert mode in (0, 1)
                rows = []
                for name in p["models"].split(","):
                    assert name in models
                    k = name + "_" + p["seed"]
                    if k not in keys:
                        k = name + "_0"
                    assert k in keys
                    z = load("vectors", k)
                    ix = load("ranks", k)[mode, i]
                    hits = [
                        dict(
                            i=int(j),
                            cos=float(z[i] @ z[j]),
                            km=np.linalg.norm(xy[i] - xy[j]) / 1000,
                        )
                        for j in ix
                    ]
                    rows.append(dict(name=name, hits=hits, zero=not z[i].any()))
                return self.send(json.dumps(rows).encode(), "application/json")
        except (KeyError, ValueError, AssertionError):
            return self.send_error(400)
        self.send_error(404)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 8905), Handler).serve_forever()
