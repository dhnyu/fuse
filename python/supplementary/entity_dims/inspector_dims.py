"""Stage 1.1-B controls inside the original Stage 1 inspector."""

import json
import os
from functools import lru_cache

import numpy as np
import pandas as pd
import torch
from common_dims import (
    best,
    classes,
    features,
    inputs,
    m,
    old,
    raw_repr,
    read_net,
    source_rows,
    trials,
)
from data import move, take, w
from dimensions import models, out, runs, seeds
from encoder import fields
from evaluate import invert, nums, predict
from panel import indices, legacy
from taxonomy import paths
from torch.nn import functional as F


@lru_cache(maxsize=12)
def panel(v, ep, k, stage):
    ix = indices("evaluation", k)["ix"][:32768]
    return F.normalize(features(v, ep, k, "evaluation", ix)[stage].double())


def describe(k, id, s):
    row = s.info(k, int(id))
    if k == "P":
        p = paths[source_rows("evaluation")[id]]
        row["correct"] = [c + " " + n for c, n in p]
    return row


def reconstruction(k, i, v, b, e, d, s):
    if v in old or e.cfg["full"]:
        p = predict(k, b, e, d)
        result = s.attrs(k, p)
    else:
        p = d(e(k, b), k)
        result = {"category": {}, "numeric": {}}
        p["cat"] = torch.stack([x.argmax(1) for x in p["cat"]], 1)
        if k != "P":
            mag, c, sin = p["geo"][0].chunk(3)
            result.update(
                mag=(mag * d.scale["BR".index(k)]).tolist(),
                phase=torch.atan2(sin, c).tolist(),
                category={key: s.label(key, y) for key, y in zip(fields[k], p["cat"][0])},
                numeric={key: invert(p["num"][0, j], key, m).item() for j, key in enumerate(nums[k])},
            )
    if k == "P":
        if v in old:
            result["category"]["CLASS_L6"] = None
        else:
            result["input"] = []
            result["category"] = {}
            for j, idx in enumerate(p["cat"][0]):
                key = fields[k][j]
                vocab = e.meta["poi"][j]
                result["input"].append(
                    " / ".join(n for c, n in vocab[b["cat"][0, j]])
                    if b["supervise"][0, j]
                    else "UNK"
                    if b["valid"][0, j]
                    else "종료"
                    if b["terminal"][0, j]
                    else "없음"
                )
                result["category"][key] = (
                    " / ".join(n for c, n in vocab[idx]) if b["valid"][0, j] else "—"
                )
    return result


def choices(p):
    seed = int(p["seed"])
    if seed not in seeds:
        raise ValueError("seed")
    v = p["focus"]
    ep = p["epoch"]
    if v not in old + models:
        raise ValueError("model")
    dims = models[2:]
    specs = {
        "raw": ["Raw", v + "@0", v + "@60"],
        "states": [v + "@0", v + "@best", v + "@60"],
        "final": [x + "@60" for x in dims],
        "zero": [x + "@0" for x in dims],
        "fix": ["E3", *models[:2]],
        "drop": [models[1], dims[0]],
        "width": dims,
        "custom": p.get("custom", "").split(","),
    }
    for item in specs[p["mode"]][:20]:
        name, _, at = item.strip().partition("@")
        if not name:
            continue
        if name not in trials:
            raise ValueError("모델 오류 " + name)
        if name in dims and seed != seeds[0]:
            name += "_" + str(seed)
        if name in legacy + ["Raw"]:
            yield name, None
        else:
            epoch = best(name) if (at or ep) == "best" else int(at or ep)
            if not 0 <= epoch <= 60:
                raise ValueError("epoch")
            yield name, epoch


