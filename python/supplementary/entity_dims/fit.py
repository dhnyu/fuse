import itertools
import math
import sys
import time

import pandas as pd
import torch
from data import device, kinds, move, take
from dimensions import fixed_data, initialize, load_encoder, losses
from dimensions import out as directory


def names(e):
    return ["pos", "geo", "sem", "env"] if e.cfg["full"] else ["geo", "sem"]


def state(e, epoch):
    return {"config": e.cfg, "meta": e.meta, "encoder": e.state_dict(), "epoch": epoch}


def gradients(e, l):
    channels = names(e)
    params = list(e.parameters())
    rows = []
    for t in l:
        grads = torch.autograd.grad(t, params, retain_graph=True, allow_unused=True)
        rows.append(
            torch.cat(
                [(torch.zeros_like(p) if g is None else g).flatten() for p, g in zip(params, grads)]
            )
        )
    a = torch.stack(rows)
    u = torch.nn.functional.normalize(a)
    out = dict(zip(["grad_" + key for key in channels], a.norm(dim=1).tolist()))
    out.update(
        {
            "cos_" + channels[i] + "_" + channels[j]: (u[i] @ u[j]).item()
            for i, j in itertools.combinations(range(len(channels)), 2)
        }
    )
    return out


def run(e, d, arrays, steps, opt=None, epoch=0, diag=False):
    dev = d.scale.device
    c = e.cfg
    channels = names(e)
    rng = torch.Generator(device=dev).manual_seed(c["seed"] + epoch)
    order = {}
    for k, a in arrays.items():
        n = len(a["cat"])
        ix = torch.randperm(n, device=dev, generator=rng) if opt else torch.arange(n, device=dev)
        order[k] = ix.tensor_split(steps)
    log = {}
    sums = torch.zeros(3, len(channels), device=dev)
    for i in range(steps):
        with torch.set_grad_enabled(bool(opt) or (diag and i == 0)):
            terms = []
            for j, (k, a) in enumerate(arrays.items()):
                idx = order[k][i]
                b = take(a, idx)
                term = losses(d, k, b, e.encode_type(k, b)["fused"])
                sums[j] += term.detach() * (len(idx) / len(a["cat"]))
                terms.append(term)
            l = torch.stack(terms).mean(0)
            if diag and i == 0:
                log.update(gradients(e, l))
            if opt:
                opt.zero_grad(set_to_none=True)
                l.sum().backward()
                torch.nn.utils.clip_grad_norm_([*e.parameters(), *d.parameters()], 1.0)
                opt.step()
    assert sums.isfinite().all()
    log.update(zip(channels, sums.mean(0).tolist()))
    log.update(zip("BRP", sums.sum(1).tolist()))
    log["loss"] = sums.sum(1).mean().item()
    return log


@torch.no_grad()
def rank(e, val):
    a = torch.cat([e.encode_type(k, take(b, slice(None, 4096)))["fused"] for k, b in val.items()])
    s = torch.linalg.svdvals(a - a.mean(0))
    p = s / s.sum()
    return (-(p * p.clamp_min(1e-12).log()).sum()).exp().item()


def train(v, dev):
    torch.cuda.reset_peak_memory_stats(dev)
    out = directory / v
    out.mkdir()
    e, d = initialize(v, dev)
    c = e.cfg
    trainset, val = [
        {k: move(fixed_data(k, s, slice(None), c), dev) for k in kinds}
        for s in ("training", "validation")
    ]
    opt = torch.optim.AdamW(
        [*e.parameters(), *d.parameters()], lr=c["lr"], weight_decay=c["weight_decay"], fused=True
    )
    history = []
    best = float("inf")
    for ep in range(c["epochs"] + 1):
        t = time.monotonic()
        lr = c["lr"] * (
            ep / c["warmup"]
            if ep <= c["warmup"]
            else 0.05
            + 0.475 * (1 + math.cos(math.pi * (ep - c["warmup"]) / (c["epochs"] - c["warmup"])))
        )
        opt.param_groups[0]["lr"] = lr
        row = run(e, d, trainset, c["steps"], opt if ep else None, ep, True)
        row.update({"val_" + k: x for k, x in run(e, d, val, 40).items()})
        row.update(
            epoch=ep,
            rank=rank(e, val),
            lr=lr,
            seconds=time.monotonic() - t,
            GB=torch.cuda.max_memory_allocated(dev) / 1e9,
        )
        history.append(row)
        checkpoint = out / f"e{ep}.pt"
        torch.save(dict(**state(e, ep), decoder=d.state_dict()), checkpoint)
        if ep == 60:
            (out / "final.pt").symlink_to(checkpoint.name)
        if row["val_loss"] < best:
            best = row["val_loss"]
            torch.save(state(e, ep), out / "encoder.pt")
            (out / "best.pt").unlink(missing_ok=True)
            (out / "best.pt").symlink_to(checkpoint.name)
        pd.DataFrame(history).to_csv(out / "history.csv", index=False)
        print(v, ep, row["loss"], row["val_loss"], row["rank"], row["seconds"])

    loaded = load_encoder(out / "encoder.pt", dev)
    for k, a in val.items():
        torch.testing.assert_close(
            loaded(k, take(a, slice(128))),
            load_encoder(out / "best.pt", dev)(k, take(a, slice(128))),
            atol=0,
            rtol=0,
        )
    (out / "done").touch()


if __name__ == "__main__":
    lock, dev = device(int(sys.argv[1]))
    for v in sys.argv[2:]:
        if not (directory / v / "done").exists():
            train(v, dev)
