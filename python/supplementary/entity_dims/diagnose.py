"""Checkpoint, window and resource checks with frozen weights."""

import sys
import time

import numpy as np
import pandas as pd
import torch
from common_dims import best, folder, inputs, old, read_net, source_rows, states
from data import device, load, move, raw, w
from dimensions import load_encoder, out, runs
from panel import indices, metadata
from retrieval import geometry
from torch import nn
from torch.nn import functional as F


def pairs(k):
    t = metadata("evaluation", k)
    j = np.load(w / f"meta/{k}_by_source.npy", mmap_mode="r")
    r = t["source"][j]
    ix = np.flatnonzero(r[1:] == r[:-1])
    np.random.default_rng(34).shuffle(ix)
    groups = {"same": []}
    if k != "P":
        groups["cut"] = []
    seen = set()
    for n in ix[:150000]:
        i, l = j[n : n + 2]
        if r[n] in seen or t["scene"][i] == t["scene"][l]:
            continue
        if k == "P" or geometry(k, t[i]).equals_exact(geometry(k, t[l]), 0):
            name = "same"
        elif t["clipped"][i] or t["clipped"][l]:
            name = "cut"
        else:
            continue
        if len(groups[name]) < 2048:
            seen.add(r[n])
            groups[name].append([i, l])
        if min(map(len, groups.values())) >= 2048:
            break
    if k == "P":
        rows = source_rows("evaluation")
        first = {}
        groups["path"] = []
        for i in indices("evaluation", k)["ix"]:
            if rows[i] in first:
                groups["path"].append([i, first.pop(rows[i])])
            else:
                first[rows[i]] = i
            if len(groups["path"]) == 2048:
                break
    return {g: np.array(x).T for g, x in groups.items() if x}


def distribution(h):
    s = torch.linalg.svdvals(h - h.mean(0))
    p = s / s.sum()
    rank = (-torch.special.xlogy(p, p).sum()).exp().item()
    u = F.normalize(h)
    sim = (u * u.roll(len(h) // 2, 0)).sum(1).numpy()
    mean = (u.sum(0).square().sum() - u.square().sum()) / (len(h) * (len(h) - 1))
    return dict(
        dim=h.shape[1],
        rank=rank,
        ratio=rank / h.shape[1],
        cos=mean.item(),
        p05=np.quantile(sim, 0.05),
        p50=np.median(sim),
        p95=np.quantile(sim, 0.95),
        unique=len(torch.unique(h, dim=0)),
        n=len(h),
        **{f"var{i}": x for i, x in enumerate(h.var(0).tolist())},
    )


@torch.inference_mode()
def check():
    window = []
    ranks = []
    audit = []
    tables = {k: (raw("evaluation", k), pairs(k)) for k in "BRP"}
    shared = {}
    for v in old + runs:
        print(v, flush=True)
        hist = pd.read_csv(folder(v) / "history.csv")
        assert list(hist.epoch) == list(range(61)) and hist.val_loss.idxmin() == best(v)
        if v in runs:
            for ep in range(61):
                obj = load(out / v / f"e{ep}.pt")
                assert obj["epoch"] == ep and all(
                    torch.isfinite(t).all() for key in ["encoder", "decoder"] for t in obj[key].values()
                )
                if ep == 0:
                    for key in ["encoder", "decoder"]:
                        for name, t in obj[key].items():
                            assert torch.equal(
                                t, shared.setdefault((obj["config"]["seed"], key, name, t.shape), t)
                            )
            alone = load_encoder(out / v / "encoder.pt")
            assert "decoder" not in load(out / v / "encoder.pt")
        audit.append(
            {"model": v, "best": best(v), "seconds": hist.seconds.sum(), "peak": hist.GB.max()}
        )
        for state, ep in states(v).items():
            e, _d = read_net(v, ep)
            hs = []
            for k, (a, groups) in tables.items():
                ix = indices("evaluation", k)["ix"][:4096]
                b = inputs(v, e, k, "evaluation", ix, a)
                h = e.encode_type(k, b)["fused"]
                if v in runs and state == "best":
                    assert torch.equal(alone(k, b), h)
                hs.append(h)
                ranks.append(dict(model=v, state=state, kind=k, **distribution(h)))
                for g, (i, j) in groups.items():
                    x, y = [inputs(v, e, k, "evaluation", u, a) for u in [i, j]]
                    for mode in [g] + (["window_only"] if g == "same" else []):
                        if mode == "window_only":
                            y = {key: y[key] if key in ["xy", "bg"] else x[key] for key in x}
                        l, r = [e.encode_type(k, z)["fused"] for z in (x, y)]
                        same = torch.stack(
                            [
                                (x[key] == y[key]).all(1)
                                for key in x
                                if key in ["cat", "num", "geo", "valid"]
                            ]
                        ).all(0)
                        if v.startswith("E7"):
                            assert torch.equal(l[same], r[same])
                        window.append(
                            {
                                "model": v,
                                "state": state,
                                "kind": k,
                                "group": mode,
                                "n": len(i),
                                "same": int(same.sum()),
                                "exact": int((l == r).all(1).sum()),
                                "cos": F.cosine_similarity(l, r).mean().item(),
                                "distance": (l - r).norm(dim=1).mean().item(),
                            }
                        )
            ranks.append(dict(model=v, state=state, kind="mixed", **distribution(torch.cat(hs))))
    for name, rows in [("audit", audit), ("window", window), ("rank", ranks)]:
        pd.DataFrame(rows).to_csv(out / f"{name}.csv", index=False)


@torch.inference_mode()
def bench():
    _lock, dev = device(0)
    result = []
    for v in old + runs:
        e, d = read_net(v, best(v), dev)
        for k in "BRP":
            b = move(inputs(v, e, k, "evaluation", slice(8192), raw("evaluation", k)), dev)
            cost = {}
            for key, net in [("enc", e), ("dec", d)]:
                mac = []
                hooks = []
                for name, mod in net.named_children():
                    cost[key + "_" + name] = sum(t.numel() for t in mod.parameters())
                for mod in net.modules():
                    if isinstance(mod, nn.Linear):
                        hooks.append(
                            mod.register_forward_hook(
                                lambda layer, _, y, mac=mac: mac.append(layer.weight.numel())
                            )
                        )
                if net is e:
                    h = e.encode_type(k, b)["fused"]
                else:
                    d(h, k)
                for hook in hooks:
                    hook.remove()
                cost[key] = sum(p.numel() for p in net.parameters())
                cost[key + "_mac"] = sum(mac)
            del h
            for _ in range(10):
                e.encode_type(k, b)
            torch.cuda.synchronize()
            torch.cuda.reset_peak_memory_stats()
            base = torch.cuda.memory_allocated()
            start = time.perf_counter()
            for _ in range(100):
                e.encode_type(k, b)
            torch.cuda.synchronize()
            result.append(
                dict(
                    model=v,
                    kind=k,
                    per_sec=819200 / (time.perf_counter() - start),
                    peak_MB=(torch.cuda.max_memory_allocated() - base) / 1e6,
                    **cost,
                )
            )
    pd.DataFrame(result).to_csv(out / "cost.csv", index=False)


if __name__ == "__main__":
    if "gpu" in sys.argv:
        bench()
    else:
        check()
