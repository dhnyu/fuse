"""Integrated live inference. All panel choices resolve to explicit run/epoch files."""

import json
import pickle
from functools import lru_cache

import numpy as np
import pandas as pd
import shapely as sh
import torch
from batches import Data, config, key, meta
from common_dims import classes
from data import root, w
from inputs import array, fields, mask, seed
from links import base, frame, offset
from network import depths
from predict import artifacts, panel_file
from runtime import load_model, panels, states
from search_context import labels, order, unit
from spatial_view import paths, raster, records
from taxonomy import paths as hierarchy
from torch.nn import functional as F


@lru_cache
def ids(s, k):
    if s == "evaluation":
        codes = np.load(w / f"meta/{k}.npy", mmap_mode="r")["source"]
        src = np.load(w / f"meta/{k}_source.npy", mmap_mode="r")
        return codes, src
    return pd.factorize(
        pd.read_parquet(
            root / f"{s}_{k}.parquet", columns=["source_entity_id"]
        ).source_entity_id
    )


@lru_cache
def lookup(s):
    return labels(s), mask(s), np.concatenate(panels(s))


@lru_cache(maxsize=60)
def gis(s, j):
    a = pickle.loads((base / "input" / str(offset[s] + j)).read_bytes())[0]
    return a, sh.from_wkb(a.observed_geometry.values)


def attr(x):
    ks = {
        "B": ["A9", "A11", "observed_area_m2"],
        "R": ["ROAD_RANK", "ROAD_TYPE", "LANES", "observed_length_m"],
        "P": ["path"],
    }
    return " · ".join(
        str(round(x[k], 2) if isinstance(x[k], float) else x[k])
        for k in ks[x.kind]
        if pd.notna(x[k])
    )


def where(s, id):
    ptr = array(s, "ptr")
    j = int(np.searchsorted(ptr, id, "right") - 1)
    return j, int(id - ptr[j])


def resolve(s, p):
    ptr = array(s, "ptr")
    y, _ms, pool = lookup(s)
    t = array(s, "t")
    k = p.get("kind", "P")
    if p.get("source"):
        for code in "BRP":
            ii, src = ids(s, code)
            hit = np.flatnonzero(
                src == (p["source"].encode() if s == "evaluation" else p["source"])
            )
            if len(hit):
                return int(array(s, code)[np.where(ii == hit[0])[0][0]])
        raise ValueError("원천 ID 없음")
    if p.get("word"):
        word = p["word"]
        exact = {
            "편의점": ["체인화편의점"],
            "서점": ["서점"],
            "카페": ["카페"],
            "음식점": ["음식점업"],
            "은행": ["일반은행"],
            "학교": ["초등학교", "중학교", "고등학교", "대학교"],
        }
        ok = []
        for i, h in enumerate(hierarchy):
            levels = [q[1] for q in h[:5]]
            match = (
                bool(set(levels) & set(exact[word]))
                if word in exact
                else word in "/".join(levels)
            )
            if match:
                ok.append(i)
        valid = np.isin(y[pool], 2000 + classes(5)[ok])
        if not valid.any():
            raise ValueError("현재 표본의 L5 경로에서 일치하는 명칭 없음")
        return int(np.random.choice(pool[valid]))
    if p.get("random"):
        return int(np.random.choice(pool[t[pool] == "BRP".index(k)]))
    v = p.get("scene", "1127")
    j = (
        int(v)
        if v.isdigit()
        else int(np.where(frame.loc[frame.part == s, "scene_id"] == v)[0][0])
    )
    if not 0 <= j < len(ptr) - 1:
        raise ValueError("장면 범위 확인")
    if p.get("entity") is not None:
        i = int(p["entity"])
        if not 0 <= i < ptr[j + 1] - ptr[j]:
            raise ValueError("장면 내 Entity ID 확인")
    else:
        i = np.flatnonzero(t[ptr[j] : ptr[j + 1]] == "BRP".index(k))[0]
    return int(ptr[j] + i)


@lru_cache(maxsize=40)
def data(s, j, g, pre):
    return Data(s, g, "cpu", pre, j, j + 1)


@lru_cache(maxsize=64)
def model(name, ep):
    return load_model(name, "e" + str(ep))