def compare(s, p, k, i, scene, ok):
    a, t, _, idx = s.dataset(k)
    stage = p["stage"]
    if stage not in ("geometry", "semantic", "fused"):
        raise ValueError("1.1-B는 기하·의미·통합을 지원합니다.")
    if k == "P" and p.get("policy") in ("exclude5", "exclude6"):
        codes = classes(int(p["policy"][-1]))
        src = source_rows("evaluation")
        ok &= codes[src[idx]] != codes[src[i]]
    query = describe(k, i, s)
    order = np.load(w / f"meta/{k}_by_source.npy", mmap_mode="r")
    starts = np.load(w / f"meta/{k}_source_start.npy", mmap_mode="r")
    j = t["source"][i]
    left = starts[j]
    right = starts[j + 1] if j + 1 < len(starts) else len(order)
    other = [
        {"row": int(l), "scene": s.scenes.scene_id[t["scene"][l]], "cut": bool(t["clipped"][l])}
        for l in order[left:right]
        if l != i
    ]
    count = min(max(int(p["count"]), 1), 20, int(ok.sum()))
    b = move(take(a, slice(i, i + 1)), "cpu")
    results = []

    match = np.flatnonzero(idx == i)

    @lru_cache(maxsize=20)
    def score(v, ep):
        rec = None
        if v in legacy:
            x, g = s.single(int(t["scene"][i]))
            row = torch.where(x["entities"]["local_entity_id"] == int(a["local"][i]))[0]
            z = s.forward(s.original(v), x, g)[stage][row]
        elif v == "Raw":
            z = raw_repr(k, b, source_rows("evaluation")[i : i + 1] if k == "P" else None)[stage]
        else:
            e, d = read_net(v, ep)
            batch = inputs(v, e, k, "evaluation", slice(i, i + 1), a)
            z = e.encode_type(k, batch)[stage]
            rec = reconstruction(k, i, v, batch, e, d, s)
        bank = panel(v, ep, k, stage)
        vector = bank[match[0]] if len(match) else F.normalize(z.double())[0]
        sim = (bank @ vector).numpy()
        rank = np.argsort(np.where(ok, -sim.round(7), np.inf), kind="stable")
        return sim, rank, rec

    audit = p.get("mode", "").startswith("audit") and os.getenv("CF")
    if audit:
        import lens

        specs = lens.panels(p, k)
    else:
        specs = ((v, stage, ep, v) for v, ep in choices(p))
    for v, layer, ep, title in specs:
        diag = {}
        if audit and v != "Raw":
            sim, rank, rec, diag = lens.score(s, k, i, v, ep, layer, match, ok)
            initial = np.argsort(lens.score(s, k, i, v, 0, layer, match, ok)[1] if ep else rank)
            if ep == 61:
                from stages import root

                ck = torch.load(root / v / "encoder.pt", weights_only=True, map_location="cpu")
                ep = f"{ck['geometry_epoch']}/{ck['semantic_epoch']}"
        else:
            sim, rank, rec = score(v, ep)
            initial = np.argsort(score(v, 0)[1] if ep else rank) if ep is not None else None
        neighbors = []
        for n, r in enumerate(rank[:count]):
            hit = describe(k, idx[r], s)
            neighbors.append(
                dict(
                    **hit,
                    **{name: x[n] for name, x in diag.items()},
                    score=float(sim[r]),
                    rank=n + 1,
                    change=int(initial[r] - n) if initial is not None else None,
                )
            )
        results.append({"model": title, "ep": ep, "rec": rec, "neighbors": neighbors})
    return {
        "query": query,
        "original": s.attrs(k, b),
        "results": results,
        "scene": scene,
        "n": int(ok.sum()),
        "other": other,
    }


def dashboard():
    def rows(df):
        return json.loads(df.to_json(orient="records", double_precision=6))

    return {
        "history": {v: rows(pd.read_csv(out / v / "history.csv")) for v in runs},
        "best": {v: best(v) for v in runs},
        "cost": rows(pd.read_csv(out / "cost.csv")),
        "rank": rows(
            pd.read_csv(out / "rank.csv").query("state=='best'")[["model", "kind", "rank", "ratio"]]
        ),
        "probe": rows(
            pd.concat([pd.read_csv(f) for f in out.glob("probe_*.csv")]).query(
                "group in ('all','validation') and state in ('best','final')"
            )
        ),
    }
