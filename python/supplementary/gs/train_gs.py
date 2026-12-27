import copy
import json
import sys
import time

import numpy as np
import pandas as pd
import torch
from bank import O
from evaluate import dest, getnet
from fit import objective, training_learning_rate
from learn import cols, metrics, rank, seeds
from scene import (
    U,
    arrays,
    blocks,
    correspondence,
    device,
    equal,
    inputs,
    mask,
    mix,
    names,
    semantic_score,
    unit,
)
from torch import nn


def mlp(d, out=128, hidden=256):
    return nn.Sequential(
        nn.Linear(d, hidden), nn.LayerNorm(hidden), nn.GELU(), nn.Linear(hidden, out)
    )


class Encoder(nn.Module):
    def __init__(self, k, s):
        super().__init__()
        self.k = k
        torch.manual_seed(s)
        self.lookup = nn.Parameter(
            torch.randn(len(names), 4) * 0.5, requires_grad=k != "Random"
        )
        if k == "A":
            self.net = mlp(15 * 257)
        elif k == "B":
            self.shared = mlp(257, 32, 64)
            self.net = mlp(15 * 32)
        else:
            self.net = mlp(12 * 257)
            if k == "D":
                self.fixed = getnet(
                    "G5", s, json.load(open(dest("G5", s) / "done"))["best"]
                ).requires_grad_(False)
        if k == "Ext":
            self.edge = json.load(open(U / "extended.json"))[0]
            self.extra = nn.Parameter(torch.randn(self.edge[-1], 4) * 0.5)

    def forward(self, x, sem=False, remove=""):
        g, h = x[..., :70, :].split([3, 67], -2)
        lookup = self.lookup
        rows = []
        for a, b in blocks:
            e = lookup[a:b]
            if remove == "mean":
                e = e[:-3].mean(0, keepdim=True).expand_as(e)
            rows.append(e.T @ h[..., a:b, :])
        if self.k == "Ext":
            for j, (a, b) in enumerate(zip(self.edge, self.edge[1:])):
                rows[j] = (
                    rows[j] + self.extra[a:b].T @ x[..., 70 + a : 70 + b, :]
                ) / 2**0.5
        y = torch.cat(rows, -2)
        if remove == "geo":
            g = torch.zeros_like(g)
        if remove == "sem":
            y = torch.zeros_like(y)
        if self.k in ("A", "B"):
            t = torch.cat([g, y], -2)
            if self.k == "B":
                t = self.shared(t)
            return self.net(t.flatten(-2))
        u = self.net(y.flatten(-2))
        if sem:
            return u
        f = self.fixed(g.flatten(-2)) if self.k == "D" else equal(g)
        return mix(f, u)


def data(split, dev, bank):
    z = arrays(split, bank)[0]
    return torch.cat(
        [
            torch.cat(inputs(torch.tensor(x, device=dev)), -2)
            for x in np.array_split(z, 12)
        ]
    )


def extended(split, dev):
    y = data(split, dev, split != "evaluation")
    edge = json.load(open(U / "extended.json"))[0]
    z = np.load(U / (split + "_extra.npy"), mmap_mode="r")
    out = y.new_empty(*y.shape[:-2], 70 + edge[-1], 257)
    out[..., :70, :] = y
    for i in range(0, len(z), 256):
        t = torch.tensor(z[i : i + 256], device=dev)
        for a, b in zip(edge, edge[1:]):
            u = t[..., a:b, :]
            out[i : i + 256, ..., 70 + a : 70 + b, :] = torch.cat(
                [u.real, u.imag[..., 1:]], -1
            ) / (u[..., 0].real.sum(-1)[..., None, None] + 1e-12)
    return out


