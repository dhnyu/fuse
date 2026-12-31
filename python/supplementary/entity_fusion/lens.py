"""Shared candidate panel for the fusion presets and arbitrary single-object queries."""

import json
from functools import lru_cache

import numpy as np
from common_dims import read_net
from dimensions import fixed_data, seeds
from panel import indices
from stages import features, fresh, prior, root, run_name, states
from torch.nn import functional as F

__all__ = ["bank", "panels", "root", "score"]


@lru_cache(maxsize=8)
def bank(v, ep, k):
    return features(v, ep, k, "evaluation", indices("evaluation", k)["ix"][:32768])


def panels(p, k):
    items = json.loads(p["panels"])
    if not 1 <= len(items) <= 16:
        raise ValueError("패널 수")
    for name, stage, seed, epoch in items:
        if name == "Raw":
            yield name, "fused", None, "Raw"
            continue
        if int(seed) not in seeds:
            raise ValueError("시드")
        v = run_name("E8-96" if name == "E8-112" else name, int(seed))
        if v not in prior + fresh:
            raise ValueError("모델")
        choices = states(v)
        ep = choices[epoch] if epoch in choices else int(epoch)
        if ep not in range(61) and ep not in choices.values():
            raise ValueError("epoch")
        if k == "P" and stage == "geometry":
            continue
        if name == "E8-112":
            stage = {"GS": "GST", "normalized": "normalizedT"}.get(stage, stage)
        if stage not in bank(v, ep, k):
            raise ValueError("표현 단계")
        title = f"{name} · {stage} · {seed}"
        yield v, stage, ep, title


def score(s, k, i, v, ep, stage, match, ok):
    from inspector_dims import reconstruction

    if v in prior:
        e, d = read_net(v, ep)
    else:
        from independent import restore

        e, d = restore(v, ep)
    a = s.dataset(k)[0]
    b = fixed_data(k, "evaluation", slice(i, i + 1), e.cfg, a)
    rec = reconstruction(k, i, v, b, e, d, s)
    z = bank(v, ep, k)
    q = (
        {name: x[match[:1]] for name, x in z.items()}
        if len(match)
        else features(v, ep, k, "evaluation", slice(i, i + 1))
    )
    sim = (F.normalize(z[stage].double()) @ F.normalize(q[stage].double())[0]).numpy()
    order = np.argsort(np.where(ok, -sim.round(7), np.inf), kind="stable")
    diag = {}
    for field in ("geometry", "semantic"):
        if field not in z:
            continue
        h = z[field][order[:20]]
        diag[field] = [
            {"cos": float(c), "norm": float(n), "query": float(q[field].norm())}
            for c, n in zip(F.cosine_similarity(h, q[field]), h.norm(dim=1))
        ]
    return sim, order, rec, diag
