"""Spatial Relation tab in the existing entity inspector."""

import json
import os
from functools import lru_cache

import numpy as np
import pandas as pd
import shapely as sh
from graph import Scene, bits, root, scenes, settings
from osgeo import gdal

gdal.UseExceptions()


@lru_cache(maxsize=1)
def spatial(num):
    return Scene(num)


def raster(name, center):
    ds = gdal.Open(os.environ["D"] + "/study_data/seoul_" + name + ".tif")
    x, r, _, y, _, _ = ds.GetGeoTransform()
    u, v = np.floor((center - [x, y]) / [r, -r] - 250 / r).astype(int)
    w = int(np.ceil(500 / r)) + 1
    a = ds.ReadAsArray(int(u), int(v), w, w).astype(float)
    a[a == ds.GetRasterBand(1).GetNoDataValue()] = np.nan
    return [
        x + u * r - center[0],
        y - v * r - center[1],
        r,
        json.loads(pd.DataFrame(a).to_json(orient="values", double_precision=2)),
    ]


def paths(g, c):
    return [
        np.round(sh.get_coordinates(r) - c, 3).tolist()
        for part in sh.get_parts(g)
        for r in (sh.get_rings(part) if part.geom_type == "Polygon" else [part])
    ]


def records(d):
    return json.loads(d.to_json(orient="records", double_precision=6))


@lru_cache(maxsize=1)
def lookup():
    return pd.read_parquet(
        root / "lookup.parquet", columns=["scene", "local", "source"]
    ).set_index("source")


@lru_cache(maxsize=1)
def dashboard():
    z = pd.read_csv(root / "graphs.csv").query("graph==0")
    return {
        "grid": records(pd.read_csv(root / "sensitivity.csv")),
        "cost": records(pd.read_csv(root / "cost.csv")),
        "city": records(
            scenes.iloc[:2421].join(z.set_index("scene"))[
                ["center_x", "center_y", "n", "edges", "hub", "maxdegree"]
            ]
        ),
        "hubs": records(pd.read_csv(root / "hubs.csv").head()),
        "isolates": records(pd.read_csv(root / "isolates.csv").head()),
    }


def compare(s, idx, spec, filter_bits):
    gid, r, k, h = map(int, spec)
    assert 0 <= gid <= 8 and 1 <= r <= 150 and 0 <= k <= 128 and 1 <= h <= 3
    mode = settings[gid][2]
    graph = s.graph(r, k, mode)
    if filter_bits != 31:
        graph.data[(graph.data & filter_bits) == 0] = 0
        graph.eliminate_zeros()
    deg = np.diff(graph.indptr)
    counts = {key: int(((graph.data & v) != 0).sum()) for key, v in bits.items()}
    x, y = graph.nonzero()
    dist = sh.distance(s.g[x], s.g[y])
    hist = np.histogram(
        dist, np.nextafter([-1.0, 0.0, 5.0, 10.0, 25.0, 50.0, 100.0, np.inf], np.inf)
    )[0]
    levels = np.zeros(s.n, int)
    layer = [idx]
    levels[idx] = -1
    reach = []
    for level in range(1, h + 1):
        cand = graph[layer].indices
        layer = np.unique(cand[levels[cand] == 0])
        levels[layer] = level
        reach.append(len(layer))
    direct = graph[idx].toarray()[0]
    candidates = np.where((s.i == idx) & (s.d <= r))[0]
    ids = np.union1d(s.j[candidates], np.where(levels > 0)[0])
    dm = sh.distance(s.g[idx], s.g[ids])
    ranks = np.zeros(s.n, int)
    type_rank = np.zeros(s.n, int)
    ranks[s.j[candidates]] = (s.old_rank if mode == "old" else s.rank)[candidates]
    type_rank[s.j[candidates]] = s.type_rank[candidates]
    pick = np.zeros(s.n, bool)
    pick[s.j[candidates]] = s.select(r, k, mode)[candidates]
    info = []
    for z, d in zip(ids, dm):
        mask = int(direct[z])
        dx, dy = s.xy[z] - s.xy[idx]
        length = np.hypot(dx, dy)
        reason = []
        if mask & 1:
            reason.append("직접 선택" if pick[z] else "역선택 대칭")
        if mask & 30:
            reason.append("위상 유지")
        if not mask:
            if d > r:
                reason.append("반경 밖")
            elif not ranks[z]:
                reason.append("내부 POI 제한")
            elif pick[z] or s.top[idx, z]:
                reason.append("관계 필터")
            else:
                reason.append("유형 한도" if mode == "type" else "K 초과")
        info.append(
            [
                int(z),
                int(levels[z]),
                mask,
                int(ranks[z]),
                int(type_rank[z]),
                round(float(d), 4),
                round(float(length), 3),
                round(float(dx), 3),
                round(float(dy), 3),
                round(float(np.degrees(np.arctan2(dy, dx)) % 360), 1)
                if length
                else None,
                " · ".join(reason),
            ]
        )
    return {
        "edge": graph.nnz,
        "counts": counts,
        "degree": np.percentile(deg, [0, 50, 90, 100]).tolist(),
        "hist": hist.tolist(),
        "bins": np.histogram(deg, [0, 1, 5, 9, 17, 33, 65, np.inf])[0].tolist(),
        "info": sorted(info, key=lambda z: (z[1] or 4, z[5], z[0])),
        "reach": reach,
        "buffer": paths(s.g[idx].buffer(r, quad_segs=36), s.center),
    }


