"""One loopback-only inspector for evaluation GIS, reconstructions and training."""

import json
import os
import sys
import traceback
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import numpy as np
import pandas as pd
import shapely as sh
import torch
import torch.nn.functional as F
from data import frame, ip, kinds, load, move, raw, root, take, w
from encoder import fields
from evaluate import dem, invert, nums, predict, restore
from objective import config as cfg
from panel import indices, legacy, metadata, modern, path, stages
from probe import models, raw_features
from reference import forward, network, subset
from retrieval import geometry

if os.getenv("ED"):
    import inspector_dims
if os.getenv("CF"):
    import lens

scenes = frame("evaluation")
centers = scenes[["center_x", "center_y"]].values
meta = json.loads((root / "preprocessing.json").read_text())
meta["wave"] = torch.logspace(1, 3, 16).tolist()
best = {v: load(root / v / "encoder.pt")["epoch"] for v in modern}


@lru_cache
def dataset(k):
    return (
        raw("evaluation", k),
        metadata("evaluation", k),
        np.load(w / f"meta/{k}_source.npy", mmap_mode="r"),
        indices("evaluation", k)["ix"][: cfg["gallery"]],
    )


@lru_cache(maxsize=4)
def original(v):
    return network(v)


@lru_cache(maxsize=8)
def ae(v, ep):
    return restore(v, ep, "cpu")


@lru_cache(maxsize=12)
def gallery(v, k, ep, stage):
    a, _, _, idx = dataset(k)
    if v in legacy or (v != "Raw" and ep in (0, best[v[:2]])):
        model = v if v in legacy else v[:2] + ("-0" if ep == 0 else "")
        z = load(path(model, "evaluation", k))[stage][: len(idx)]
    else:
        b = move(take(a, idx), "cpu")
        z = (raw_features(b, k, meta) if v == "Raw" else ae(v[:2], ep)[0].encode_type(k, b))[stage]
    return F.normalize(z)


def paths(k, row, origin):
    g = geometry(k, row)
    if k == "B":
        parts = [ring for p in sh.get_parts(g) for ring in sh.get_rings(p)]
    else:
        parts = sh.get_parts(g)
    return [(sh.get_coordinates(p) - origin).round(3).tolist() for p in parts]


def label(key, i):
    t = meta["vocab"][key]["keys"]
    return t[int(i)] if 0 <= i < len(t) else None


def attrs(k, b):
    x = {
        "xy": b["xy"][0].tolist(),
        "lc": b["bg"][0, :22].tolist(),
        "category": {key: label(key, i) for key, i in zip(fields[k], b["cat"][0])},
        "numeric": {},
    }
    for j, key in enumerate(dem):
        x["numeric"][key] = invert(b["bg"][0, j + 23], key, meta).item()
    for j, key in enumerate(nums[k]):
        x["numeric"][key] = (
            None
            if b["num"].shape[1] > len(nums[k]) and b["num"][0, j + len(nums[k])]
            else invert(b["num"][0, j], key, meta).item()
        )
    if k != "P":
        mag, c, s = b["geo"][0].chunk(3)
        x.update(mag=mag.tolist(), phase=torch.atan2(s, c).tolist())
    return x


def info(k, i):
    a, tab, src, _ = dataset(k)
    r = tab[i]
    b = attrs(k, take(a, slice(i, i + 1)))
    b.pop("mag", None)
    b.pop("phase", None)
    return dict(
        **b,
        id=int(a["local"][i]),
        row=int(i),
        source=src[r["source"]].decode(),
        scene=scenes.scene_id[r["scene"]],
        size=float(r["size"]) if k != "P" else None,
        angle=float(r["angle"]) if k != "P" and np.isfinite(r["angle"]) else None,
        paths=paths(k, r, [r["cx"], r["cy"]]),
    )


def find(k, p):
    a, t, src, idx = dataset(k)
    if p.get("random"):
        return int(np.random.randint(len(t)))
    if p.get("source"):
        key = p["source"].encode()
        j = np.searchsorted(src, key)
        if j >= len(src) or src[j] != key:
            raise ValueError("원천 ID를 찾지 못했습니다.")
        return int(np.where(t["source"] == j)[0][0])
    if p.get("scene"):
        s = p["scene"]
        j = int(s) if s.isdigit() else int(np.where(scenes.scene_id == s)[0][0])
        lo, hi = np.searchsorted(t["scene"], [j, j + 1])
        if p.get("id"):
            return lo + int(np.where(a["local"][lo:hi].numpy() == int(p["id"]))[0][0])
        if lo == hi:
            raise ValueError("이 장면에 해당 유형이 없습니다.")
        return int(lo)
    return int(p.get("row", idx[0]))


@lru_cache(maxsize=3)
def single(i):
    start = i // 32 * 32
    x, g = load(ip / f"eval/{start:05d}.pt")
    return subset(x, g, torch.arange(len(x["scene_ids"])) == i - start)


