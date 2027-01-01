"""Extract frozen FM layers from complete scenes using the earlier inspector's edge split."""

import json
import os
import sys
from pathlib import Path

import ablation5_runtime as rt
import numpy as np
import pandas as pd
import torch
import yaml
from ablation5_models import encoder
from data import device, frame, ip, kinds, load, raw
from fuse_paths import path as data_path
from panel import indices, legacy, path, splits, stages


def network(model):
    # Retain the FM manifest and materializer. Resolve its two historical paths
    # relative to the dataset recorded in that same ablation configuration.
    run = rt.config()
    original = Path(run["output_root"]).parents[1]
    s10 = data_path("D", Path(run["s10_root"]).relative_to(original))
    body = json.loads((s10 / "model_manifest.json").read_text())["body"]
    spec = next(m for m in body["models"] if m["configuration_id"] == run["reuse"]["FM"])
    config = rt.ROOT / "config"
    c = rt.materialize_hyperparameter_configuration(
        spec["scientific_configuration"]["content"],
        yaml.safe_load((config / "training.yml").read_text()),
        yaml.safe_load((config / "model_inputs.yml").read_text()),
    )
    assert c["model"]["model"]["d"] == c["model"]["model"]["d_c"] == 256
    categories = data_path("D", Path(body["roots"]["categories"]).relative_to(original))
    net = encoder(
        c["model"], rt.validate_vocabulary_contract(rt.build_vocabulary(categories)), "FM"
    )
    base = Path(os.environ["BASE"])
    file = {
        "E0": base / "e0.pt",
        "E1": base / "e60.pt",
        "E2-15": ip / "R3/e15.pt",
        "E2-60": ip / "R3/e60.pt",
    }[model]
    net.load_state_dict(load(file))
    return net.requires_grad_(False).eval()


def forward(net, x, g):
    taps = {}

    def save(module, args, y):
        taps["fused"] = y

    hook = net.entity_norm.register_forward_hook(save)
    try:
        out = net(x, g)
    finally:
        hook.remove()
    taps.update(
        zip(
            stages,
            [out["modalities"][m] for m in ["relative", "geometry", "semantic", "environmental"]],
        )
    )
    taps["context"] = out["entity"]
    return taps


def merge(parts):
    xs, gs = zip(*parts)
    x = xs[0].copy()
    x["scene_ids"] = [s for a in xs for s in a["scene_ids"]]
    ptr = np.cumsum([0] + [len(a["entity_scene_index"]) for a in xs])
    x["entity_scene_index"] = torch.repeat_interleave(torch.arange(len(xs)), torch.tensor(np.diff(ptr)))
    for h in ["entities", "edges", "environment", "rasters"]:
        x[h] = {
            k: torch.cat(
                [
                    a[h][k] + int(i) if k.endswith("_row_index") or k == "edge_index" else a[h][k]
                    for a, i in zip(xs, ptr)
                ],
                int(k == "edge_index"),
            )
            for k in x[h]
        }
    return x, tuple(torch.cat(t) for t in zip(*gs))


def subset(x, g, keep):
    """Slice complete scenes. Preserve both entity row spaces and edge direction."""
    inds = x["entity_scene_index"]
    mask = keep[inds]
    new = mask.long().cumsum(0) - 1
    y = x.copy()
    y["scene_ids"] = [s for s, b in zip(x["scene_ids"], keep.tolist()) if b]
    y["entity_scene_index"] = (keep.long().cumsum(0) - 1)[inds[mask]]
    y["rasters"] = {k: a[keep] for k, a in x["rasters"].items()}
    y["environment"] = {k: a[mask] for k, a in x["environment"].items()}
    edges = x["edges"]["edge_index"]
    ok = mask[edges[0]]
    assert torch.equal(ok, mask[edges[1]])
    y["edges"] = {"edge_index": new[edges[:, ok]], "relation_mask": x["edges"]["relation_mask"][ok]}
    t = x["entities"]
    b = {}
    for k, a in t.items():
        prefix = k.split("_")[0] + "_row_index"
        if prefix in t:
            v = a[mask[t[prefix]]]
            b[k] = new[v] if k == prefix else v
        else:
            b[k] = a[mask]
    y["entities"] = b
    return y, tuple(a[mask] for a in g)


def edge_splits(x):
    """Replicate original, one-scene inference even for scenes lacking all edges."""
    n = len(x["scene_ids"])
    ix = x["entity_scene_index"]
    deg = torch.bincount(ix[x["edges"]["edge_index"][0]], minlength=n)
    isolated = (torch.bincount(ix, minlength=n) > 0) & (deg == 0)
    if not isolated.any():
        return [~isolated]
    return [keep for keep in (~isolated, isolated) if keep.any()]


def batches(split):
    if split == "training":
        for p in sorted(ip.glob("orig/*.pt")):
            rows = load(p)
            for i in range(0, len(rows), 32):
                yield merge(rows[i : i + 32])
    elif split == "validation":
        for p in sorted(ip.glob("val/*.pt")):
            yield load(p)[0]
    else:
        for p in sorted(ip.glob("eval/*.pt")):
            yield load(p)


def transfer(a, dev):
    if isinstance(a, torch.Tensor):
        return a.to(dev)
    if isinstance(a, dict):
        return {k: transfer(t, dev) for k, t in a.items()}
    if isinstance(a, tuple):
        return tuple(transfer(t, dev) for t in a)
    return a


@torch.inference_mode()
def extract(split, nets, dev, limit=False):
    ids = frame(split).scene_id.tolist()
    num = {s: i for i, s in enumerate(ids)}
    buffers = {}
    look = {}
    seen = {}
    for k in kinds:
        a = raw(split, k)
        idx = indices(split, k)["ix"]
        assert a["local"].max() < 100000
        look[k] = pd.Index((a["scene"][idx].long() * 100000 + a["local"][idx]).numpy())
        assert look[k].is_unique
        seen[k] = np.zeros(len(idx), int)
        for model in nets:
            buffers[model, k] = {
                s: torch.empty(len(idx), 256)
                for s in stages + ["context"]
                if k != "P" or s != "geometry"
            }
    for i, (xx, gg) in enumerate(batches(split)):
        for keep in edge_splits(xx):
            x, g = (xx, gg) if keep.all() else subset(xx, gg, keep)
            e = x["entities"]
            scene = torch.tensor([num[s] for s in x["scene_ids"]])[x["entity_scene_index"]]
            index = scene * 100000 + e["local_entity_id"].long()
            picks = {}
            for k, name in kinds.items():
                rows = e[name + "_row_index"]
                loc = look[k].get_indexer(index[rows].numpy())
                picks[k] = rows[loc >= 0].to(dev), loc[loc >= 0]
                seen[k][picks[k][1]] += 1
            x, g = transfer((x, g), dev)
            for model, net in nets.items():
                z = forward(net, x, g)
                for k, (rows, loc) in picks.items():
                    for s, buf in buffers[model, k].items():
                        buf[loc] = z[s][rows].cpu()
        if i % 50 == 0:
            print(split, i)
        if limit:
            return
    for (model, k), buf in buffers.items():
        assert (seen[k] == 1).all() and all(t.isfinite().all() for t in buf.values())
        torch.save(buf, path(model, split, k))


if __name__ == "__main__":
    if sys.argv[1] == "test":
        extract("training", {"E0": network("E0")}, "cpu", True)
    else:
        lock, dev = device(int(sys.argv[1]))
        nets = {v: network(v).to(dev) for v in legacy}
        for split in sys.argv[2:] or splits:
            extract(split, nets, dev)