def run(k, s, smoke):
    d = U / ("smoke" if smoke else "runs") / f"{k}-{s}"
    if (d / "done").exists():
        return
    d.mkdir(exist_ok=True, parents=True)
    torch.cuda.reset_peak_memory_stats()
    net = Encoder(k, s).to(dev)
    ema = copy.deepcopy(net).requires_grad_(False)
    par = [p for p in net.parameters() if p.requires_grad]
    tg = [q for p, q in zip(net.parameters(), ema.parameters()) if p.requires_grad]
    opt = torch.optim.AdamW(par, lr=0.001, weight_decay=0.0001, fused=True)
    order = torch.tensor(np.load(O / f"order{s}.npy"), device=dev)
    dim = net(tr[:2, 0]).size(-1)
    bank = torch.zeros(8192, dim, device=dev)
    ids = torch.full((8192,), -1, device=dev, dtype=torch.long)
    n = 3 if smoke else 201
    # Fixed part of D and Dp is stored once per run.
    dual = k not in ["A", "B"]
    hist = []
    init = net.lookup.detach().clone()
    t = time.time()

    @torch.no_grad()
    def test(e, log):
        torch.save(net.state_dict(), d / f"{e}.pt")
        v = net(val)
        scores = metrics(v)
        r = rank(v[:, 0], vm)[:, :5]
        log.update(
            epoch=e,
            semantic=semantic_score(
                tab, torch.as_tensor(r, device=dev, dtype=torch.long)
            ),
            **dict(zip(cols, scores.mean(0))),
        )
        log.update(
            {
                a + "_" + b: y
                for a, x in zip(["S1", "S2", "S3"], scores)
                for b, y in zip(cols, x)
            }
        )
        if dual:
            u = net(ev, True)
            if e == 0:
                geo = net(ev)[:, :-128]
                np.save(d / "geometry.npy", geo.cpu().numpy())

            np.save(d / f"z{e}.npy", u.cpu().numpy())
            z = net(ev)
            np.save(d / f"full{e}.npy", z.cpu().numpy())
        else:
            z = net(ev)
            np.save(d / f"z{e}.npy", z.cpu().numpy())
        assert z.isfinite().all()
        ids = rank(z, mask2)[:, :5]
        sims = (
            unit(z.double())[:, None, :]
            * unit(z.double())[torch.as_tensor(ids, device=dev, dtype=torch.long)]
        ).sum(-1)
        np.savez(d / f"r{e}.npz", id=ids.astype("int16"), score=sims.cpu().numpy())
        l = net.lookup
        cos = unit(l) @ unit(l).T
        log.update(
            lookup_var=l.var(0).mean().item(),
            move=(l - init).norm().item(),
            lookup_cos=cos.mean().item(),
            norm=z.norm(dim=1).mean().item(),
            **{f"sv{i}": a for i, a in enumerate(torch.linalg.svdvals(l).tolist())},
        )
        # sample entropy rank on fixed rows for low-cost monitoring
        u = unit(z[:1024])
        u = u - u.mean(0)
        w = torch.linalg.eigvalsh(u.T @ u).clamp_min(0)
        w = w / w.sum()
        log["rank"] = (-torch.special.xlogy(w, w).sum()).exp().item()
        log["seconds"] = time.time() - t
        hist.append(log)
        if e % 10 == 0:
            print(k, s, e, log["ce"], log["seconds"], flush=True)
            pd.DataFrame(hist).to_csv(d / "history.csv", index=False)

    test(0, {})
    for e in range(1, n):
        logs = []
        for b in range(76):
            step = (e - 1) * 76 + b
            i, _, view = order[e - 1, b].T
            x = tr[i[:, None], torch.stack((torch.zeros_like(view), view), 1)]
            opt.zero_grad(set_to_none=True)
            q = unit(net(x))
            key = unit(ema(x))
            count = min(step * 64, 8192)
            loss, valid = objective(q, key, i, bank[:count], ids[:count], ok)
            loss.backward()
            grad = nn.utils.clip_grad_norm_(par, 1.0)
            lr = training_learning_rate(step + 1, 0.001)
            opt.param_groups[0]["lr"] = lr
            opt.step()
            with torch.no_grad():
                torch._foreach_mul_(tg, 0.999)
                torch._foreach_add_(tg, par, alpha=0.001)
                off = step * 64 % 8192
                bank[off : off + 64] = key.flatten(0, 1)
                ids[off : off + 64] = i.repeat_interleave(2)
                gl = net.lookup.grad
                logs.append(
                    torch.stack(
                        [
                            loss.detach(),
                            grad,
                            valid.float().sum(1).mean(),
                            *(
                                (
                                    gl.norm(dim=0)
                                    if gl is not None
                                    else grad.new_zeros(4)
                                ).unbind()
                            ),
                        ]
                    )
                )
        test(
            e,
            dict(
                lr=lr,
                **dict(
                    zip(
                        "loss grad negatives grad0 grad1 grad2 grad3".split(),
                        torch.stack(logs).mean(0).tolist(),
                    )
                ),
            ),
        )
    pd.DataFrame(hist).to_csv(d / "history.csv", index=False)
    meta = dict(
        best=min(hist[1:], key=lambda x: x["ce"])["epoch"],
        semantic=max(hist[1:], key=lambda x: x["semantic"])["epoch"],
        seconds=time.time() - t,
        MiB=torch.cuda.max_memory_allocated() / 2**20,
        trainable=sum(p.numel() for p in par),
        total=sum(p.numel() for p in net.parameters()),
    )
    (d / "done").write_text(json.dumps(meta))
    print(k, s, meta, flush=True)


jobs = [(k, s) for s in seeds for k in ["A", "Dp", "D", "B", "Random"]]
if __name__ == "__main__":
    gpu = int(sys.argv[1])
    dev = device(gpu)
    ext = "ext" in sys.argv
    tr = extended("training", dev) if ext else data("training", dev, True)
    val = extended("validation", dev) if ext else data("validation", dev, True)
    ev = (extended("evaluation", dev) if ext else data("evaluation", dev, False))[:, 0]
    vm = mask("validation", dev)
    mask2 = mask("evaluation", dev)
    coords = torch.tensor(
        pd.read_csv(O / "training.csv")[["center_x", "center_y"]].values,
        device=dev,
        dtype=torch.float,
    )
    ok = torch.linalg.norm(coords[:, None] - coords, dim=2) >= 750
    tab = correspondence(torch.tensor(arrays("validation")[1][:, 0], device=dev))
    smoke = "smoke" in sys.argv
    if ext:
        jobs = [("Ext", s) for s in seeds]
    for k, s in jobs[:4] if smoke else jobs[gpu::2]:
        run(k, s, smoke)