def encode(net, d, m, a, drop=-1):
    args = d.args(m, 0, 1)
    if drop >= 0:
        keep = (d.i != drop) & (d.j != drop)
        args = (*args[:3], d.i[keep], d.j[keep], d.r[keep])
    zs, ws = net.encoder(*args)
    return torch.stack([z[a] for z in zs]), [w[args[3] == a].numpy() for w in ws]


def label(k, l, i):
    if k == 2:
        return "/".join(v[1] for v in meta["poi"][l][i])
    return str(
        meta["vocab"][[["A9", "A11"], ["ROAD_RANK", "ROAD_TYPE"]][k][l]]["keys"][i]
    )


def decode(net, z, d, a):
    k = int(d.t[a])
    out = []
    for l, p in enumerate(net.decode(z[None], k)):
        if k == 1 and l == 2:
            val = meta["lanes"]
            if torch.isfinite(d.lane[a]):
                out.append(
                    {
                        "key": "lanes",
                        "value": float(p[0, 0]) * val["scale"] + val["mean"],
                        "loss": float(F.huber_loss(p[0, 0], d.lane[a])),
                    }
                )
            continue
        i = int(d.labels[a, l])
        if i < 0:
            continue
        logits = p[0]
        v = logits.softmax(0)
        out.append(
            {
                "key": fields[k][l],
                "truth": label(k, l, i),
                "prob": float(v[i]),
                "rank": int((logits > logits[i]).sum()) + 1,
                "loss": float(-logits.log_softmax(0)[i]),
                "top": [
                    [label(k, l, j), float(v[j])]
                    for j in v.topk(min(len(v), 5)).indices.tolist()
                ],
            }
        )
    return out


def mapdata(s, id, g, p, d=None, extra=()):
    j, a = where(s, id)
    if d is None:
        d = data(s, j, g, True)
    rows, geom = gis(s, j)
    xy = d.xy.numpy()
    center = xy[a]
    dx = xy - center
    scale = int(p["radius"])
    ring = np.zeros(len(xy), int)
    ring[a] = -1
    src, dest = d.i.numpy(), d.j.numpy()
    links = []
    for hop in [1, 2, 3]:
        use = ring[src] == (hop - 1 if hop > 1 else -1)
        take = use & (ring[dest] == 0)
        ring[dest[take]] = hop
        for i in np.where(take)[0]:
            links.append(
                [
                    int(src[i]),
                    int(dest[i]),
                    int(d.r[i, :5] @ torch.tensor([1.0, 2.0, 4.0, 8.0, 16.0])),
                    hop,
                ]
            )
    f = frame.iloc[offset[s] + j]
    ids0 = np.where(
        sh.intersects(geom, sh.box(*(center - scale), *(center + scale)))
        | (ring == 1)
        | (ring == -1)
    )[0]
    if extra:
        ids0=np.union1d(ids0,sorted(extra))
    points = [
        [
            int(i),
            *dx[i].tolist(),
            int(d.t[i]),
            int(ring[i]),
            paths(geom[i], center),
            attr(rows.iloc[i]),
            str(rows.source_entity_id.iat[i]),
        ]
        for i in ids0
    ]
    bg = p.get("bg", "")
    return {
        "id": int(id),
        "scene": j,
        "scene_id": f.scene_id,
        "entity": a,
        "source": str(rows.source_entity_id.iat[a]),
        "title": attr(rows.iloc[a]),
        "kind": rows.kind.iat[a],
        "center": ([f.center_x, f.center_y] - center).tolist(),
        "points": points,
        "links": links,
        "raster": raster(bg, center) if bg in ("lc", "dem") else None,
    }


def group(s, d, a, mode):
    m = d.masks()
    m[a] = True
    if mode in ["M2", "M3"]:
        z = array(s, "groups" if mode == "M2" else "host")[d.a : d.b]
        valid = (d.t.numpy() == 2) & (z >= 0)
        m |= torch.from_numpy(valid & np.isin(z, z[valid & m.numpy()]))
    return m


