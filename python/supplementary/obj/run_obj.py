import copy
import hashlib
import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from objectives import relation, snapshot, vic
from train_gs import (
    Encoder,
    O,
    U,
    arrays,
    cols,
    correspondence,
    data,
    device,
    inputs,
    mask,
    metrics,
    objective,
    rank,
    seeds,
    semantic_score,
    training_learning_rate,
    unit,
)

X = Path(os.environ["X"])
models = "O1 O2 O3 O4 O5 O6 O7 O2-M O4-M".split()
jobs = [(k, s) for s in seeds for k in models]


def challenge(split, dev):
    x = data(split, dev, True)
    a = torch.cat(inputs(torch.tensor(np.load(X / (split + ".npy")), device=dev)), -2)
    return torch.cat([x[:, :1], a, x[:, 1:]], 1)


def run(k, s, smoke):
    d = X / ("test" if smoke else "runs") / f"{k}-{s}"
    if (d / "done").exists():
        return
    d.mkdir(exist_ok=True, parents=True)
    torch.cuda.reset_peak_memory_stats()
    net = Encoder("A", s)
    init = hashlib.sha256(
        b"".join(x.detach().numpy().tobytes() for x in net.parameters())
    ).hexdigest()
    old = U / "runs" / f"A-{s}"
    assert all(
        torch.equal(x, net.state_dict()[a])
        for a, x in torch.load(old / "0.pt", map_location="cpu").items()
    )
    net.to(dev)
    par = list(net.parameters())
    assert sum(x.numel() for x in par) == 1020812
    opt = torch.optim.AdamW(par, lr=0.001, weight_decay=0.0001, fused=True)
    order = torch.tensor(np.load(O / f"order{s}.npy"), device=dev)
    mem = k.endswith("-M")
    lam = {"O3": 0.25, "O4": 0.5, "O5": 0.75, "O4-M": 0.5}.get(k)
    if k != "O6":
        ema = copy.deepcopy(net).requires_grad_(False)
        tg = list(ema.parameters())
        cap = 2421 if mem else 8192
        ids = torch.arange(cap, device=dev) % 2421
        stamp = torch.zeros_like(ids)
        bank = unit(ema(tr[:, 0]))[ids]
    start = time.time()
    hist = []

    @torch.no_grad()
    def test(e, log):
        torch.save(net.state_dict(), d / f"{e}.pt")
        v = net(val)
        scores = metrics(v)
        r = rank(v[:, 0], vm)[:, :5].astype(int)
        a = np.nanmean(np.nanmean(geo[np.arange(1000)[:, None], r], 1), 0)
        log.update(
            epoch=e,
            geometry=(a[1] + a[3:6].mean() + a[6]) / 3,
            semantic=semantic_score(tab, torch.as_tensor(r, device=dev)),
            **dict(zip(cols, scores.mean(0))),
        )
        log.update(
            {
                k + "_" + b: y
                for k, x in zip(["A0", "S1", "S2", "S3"], scores)
                for b, y in zip(cols, x)
            }
        )
        z = net(ev)
        assert z.isfinite().all()
        np.save(d / f"z{e}.npy", z.cpu().numpy())
        ix = rank(z, mask2)
        u = unit(z.double())
        sim = (
            u[:, None] * u[torch.as_tensor(ix[:, :5], device=dev, dtype=torch.long)]
        ).sum(-1)
        np.savez(
            d / f"r{e}.npz",
            id=ix[:, :5].astype("int16"),
            score=sim.cpu().numpy(),
            ten=ix.astype("int16"),
        )
        u -= u.mean(0)
        w = torch.linalg.eigvalsh(u.T @ u).clamp_min(0)
        w = w / w.sum()
        if e == 0:
            initial.extend([u, ix, net.lookup.clone()])
        u0, r0, l0 = initial
        cka = (u.T @ u0).square().sum() / ((u.T @ u).norm() * (u0.T @ u0).norm())
        l = net.lookup
        log.update(
            cka=cka.item(),
            init10=(ix[:, :, None] == r0[:, None, :]).any(-1).mean(),
            lookup_var=l.var(0).mean().item(),
            move=(l - l0).norm().item(),
            norm=z.norm(dim=1).mean().item(),
            rank=(-torch.special.xlogy(w, w).sum()).exp().item(),
            pr=1 / w.square().sum().item(),
            **{f"sv{i}": a for i, a in enumerate(torch.linalg.svdvals(l).tolist())},
        )
        z = unit(net(tr[:, :2]))
        t = unit(ema(tr[:, 0])) if k != "O6" else z[:, 0]
        np.save(d / f"t{e}.npy", torch.cat([z, t[:, None]], 1).cpu().numpy())
        log["seconds"] = time.time() - start
        hist.append(log)
        if e % 10 == 0 or smoke:
            print(d.name, e, log["ce"], log["seconds"], flush=True)
            pd.DataFrame(hist).to_csv(d / "history.csv", index=False)

    initial = []
    test(0, {})
    for e in range(1, 2 if smoke else 201):
        logs = []
        rec = {}
        for b in range(76):
            step = (e - 1) * 76 + b
            i, _, view = order[e - 1, b].T
            x = tr[i[:, None], torch.stack((torch.zeros_like(view), view), 1)]
            opt.zero_grad(set_to_none=True)
            if k == "O6":
                z = net(x)
                loss, parts = vic(z[:, 0], z[:, 1])
                if b == 75:
                    sd = z[:, 0].detach().std(0)
                    rec.update(
                        sd=sd.mean().item(),
                        dead=(sd < 0.01).float().mean().item(),
                        covrank=torch.linalg.matrix_rank(
                            z[:, 0].detach() - z[:, 0].detach().mean(0)
                        ).item(),
                    )
                    np.save(d / f"sd{e}.npy", sd.cpu().numpy())
            elif k == "O1":
                q = unit(net(x))
                key = unit(ema(x))
                n = min(step * 64, 8192)
                loss, valid = objective(q, key, i, bank[:n], ids[:n], ok)
                if b == 75:
                    ref = torch.cat([key.flatten(0, 1), bank[:n]])
                    rid = torch.cat([i.repeat_interleave(2), ids[:n]])
                    age = torch.cat([torch.zeros_like(rid[:64]), step - stamp[:n]])
                    _, t, p, y = relation(q[:, 1].detach(), key[:, 0], ref, valid, 1.0)
                    rec, raw = snapshot(
                        i, view, rid, age, t, p, y, q[:, 1], key[:, 0], ref, valid
                    )
            else:
                q = unit(net(x[:, 1]))
                key = unit(ema(x[:, 0]))
                valid = ok[i[:, None], ids]
                loss, t, p, y = relation(q, key, bank, valid, lam)
                if b == 75:
                    rec, raw = snapshot(
                        i, view, ids, step - stamp, t, p, y, q, key, bank, valid
                    )
            loss.backward()
            grad = torch.nn.utils.clip_grad_norm_(par, 1.0)
            lr = training_learning_rate(step + 1, 0.001)
            opt.param_groups[0]["lr"] = lr
            opt.step()
            with torch.no_grad():
                if k not in ("O6", "O7"):
                    torch._foreach_mul_(tg, 0.999)
                    torch._foreach_add_(tg, par, alpha=0.001)
                if k != "O6":
                    count = 64 if k == "O1" else 32
                    off = step * count % cap
                    dest = i if mem else slice(off, off + count)
                    bank[dest] = key.reshape(-1, 128)
                    if not mem:
                        ids[dest] = i.repeat_interleave(count // 32)
                    stamp[dest] = step
                logs.append(
                    torch.stack(
                        [
                            loss.detach(),
                            grad,
                            *net.lookup.grad.norm(dim=0).unbind(),
                            *(parts if k == "O6" else []),
                        ]
                    ).detach()
                )
        if k != "O6":
            np.savez(d / f"queue{e}.npz", **raw)
        rec.update(
            zip(
                "loss grad g0 g1 g2 g3 inv var cov".split(),
                torch.stack(logs).mean(0).tolist(),
            )
        )
        assert np.isfinite(rec["loss"])
        test(e, dict(rec, lr=lr))
    h = pd.DataFrame(hist[1:])
    meta = dict(
        init=init,
        best=int(h.ce.argmin() + 1),
        semantic=int(h.semantic.argmax() + 1),
        geometry=int(h.geometry.argmax() + 1),
        seconds=time.time() - start,
        MiB=torch.cuda.max_memory_allocated() / 2**20,
    )
    (d / "done").write_text(json.dumps(meta))
    print(k, s, meta)


if __name__ == "__main__":
    gpu = int(sys.argv[1])
    dev = device(gpu)
    tr = data("training", dev, True)
    val = challenge("validation", dev)
    ev = data("evaluation", dev, False)[:, 0]
    vm = mask("validation", dev)
    mask2 = mask("evaluation", dev)
    coords = torch.tensor(
        pd.read_csv(O / "training.csv")[["center_x", "center_y"]].values,
        device=dev,
        dtype=torch.float,
    )
    ok = torch.linalg.norm(coords[:, None] - coords, dim=2) >= 750
    tab = correspondence(torch.tensor(arrays("validation")[1][:, 0], device=dev))
    geo = np.load(X / "geo.npy")
    smoke = "smoke" in sys.argv
    for k, s in jobs[:9] if smoke else jobs[gpu::2]:
        run(k, s, smoke)
