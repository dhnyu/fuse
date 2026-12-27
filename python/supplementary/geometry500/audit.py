import json
import pickle
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from scipy.spatial.distance import cdist
from source500 import F, W, cfg
from spectral import rho, w


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)


def sim(x, y):
    return (unit(x) * unit(y)).sum(-1)


def retrieval(z):
    g = unit(z[:, 0])
    r = []
    for a in np.array_split(np.arange(len(g)), max(1, len(g) // 250)):
        scores = unit(z[a, 1:]).reshape(-1, z.shape[-1]) @ g.T
        ids = a.repeat(z.shape[1] - 1)
        p = scores[np.arange(len(ids)), ids]
        rank = (
            1
            + (scores > p[:, None]).sum(1)
            + ((scores == p[:, None]) & (np.arange(len(g)) < ids[:, None])).sum(1)
        )
        from scipy.special import logsumexp

        ce = logsumexp(10 * scores, 1) - 10 * p
        neg = (scores.sum(1) - p) / (len(g) - 1)
        scores[np.arange(len(ids)), ids] = -np.inf
        r.append(
            np.c_[
                rank == 1,
                rank <= 5,
                rank <= 10,
                1 / rank,
                ce,
                p - scores.max(1),
                p,
                neg,
            ]
        )
    return dict(
        zip(
            "hit1 hit5 hit10 mrr ce margin positive negative".split(),
            np.vstack(r).mean(0),
        )
    )


if __name__ == "__main__":
    x = np.load(W / "training_features.npy").reshape(2421, 9, 3, 257)
    mean = x[:, 0].mean(0)
    rms = np.sqrt(((x[:, 0] - mean) ** 2).sum(2).mean(0))
    np.savez(W / "standard.npz", mean=mean, rms=rms)
    rows = []
    bands = []
    initial = []
    for split in ["training", "validation", "evaluation"]:
        y = np.load(W / (split + "_features.npy"))
        z = np.load(W / (split + ".npy"))
        n, view_count = y.shape[:2]
        initial.append(dict(split=split, **retrieval(y)))
        a, b = np.triu_indices(view_count - 1, 1)
        a += 1
        b += 1
        for j, k in enumerate(["B", "R", "P", "BRP"]):
            u = y if j == 3 else y[:, :, 257 * j : 257 * (j + 1)]
            orig = sim(u[:, :1], u[:, 1:])
            pair = sim(u[:, a], u[:, b])
            neg = sim(u[:, a], np.roll(u[:, b], 1, 0))
            row = dict(
                split=split,
                channel=k,
                energy=np.mean((u[:, 0] ** 2).sum(1)),
                same=(np.max(abs(u[:, a] - u[:, b]), axis=-1) < 1e-8).mean(),
                empty=(np.linalg.norm(u[:, 0], axis=-1) == 0).sum(),
            )
            for key, val in dict(ov=orig, positive=pair, negative=neg).items():
                row[key] = val.mean()
                for q in [5, 50, 95]:
                    row[key + str(q)] = np.percentile(val, q)
            if j < 3:
                dc = z[:, :, j, 0].real
                row.update(
                    dc=dc[:, 0].mean(),
                    dc_abs=np.mean(abs(dc[:, :1] - dc[:, 1:])),
                    rms=rms[j],
                )
                for i in range(8):
                    c = z[:, :, j, 1 + 16 * i : 17 + 16 * i]
                    bands.append(
                        dict(
                            split=split,
                            channel=k,
                            band=i,
                            wavelength=500 / rho[i],
                            delta=abs(c[:, 1:] - c[:, :1]).mean(),
                            ab=abs(c[:, a] - c[:, b]).mean(),
                        )
                    )
            rows.append(row)
        au = np.load(W / (split + "_audit.npy"))
        print(split, "absorbed", au[..., 0].sum(), np.nanmax(au[..., 1]), initial[-1])
    pd.DataFrame(rows).to_csv(F / "augmentation.csv", index=False)
    pd.DataFrame(bands).to_csv(F / "frequency.csv", index=False)
    pd.DataFrame(initial).to_csv(F / "G0_preflight.csv", index=False)
    s10 = Path(cfg["s10_root"])
    db = torch.load(
        next((s10 / "geometry_features").glob("*/000000.pt")),
        map_location="cpu",
        weights_only=False,
    )
    ids = pd.read_csv(W / "evaluation.csv").scene_id.to_list()
    rec = []
    for obj in db:
        sid = obj["record"]["scene_id"]
        idx = ids.index(sid)
        v = torch.load(s10 / "original_inputs" / (sid + ".pt"), weights_only=False)[
            "entities"
        ]
        mag, phase = [a.numpy().astype(float) for a in obj["features"]]
        c = np.expm1(mag) * (phase[:, :128] + 1j * phase[:, 128:])
        c *= np.exp(-2j * np.pi * ((v["relative_position_m"].numpy() / 500) @ w))
        for j in (0, 1):
            d = c[v["entity_type"].numpy() == j].sum(0)
            target = z[idx, 0, j, 1:]
            rec.append(
                dict(
                    scene=sid,
                    channel="BR"[j],
                    max_error=np.max(abs(d - target)),
                    relative=np.linalg.norm(d - target)
                    / max(1e-12, np.linalg.norm(target)),
                )
            )
    print(pd.DataFrame(rec).groupby("channel").max(numeric_only=True))
    pd.DataFrame(rec).to_csv(F / "translation.csv", index=False)
    sources = pickle.load(open(W / "source.pkl", "rb"))
    rev = defaultdict(set)
    for i, g in enumerate(sources):
        for entity in g:
            rev[entity].add(i)
    xy = pd.read_csv(W / "training.csv")[["center_x", "center_y"]].values
    dist = cdist(xy, xy)
    overlap = (abs(xy[:, None] - xy) < 500).all(2)
    shared = np.zeros_like(overlap)
    for group in rev.values():
        if len(group) > 1:
            shared[np.ix_(list(group), list(group))] = True
    np.save(W / "shared.npy", shared)
    report = dict(
        shared=int(np.triu(shared, 1).sum()),
        shared_allowed=int(np.triu(shared & (dist >= 750), 1).sum()),
        overlap=int(np.triu(overlap, 1).sum()),
        absorption={},
    )
    for split in ["training", "validation", "evaluation"]:
        a = np.load(W / (split + "_audit.npy"))
        report["absorption"][split] = [
            int(a[..., 0].sum()),
            float(np.nanmax(a[..., 1])),
        ]
    print(report)
    (F / "exclusions.json").write_text(json.dumps(report, indent=2))