def predict_one(s, d, a, net, p):
    m = group(s, d, a, p["mode"])
    orig, w = encode(net, d, m, a)
    pred = decode(net, orig[-1], d, a)
    neighbors = d.j[d.i == a].tolist()
    weights = np.stack(w) if w else np.zeros((0, 4, len(neighbors)))
    drop = int(p.get("drop", -1))
    if drop not in neighbors:
        drop = -1
    ab = encode(net, d, m, a, drop)[0][-1] if drop >= 0 else orig[-1]

    def removal(i):
        v = encode(net, d, m, a, i)[0][-1]
        alt = decode(net, v, d, a)
        return [
            i,
            float((orig[-1] - v).norm()),
            [
                x.get("prob", x.get("value")) - y.get("prob", y.get("value"))
                for x, y in zip(alt, pred)
            ],
        ]

    return {
        "masked": int(m.sum()),
        "pred": pred,
        "after": decode(net, ab, d, a) if drop >= 0 else [],
        "removed": drop,
        "delta": float((orig[-1] - ab).norm()),
        "neighbors": neighbors,
        "weights": weights.tolist(),
        "sensitivity": [
            removal(i)
            for i in dict.fromkeys(neighbors[:16] + ([drop] if drop >= 0 else []))
        ],
    }


def vector(h, c, view, norm):
    g, b = h[:, :64], h[:, 64:]
    parts = (
        [c] if view.startswith(("c", "l")) else [g, b] + ([c] if view == "z" else [])
    )
    return unit(np.concatenate([unit(v) if norm else v for v in parts], axis=1))


@lru_cache(maxsize=64)
def live(s, name, ep, masked, subset):
    # Use the full dependency closure of a common small gallery for arbitrary epochs.
    from batches import relation

    cfg = config(name)
    g = str(cfg["graph"])
    x, y = [array(s, g + k) for k in ["x", "y"]]
    q = np.array(subset)
    nodes = np.unique(q)
    for j in range(depths[cfg["arch"]]):
        a = x.searchsorted(nodes.astype(x.dtype))
        b = x.searchsorted(nodes.astype(x.dtype), "right")
        e = np.concatenate([np.arange(l, r) for l, r in zip(a, b)])
        nodes = np.union1d(nodes, y[e])
    h = torch.from_numpy(array(s, "h" if cfg["pre"] else "h0")[nodes])
    t = F.one_hot(torch.from_numpy(array(s, "t")[nodes]).long(), 3).float()
    pt = torch.from_numpy(array(s, "xy")[nodes])
    m = torch.from_numpy(lookup(s)[1][nodes] & masked)
    if not depths[cfg["arch"]]:
        e = np.empty(0, int)
    i, j = [torch.from_numpy(np.searchsorted(nodes, v[e])) for v in [x, y]]
    r = relation(
        i,
        j,
        torch.from_numpy(array(s, g + "bit")[e]),
        torch.from_numpy(array(s, g + "d")[e]),
        pt,
        t,
    )
    zs = model(name, ep).encoder(h, t, m, i, j, r)[0]
    return np.stack([v[np.searchsorted(nodes, q)].numpy() for v in zs])


def probe(name, k):
    file = artifacts(name) / ("probe" + k + ".csv")
    if not file.exists():
        return []
    a = pd.read_csv(file)
    return records(
        a.query('stage=="masked" and group=="all"')[
            ["ep", "method", {"B": "A9_f1", "R": "ROAD_RANK_f1", "P": "path5_f1"}[k]]
        ]
    )


def names():
    return sorted(f.parent.name for f in base.glob("C*all/done"))


def epoch(name, v):
    if name not in names():
        raise ValueError("저장되지 않은 조건")
    e = states(name).get(v, v)
    if not 0 <= int(e) <= 60:
        raise ValueError("Epoch")
    return int(e)


def dashboard():
    history = {v: records(pd.read_csv(base / v / "history.csv")) for v in names()}
    return {
        "history": history,
        "summary": json.loads((base / "dashboard.json").read_text())
        if (base / "dashboard.json").exists()
        else {},
    }


