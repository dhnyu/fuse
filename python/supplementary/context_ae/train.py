import math
import sys
import time

import numpy as np
import pandas as pd
import torch
from batches import Data, config, key, loss, summarize, widths
from data import device
from links import base
from network import Model, depths, load_context_encoder


def save(obj, path):
    tmp = path.with_suffix(".tmp")
    torch.save(obj, tmp)
    tmp.replace(path)


def smoke(dev):
    d = Data("training", 7, dev, start=0, end=6)
    m = d.masks()
    args = d.args(m, 0, 6)
    for arch in depths:
        model = Model(config(key(arch)), widths).to(dev)
        z, w = model.encoder(*args)
        changed = d.h.clone()
        changed[m, 64:] = torch.randn_like(changed[m, 64:]) * 100
        alt = model.encoder(changed, *args[1:])[0]
        for x, y in zip(z, alt):
            torch.testing.assert_close(x, y, atol=2e-5, rtol=1e-4)
        for att in w:
            sums = att.new_zeros(len(m), 4).index_add_(0, d.i, att)
            torch.testing.assert_close(
                sums[sums[:, 0] > 0],
                torch.ones_like(sums[sums[:, 0] > 0]),
                rtol=1e-4,
                atol=1e-5,
            )
        value, _ = loss(model, z[-1], d.targets(m), d.labels, d.lane)
        value.backward()
        assert all(
            t.grad is not None and t.grad.isfinite().all() for t in model.parameters()
        )
        for n in [0, 1]:
            h = d.h[:n]
            out = model.encoder.encode(
                h, d.t[:n], (d.i[:0], d.j[:0], d.r[:0]), d.xy[:n]
            )
            assert torch.equal(out["contextualized_entity_embedding"][:, :96], h)
        print(arch, "PASS", value.item())


def train(name, dev, trainset, valid):
    folder = base / name
    folder.mkdir(exist_ok=True)
    cfg = config(name)
    if (folder / "done").exists():
        return
    model = Model(cfg, widths).to(dev)
    opt = torch.optim.AdamW(
        model.parameters(), lr=0.002, weight_decay=0.0001, fused=True
    )
    batches = list(trainset.batches(80000))
    vb = list(valid.batches())

    def epoch(d, bs, ep, update):
        model.train(update)
        m = d.masks(ep if update else 0)
        stats = []
        order = (
            np.random.default_rng(cfg["seed"] + ep).permutation(len(bs))
            if update
            else range(len(bs))
        )
        for j in order:
            u, v = bs[j]
            a, b = d.ptr[u], d.ptr[v]
            if a == b:
                continue
            args = d.args(m, u, v)
            ids = [torch.where(m[a:b] & (d.t[a:b] == k))[0] for k in range(3)]
            if not sum(map(len, ids)):
                continue
            with torch.set_grad_enabled(update):
                c = model.encoder(*args)[0][-1]
                value, stat = loss(model, c, ids, d.labels[a:b], d.lane[a:b])
                if update:
                    opt.zero_grad(set_to_none=True)
                    value.backward()
                    torch.nn.utils.clip_grad_norm_(model.parameters(), 1)
                    opt.step()
            stats.append(stat)
        out = summarize(torch.stack(stats).sum(0))
        assert all(math.isfinite(v) for v in out.values())
        return out

    history = []
    if (folder / "resume.pt").exists():
        ck = torch.load(folder / "resume.pt", map_location=dev, weights_only=True)
        model.load_state_dict(ck["model"])
        opt.load_state_dict(ck["opt"])
        history = ck["history"]
    for ep in range(len(history), 61):
        start = time.perf_counter()
        torch.cuda.reset_peak_memory_stats()
        lr = 0.002 * (
            ep / 3
            if ep <= 3
            else 0.05 + 0.95 * (1 + math.cos(math.pi * (ep - 3) / 57)) / 2
        )
        opt.param_groups[0]["lr"] = lr
        tr = epoch(trainset, batches, ep, ep > 0)
        mid = time.perf_counter()
        va = epoch(valid, vb, ep, False)
        end = time.perf_counter()
        history.append(
            dict(
                epoch=ep,
                lr=lr,
                seconds=mid - start,
                valid_s=end - mid,
                GiB=torch.cuda.max_memory_allocated() / 2**30,
                **tr,
                **{"val_" + k: v for k, v in va.items()},
            )
        )
        state = {"config": cfg, "epoch": ep, "model": model.state_dict()}
        save(state, folder / f"e{ep}.pt")
        save(dict(state, opt=opt.state_dict(), history=history), folder / "resume.pt")
        pd.DataFrame(history).to_csv(folder / "history.csv", index=False)
        print(
            name, ep, round(tr["loss"], 5), round(va["loss"], 5), round(end - start, 3)
        )
    best = int(np.argmin([r["val_loss"] for r in history]))
    for tag, ep in [("best", best), ("final", 60), ("init", 0)]:
        ck = torch.load(folder / f"e{ep}.pt", map_location="cpu", weights_only=True)
        save(ck, folder / (tag + ".pt"))
        model.load_state_dict(ck["model"])
        save(
            {"config": cfg, "epoch": ep, "encoder": model.encoder.state_dict()},
            folder / (tag + "_encoder.pt"),
        )
        check = load_context_encoder(folder / (tag + "_encoder.pt"), dev)
        with torch.inference_mode():
            args = valid.args(valid.masks(), *vb[0])
            torch.testing.assert_close(
                model.encoder(*args)[0][-1], check(*args)[0][-1], atol=3e-5, rtol=1e-4
            )
            z = check.encode(
                args[0],
                valid.t[valid.ptr[vb[0][0]] : valid.ptr[vb[0][1]]],
                args[3:],
                None,
            )
            assert torch.equal(z["contextualized_entity_embedding"][:, :96], args[0])
    (folder / "done").write_text(str(best))


if __name__ == "__main__":
    lock, dev = device(int(sys.argv[1]))
    torch.set_float32_matmul_precision("highest")
    if sys.argv[2] == "smoke":
        smoke(dev)
    else:
        last = None
        d = v = None
        for name in sys.argv[2:]:
            cfg = config(name)
            pair = cfg["graph"], cfg["pre"], cfg["region"]
            if pair != last:
                if last:
                    del d, v
                a, b = (
                    ("east", "west")
                    if pair[2] == "block"
                    else ("training", "validation")
                )
                d = Data(a, pair[0], dev, pair[1])
                v = Data(b, pair[0], dev, pair[1])
                last = pair
            train(name, dev, d, v)