def query(p):
    if "stats" in p:
        return dashboard()
    scene = p.get("scene", "1127")
    num = (
        int(scene)
        if scene.isdigit()
        else int(scenes.index[scenes.scene_id == scene][0])
    )
    assert 0 <= num <= 2421
    entity = p.get("entity", "").strip()
    if entity and not entity.isdigit() and entity in lookup().index and num != 2421:
        hits = lookup().loc[[entity]]
        if num not in hits.scene.values:
            num = int(hits.scene.iloc[0])
    s = spatial(num)
    data = {"num": num, "id": scenes.scene_id[num], "n": s.n}
    if not s.n:
        return data
    kind = p.get("kind", "")
    choices = np.where(s.a.kind == kind)[0] if kind else np.arange(s.n)
    if entity:
        match = np.where(s.a.source_entity_id.astype(str) == entity)[0]
        if len(match):
            idx = int(match[0])
        elif entity.isdigit() and int(entity) < s.n:
            idx = int(entity)
        elif num != 2421 and entity in lookup().index:
            return query(dict(p, scene=str(int(lookup().loc[[entity]].scene.iloc[0]))))
        else:
            raise ValueError("해당 객체가 없습니다")
    elif not len(choices):
        raise ValueError("장면에 해당 유형이 없습니다")
    elif p.get("random"):
        idx = int(np.random.choice(choices))
    else:
        idx = int(choices[0])
    desc = []
    for a in s.a.itertuples():
        if a.kind == "P":
            label = "L5 입력 " + "/".join(a.path.split("/")[:6]) + " · 원천 " + a.path
        elif a.kind == "R":
            label = f"등급 {a.ROAD_RANK} · 유형 {a.ROAD_TYPE} · {a.LANES:g}차로 · {a.observed_length_m:.1f}m"
        else:
            label = f"용도 {a.A9 or '미상'} · 구조 {a.A11 or '미상'} · {a.observed_area_m2:.1f}㎡"
        desc.append(
            [
                a.kind,
                str(a.source_entity_id),
                label,
                paths(s.g[a.Index], s.center),
                *np.round(s.xy[a.Index] - s.center, 3),
                int(s.host[a.Index]),
                bool(a.is_clipped),
            ]
        )
    specs = json.loads(p["spec"])
    assert 1 <= len(specs) <= 4
    data.update(
        idx=idx,
        features=desc,
        lc=raster("lc", s.center),
        dem=raster("dem", s.center),
        panels=[compare(s, idx, v, int(p.get("bits", 31))) for v in specs],
    )
    return data