@torch.inference_mode()
def query(p):
    if "cases" in p:
        file=base/"examples.json"
        return json.loads(file.read_text()) if file.exists() else []
    if "panels" in p and len(json.loads(p["panels"])[0])==5:
        from view_final import compare
        return compare(p)
    if "list" in p:
        return names()
    if "stats" in p:
        return dashboard()
    s = p["split"]
    assert s in offset
    q = resolve(s, p)
    j, a = where(s, q)
    kind = int(array(s, "t")[q])
    k = "BRP"[kind]
    y, m, pool = lookup(s)
    masked = p.get("masked") == "1"
    norm = p.get("norm") == "1"
    spec = [(v, epoch(v, e), stage) for v, e, stage in json.loads(p["panels"])]
    assert 1 <= len(spec) <= 8
    top = min(20, max(1, int(p["top"])))
    full = all(panel_file(v, e, s).exists() for v, e, stage in spec)
    t = array(s, "t")[pool]
    ok = pool != q
    if not p.get("mixed"):
        ok &= t == kind
    if masked:
        ok &= m[pool]
    if p.get("policy") in ("same", "other"):
        if y[q] < 0:
            raise ValueError("용도 결측 객체에는 의미 필터를 적용할 수 없습니다.")
        ok &= y[pool] >= 0
    if p.get("policy") == "same":
        ok &= y[pool] == y[q]
    if p.get("policy") == "other":
        ok &= y[pool] != y[q]
    xy = array(s, "xy")
    ok &= np.linalg.norm(xy[pool] - xy[q], axis=1) >= float(p.get("distance", 0))
    if p.get("exclude"):
        code, _src = ids(s, k)
        row = array(s, k)
        srcid = code[np.where(row == q)[0][0]]
        ok &= ~np.isin(pool, row[code == srcid])
    ix = np.flatnonzero(ok)
    if not full and len(ix) > 1024:
        ix = np.sort(np.random.default_rng(seed).choice(ix, 1024, replace=False))
    maps = {}
    out = []
    pred = {}

    def draw(id, g):
        ref = str(id) + "-" + str(g)
        if ref not in maps:
            maps[ref] = mapdata(s, id, g, p)
        return ref

    def anchor(v, e, stage, q):
        g = config(v)["graph"]
        b, l = where(s, q)
        d = data(s, b, g, config(v)["pre"])
        net = model(v, e)
        ms = d.masks() if masked else torch.zeros(len(d.t), dtype=torch.bool)
        ms[l] = masked
        z, _ = encode(net, d, ms, l)
        h = d.h[l : l + 1].numpy().copy()
        if masked:
            h[:, 64:] = 0
        level = int(stage[1:]) - 1 if stage.startswith("l") else -1
        return vector(
            h, z[level : level + 1 if level >= 0 else None].numpy(), stage, norm
        )[0]

    second = None
    if p.get("second"):
        sj, sa = map(int, p["second"].split(","))
        second = resolve(s, {"scene": str(sj), "entity": str(sa)})
        if y[q] < 0 or y[second] != y[q] or array(s, "t")[second] != kind:
            raise ValueError("비교 객체의 의미가 다릅니다")
    for v, e, stage in spec:
        cfg = config(v)
        g = cfg["graph"]
        if stage not in ["e", "c", "z"] + [
            "l" + str(n + 1) for n in range(depths[cfg["arch"]])
        ]:
            raise ValueError("선택한 층이 없는 구조입니다.")
        d = data(s, j, g, cfg["pre"])
        pid = v + "@" + str(e)
        if pid not in pred:
            pred[pid] = predict_one(s, d, a, model(v, e), p)
            pred[pid]["probe"] = probe(v, k)
        level = int(stage[1:]) - 1 if stage.startswith("l") else -1
        h = array(s, "h" if cfg["pre"] else "h0")[pool[ix]]
        if masked:
            h[:, 64:] = 0
        if not len(ix):
            c = np.empty((0, 32))
        elif full:
            c = np.load(panel_file(v, e, s), mmap_mode="r")[int(masked), level, ix]
        else:
            c = live(s, v, e, masked, tuple(pool[ix]))[level]
        gallery = vector(h, c, stage, norm)

        def one(q, v=v, e=e, stage=stage, gallery=gallery, g=g):
            x = anchor(v, e, stage, q)
            scores = np.round(gallery @ x, 7)
            which = order(scores, pool[ix] != q, top)
            return {
                "map": draw(q, g),
                "hits": [[draw(pool[ix[i]], g), float(scores[i])] for i in which],
            }

        col = dict(name=v, epoch=e, stage=stage, id=pid, **one(q))
        if second is not None:
            col["second"] = one(second)
            col["cos"] = float(anchor(v, e, stage, q) @ anchor(v, e, stage, second))
        out.append(col)
    own = maps[out[0]["map"]]
    control = key("C0")
    cnet = model(control, states(control)["best"])
    cd = data(s, j, 7, True)
    cz, _ = encode(cnet, cd, group(s, cd, a, p["mode"]), a)
    return {
        "control": {"pred": decode(cnet, cz[-1], cd, a)},
        "q": own["id"],
        "scene": j,
        "entity": a,
        "kind": k,
        "panels": out,
        "maps": maps,
        "pred": pred,
        "n": len(ix),
        "full": full,
    }