@torch.inference_mode()
def query(p):
    k = p["k"]
    stage = p["stage"]
    count = min(max(1, int(p["count"])), 20)
    if stage not in stages + ["context"] or k not in kinds:
        raise ValueError("선택 오류")
    if k == "P" and stage == "geometry":
        raise ValueError("POI 기하는 정의되지 않습니다.")
    a, t, _src, idx = dataset(k)
    i = find(k, p)
    if not 0 <= i < len(t):
        raise ValueError("객체 범위 오류")
    s = int(t[i]["scene"])
    b = move(take(a, slice(i, i + 1)), "cpu")
    lo, hi = np.searchsorted(t["scene"], [s, s + 1])
    scene = [(j, paths(k, t[j], centers[s])) for j in range(lo, hi)]
    ok = (np.linalg.norm(centers[t["scene"][idx]] - centers[s], axis=1) >= 2000) & (
        t["source"][idx] != t[i]["source"]
    )
    if os.getenv("ED") and p.get("mode"):
        return inspector_dims.compare(sys.modules[__name__], p, k, i, scene, ok)
    res = []
    for v in p.get("models", "").split(","):
        if v not in models or (stage == "context" and v not in legacy):
            continue
        ep = None
        rec = None
        if v == "Raw":
            z = raw_features(b, k, meta)[stage]
        elif v in legacy:
            x, g = single(s)
            assert x["scene_ids"] == [scenes.scene_id[s]]
            row = torch.where(x["entities"]["local_entity_id"] == int(a["local"][i]))[0]
            assert len(row) == 1 and torch.allclose(x["entities"]["relative_position_m"][row], b["xy"])
            z = forward(original(v), x, g)[stage][row]
        else:
            ep = 0 if "-" in v else best[v] if p["epoch"] == "best" else int(p["epoch"])
            if ep < 0 or ep > 60:
                raise ValueError("Epoch 범위 오류")
            net, dec = ae(v[:2], ep)
            z = net.encode_type(k, b)[stage]
            rec = attrs(k, predict(k, b, net, dec))
            if k == "P":
                rec["category"]["CLASS_L6"] = None
        sim = (gallery(v, k, ep, stage) @ F.normalize(z)[0]).numpy()
        rank = np.argsort(np.where(ok, -sim, np.inf), kind="stable")[:count]
        res.append(
            {
                "model": v,
                "ep": ep,
                "rec": rec,
                "neighbors": [dict(**info(k, int(idx[j])), score=float(sim[j])) for j in rank],
            }
        )
    return {
        "original": attrs(k, b),
        "query": info(k, i),
        "scene": scene,
        "results": res,
        "n": int(ok.sum()),
    }


def dash():
    def rows(a):
        return json.loads(a.to_json(orient="records", double_precision=7))

    return {
        "history": {v: rows(pd.read_csv(root / v / "history.csv")) for v in modern},
        "best": best,
        "cost": rows(pd.read_csv(root / "cost.csv")),
        "probe": rows(
            pd.concat([pd.read_csv(root / f"probe_{k}.csv") for k in kinds]).query('group=="all"')
        ),
    }


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urlsplit(self.path)
        try:
            if u.path == "/":
                body = Path(__file__).with_name("index.html").read_bytes()
                if os.getenv("ED"):
                    body = body.replace(
                        b"/* study-controls */",
                        Path(inspector_dims.__file__).with_name("study.js").read_bytes()
                        + (
                            b"\n" + Path(lens.__file__).with_name("lens.js").read_bytes()
                            if os.getenv("CF")
                            else b""
                        ),
                    )
                if os.getenv("REL"):
                    body = body.replace(
                        b"/* spatial-controls */",
                        Path(os.environ["SR"], "spatial.js").read_bytes(),
                    )
                if os.getenv("CX"):
                    body = body.replace(
                        b"/* context-controls */",
                        Path(os.environ["CT"], "context.js").read_bytes(),
                    )
                mime = "text/html"
            elif u.path == "/context" and os.getenv("CX"):
                import context_view

                body = json.dumps(
                    context_view.query({k: t[0] for k, t in parse_qs(u.query).items()}),
                    ensure_ascii=False,
                    allow_nan=False,
                ).encode()
                mime = "application/json"
            elif u.path == "/spatial" and os.getenv("REL"):
                import spatial_view

                body = json.dumps(
                    spatial_view.query({k: t[0] for k, t in parse_qs(u.query).items()}),
                    allow_nan=False,
                    ensure_ascii=False,
                ).encode()
                mime = "application/json"
            elif u.path == "/audit" and os.getenv("CF"):
                body = (lens.root / "dashboard.json").read_bytes()
                mime = "application/json"
            elif u.path == "/study" and os.getenv("ED"):
                body = json.dumps(inspector_dims.dashboard(), allow_nan=False).encode()
                mime = "application/json"
            elif u.path in ["/api", "/dash"]:
                payload = (
                    dash()
                    if u.path == "/dash"
                    else query({k: t[0] for k, t in parse_qs(u.query).items()})
                )
                body = json.dumps(payload, allow_nan=False).encode()
                mime = "application/json"
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (ConnectionResetError, BrokenPipeError):
            pass
        except (IndexError, KeyError, ValueError, RuntimeError, AssertionError) as exc:
            traceback.print_exc()
            self.send_response(400)
            self.end_headers()
            self.wfile.write(str(exc).encode())


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", int(os.environ.get("FUSE_PORT", "8953"))), Handler).serve_forever()
