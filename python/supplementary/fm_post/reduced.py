"""Read-only subset of FM500 pack, train, select_fm and retrieve."""

import fcntl
import os
from pathlib import Path

import ablation5_runtime as rt
import numpy as np
import pandas as pd
import torch
import torch.distributed as dist
from scipy.spatial.distance import cdist
from torch.nn.functional import normalize

R = Path(os.environ["R"])
O = Path(os.environ["O"])
out = Path(os.environ["OUT"])
report = Path(os.environ["REPORT"])


def scenes(split):
    a = pd.read_csv(O / (split + ".csv"))
    assert a.scene_id.is_unique and (a.epsg == 5186).all() and (a.width_m == 500).all()
    return a


def load(p):
    return torch.load(p, map_location="cpu", weights_only=False, mmap=True)


def reserve():
    rank = int(os.environ["LOCAL_RANK"])
    h = open(Path(os.environ["D"]) / f"runtime/gpu_locks/gpu{rank}.lock", "a+")
    fcntl.flock(h, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return h


def setup(rank, seed):
    v = rt.load_values("FM")
    v["config"]["training"]["root_seed"] = seed
    dev = rt.configure_process(v["config"], rank)
    dist.init_process_group("nccl", device_id=dev)
    model = rt.MomentumModel(v["model_config"], v["vocabulary_sizes"], "FM").to(dev)
    assert sum(p.numel() for p in model.online.parameters()) == 5347606
    return v, dev, model


def challenge(z):
    z = normalize(z, dim=-1)
    n = len(z)
    ids = torch.arange(n).repeat_interleave(2)
    out = {}
    for j in range(4):
        sim = z[:, 1 + 2 * j : 3 + 2 * j].reshape(n * 2, -1) @ z[:, 0].T
        pos = sim[torch.arange(2 * n), ids]
        rank = (
            1
            + (sim > pos[:, None]).sum(1)
            + ((sim == pos[:, None]) & (torch.arange(n) < ids[:, None])).sum(1)
        )
        ce = torch.nn.functional.cross_entropy(sim / 0.1, ids)
        neg = (sim.sum(1) - pos) / (n - 1)
        sim[torch.arange(2 * n), ids] = -torch.inf
        out["a" + str(j)] = dict(
            ce=ce.item(),
            margin=float((pos - sim.amax(1)).mean()),
            mrr=float((1 / rank).mean()),
            positive=float(pos.mean()),
            negative=float(neg.mean()),
            **{f"hit{k}": float((rank <= k).float().mean()) for k in [1, 5, 10]},
        )
    return out


def reference():
    frame = scenes("validation")
    xy = frame[["center_x", "center_y"]].values
    far = cdist(xy, xy) >= 2000
    g = np.load(Path(os.environ["X"]) / "geo.npy", mmap_mode="r")
    t = np.load(Path(os.environ["U"]) / "validation_origgrid.npy")[:, 0]
    joint = []
    for a, b in [(0, 34), (37, 44), (47, 64)]:
        x = t[:, a:b].reshape(len(t), -1).astype("d")
        x = np.sqrt(
            x / np.where(x.sum(1, keepdims=True) > 0, x.sum(1, keepdims=True), np.nan)
        )
        joint.append(x @ x.T)
    lc = []
    dem = []
    for p in sorted((Path(os.environ.get("V_ROOT", R)) / "val").glob("*.pt")):
        x = load(p)[0][0]
        r = x["rasters"]
        assert (
            x["scene_ids"]
            == frame.scene_id.tolist()[int(p.stem) : int(p.stem) + len(x["scene_ids"])]
        )
        lc.append(
            torch.nn.functional.avg_pool2d(r["landcover_class_fraction"], 10).flatten(1)
        )
        dem.append(r["dem_standardized_mean"].flatten(1))
    x = normalize(torch.cat(lc).sqrt())
    h = torch.cat(dem)
    l = (x @ x.T).numpy()
    d = torch.exp(-torch.cdist(h.double(), h.double()) / 17).numpy()
    return far, g, np.stack(joint, -1), l, d


def score(v, tab):
    far, g, j, l, d = tab
    x = normalize(torch.as_tensor(v[:, 0]).double())
    sim = (x @ x.T).numpy()
    r = np.argsort(-np.where(far, sim, -np.inf), axis=1, kind="stable")[:, :5]
    ix = np.arange(len(x))[:, None], r

    def avg(a):
        return np.nanmean(np.nanmean(a[ix], 1), 0)

    a = avg(g)
    return dict(
        G=float((a[1] + a[3:6].mean() + a[6]) / 3),
        J=float(avg(j).mean()),
        LC=float(avg(l)),
        DEM=float(avg(d)),
        raster=float((avg(l) + avg(d)) / 2),
    )


def ranks(z, distances, dev):
    z = normalize(z.to(dev).double())
    inds = []
    sims = []
    for i in range(0, len(z), 1000):
        u = z[i : i + 1000] @ z.T
        u[torch.arange(len(u)), torch.arange(len(u)) + i] = -torch.inf
        ix = []
        sc = []
        for nl in [False, True]:
            if nl:
                u.masked_fill_(
                    torch.as_tensor(distances[i : i + len(u)] < 2000, device=dev),
                    -torch.inf,
                )
            v, r = u.topk(11)
            assert v.isfinite().all()
            t = (v[:, :-1] == v[:, 1:]).any(1)
            if t.any():
                r[t] = u[t].argsort(descending=True, stable=True)[:, :11]
            ix.append(r[:, :10].cpu().numpy())
            sc.append(v[:, :10].cpu().numpy())
        inds.append(ix)
        sims.append(sc)
    ids = np.concatenate(inds, axis=1)
    scores = np.concatenate(sims, axis=1)
    meters = distances[np.arange(len(z))[:, None], ids]
    assert (meters[1] >= 2000).all()
    return dict(id=ids.astype("i"), score=scores, distance=meters)
