"""Within-type diagnostics and cross-type nearest neighbors."""

import sys

import numpy as np
import pandas as pd
import torch
import torch.nn.functional as F
from common_dims import deltas
from data import frame
from diagnose import distribution, pairs
from panel import indices
from search_dims import top
from stages import data, encoder, features, fresh, prior, root, states


def corr(x, y):
    a = x.flatten().double()
    b = y.flatten().double()
    a -= a.mean()
    b -= b.mean()
    if a.norm() < 1e-9 or b.norm() < 1e-9:
        return np.nan
    return F.cosine_similarity(a, b, dim=0).item()


def details(e, k, z):
    norm = {s: h.norm(dim=1) for s, h in z.items()}
    vals = {}
    total = norm["GS"].square().clamp_min(1e-12)
    for name in ["geometry", "semantic"]:
        if name in z:
            vals[name + "_share"] = (norm[name].square() / total).mean().item()
    if hasattr(e, "fuse"):
        W = e.fuse[0].weight
        blocks = []
        for name, w, x in zip(
            ["geometry", "semantic", "type"], W.split([64, 32, 16], 1), z["GST"].split([64, 32, 16], 1)
        ):
            p = F.linear(x, w)
            vals[name + "_weight"] = w.norm().item()
            vals[name + "_proj_var"] = p.var(0).sum().item()
            vals[name + "_proj_norm"] = p.norm(dim=1).mean().item()
            blocks.append(p - p.mean(0))
        if k != "P":
            vals["proj_corr"] = corr(*blocks[:2])
    rng = np.random.default_rng(2301)
    ix = rng.integers(len(total), size=(2, 16384))
    cos = {}
    for s, x in z.items():
        y = F.normalize(x)
        cos[s] = (y[ix[0]] * y[ix[1]]).sum(1)
    for s, x in z.items():
        q = norm[s].quantile(torch.tensor([0.05, 0.5, 0.95]))
        yield dict(
            stage=s,
            norm=norm[s].mean().item(),
            norm05=q[0].item(),
            norm50=q[1].item(),
            norm95=q[2].item(),
            variance=x.var(0).mean().item(),
            **vals,
            **{"corr_" + name: corr(y, cos[s]) for name, y in cos.items()},
            **distribution(x),
        )


@torch.inference_mode()
def diagnose(vs):
    tabs = {k: pairs(k) for k in "BRP"}
    for v in vs:
        rows = []
        window = []
        for ep in set(states(v).values()):
            e = encoder(v, ep)
            mix = []
            for k, groups in tabs.items():
                z = features(v, ep, k, "evaluation", indices("evaluation", k)["ix"][:4096])
                mix.append(z)
                for record in details(e, k, z):
                    for state, val in states(v).items():
                        if ep == val:
                            rows.append(dict(model=v, state=state, epoch=ep, kind=k, **record))
                for group, (i, j) in groups.items():
                    x, y = [features(v, ep, k, "evaluation", ix) for ix in [i, j]]
                    for s, l in x.items():
                        r = y[s]
                        exact = int((l == r).all(1).sum())
                        if group in ("same", "path"):
                            assert exact == len(i), (v, k, s, group, exact)
                        for state, val in states(v).items():
                            if ep == val:
                                window.append(
                                    {
                                        "model": v,
                                        "state": state,
                                        "epoch": ep,
                                        "kind": k,
                                        "stage": s,
                                        "group": group,
                                        "n": len(i),
                                        "exact": exact,
                                        "cos": F.cosine_similarity(l, r).mean().item(),
                                        "distance": (l - r).norm(dim=1).mean().item(),
                                    }
                                )
            for s in mix[-1]:
                stats = distribution(torch.cat([z[s] for z in mix]))
                for state, val in states(v).items():
                    if ep == val:
                        rows.append(
                            dict(model=v, state=state, epoch=ep, kind="mixed", stage=s, **stats)
                        )
        pd.DataFrame(rows).to_csv(root / f"influence_{v}.csv", index=False)
        deltas(pd.DataFrame(window), ["model", "kind", "stage", "group"]).to_csv(
            root / f"window_{v}.csv", index=False
        )
        print("influence", v)


@torch.inference_mode()
def mixed(vs, split):
    n = 8192 if split == "validation" else 32768
    ix = {k: indices(split, k)["ix"][:n] for k in "BRP"}
    centers = frame(split)[["center_x", "center_y"]].values
    c = np.concatenate([centers[data(split, k)["scene"][ix[k]].numpy()] for k in "BRP"])
    q = np.concatenate([np.arange(512) + j * n for j in range(3)])
    mask = np.vstack([np.linalg.norm(c - c[i], axis=1) >= 2000 for i in q])
    for v in vs:
        records = []
        for ep in set(states(v).values()):
            bank = [features(v, ep, k, split, ix[k]) for k in "BRP"]
            for stage in bank[-1]:
                if stage not in ("GS", "GST", "normalized", "normalizedT", "fused"):
                    continue
                u = F.normalize(torch.cat([z[stage] for z in bank]).double())
                # Local top 20 in each type suffices for the global top 20.
                candidates = []
                scores = []
                for j, block in enumerate(u.split(n)):
                    score = (u[q] @ block.T).numpy().round(7)
                    ids = top(score, mask[:, j * n : (j + 1) * n], 20)
                    candidates.append(ids + n * j)
                    scores.append(np.take_along_axis(score, ids, 1))
                order = np.argsort(-np.hstack(scores), kind="stable")[:, :20]
                types = np.take_along_axis(np.hstack(candidates), order, 1) // n
                for j, k in enumerate("BRP"):
                    for K in [1, 5, 10, 20]:
                        selected = types[q // n == j, :K]
                        for state, val in states(v).items():
                            if ep == val:
                                records.append(
                                    dict(
                                        model=v,
                                        state=state,
                                        epoch=ep,
                                        stage=stage,
                                        kind=k,
                                        K=K,
                                        split=split,
                                        purity=(selected == j).mean(),
                                        **{
                                            name: (selected == i).mean() for i, name in enumerate("BRP")
                                        },
                                    )
                                )
        deltas(pd.DataFrame(records), ["model", "stage", "kind", "K"]).to_csv(
            root / f"mixed_{split}_{v}.csv", index=False
        )
        print(split, v)


if __name__ == "__main__":
    vs = (prior if sys.argv[1] == "A" else fresh)[int(sys.argv[2]) :: int(sys.argv[3])]
    diagnose(vs)
    for split in ["validation", "evaluation"]:
        mixed(vs, split)
