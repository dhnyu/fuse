import math
import sys
import time

import pandas as pd
import torch
from data import device, load, move, take
from dimensions import fixed_data, out
from dimensions import load_encoder as previous
from independent import geometry_loss, init, load_entity_encoder, restore, semantic_loss
from stages import fresh, root, run_name, seed_of


def groups(e, d):
    g = list(e.geometry.parameters()) + list(d.geo.parameters())
    s = list(e.lookup.parameters()) + list(e.sem.parameters()) + list(d.sem.parameters())
    assert not set(g) & set(s) and set(g + s) == {
        p for net in (e, d) for p in net.parameters() if p.requires_grad
    }
    return [g, s]


def transfer(e, d, ck):
    for obj, name in [(e, "encoder"), (d, "decoder")]:
        for key, t in obj.state_dict().items():
            if key.startswith(("sem.", "lookup.")):
                t.copy_(ck[name][key])


def save(e, d, ep):
    return {
        "config": e.cfg,
        "meta": e.meta,
        "encoder": e.state_dict(),
        "decoder": d.state_dict(),
        "epoch": ep,
    }


def smoke(dev):
    for v in fresh:
        e, d = init(v, dev)
        params = groups(e, d)
        ref = previous(out / run_name("E7-96", seed_of(v)) / "e0.pt", dev)
        a = {k: move(fixed_data(k, "training", slice(0, 64000, 1000), e.cfg), dev) for k in "BRP"}
        if e.cfg["entity"] == 96:
            for k, b in a.items():
                x = ref.encode_type(k, b)
                assert torch.equal(torch.cat([x["geometry"], x["semantic"]], 1), e(k, b))
                assert torch.equal(ref.type_code.weight, e.type_code.weight)
                assert torch.isfinite(e(k, b, True, True)).all()
        elif e.cfg["entity"] == 48:
            other, head = init(run_name("E8-64", seed_of(v)), dev)
            for k, b in a.items():
                assert torch.equal(other.semantic_code(k, b), e.semantic_code(k, b))
                assert torch.equal(head.sem[k](e.semantic_code(k, b)), d.sem[k](e.semantic_code(k, b)))
        b = a["B"]
        for i, func in enumerate([geometry_loss, semantic_loss]):
            loss = func(e, d, "B", b)
            assert all(
                t is None
                for t in torch.autograd.grad(loss, params[1 - i], allow_unused=True, retain_graph=True)
            )
            assert (
                sum(
                    t.norm()
                    for t in torch.autograd.grad(loss, params[i], allow_unused=True)
                    if t is not None
                )
                > 0
            )

        def reject(*args):
            raise AssertionError("POI geometry")

        hooks = [layer.register_forward_hook(reject) for layer in (e.geometry, d.geo)]
        d(e("P", a["P"]), "P")
        for h in hooks:
            h.remove()
        if seed_of(v) == 152973715:
            opts = [torch.optim.AdamW(p, lr=0.004) for p in params]
            for step in range(90):
                terms = [
                    sum(geometry_loss(e, d, k, a[k]) for k in "BR") / 2,
                    sum(semantic_loss(e, d, k, a[k]) for k in "BRP") / 3,
                ]
                if not step:
                    start = [t.item() for t in terms]
                for opt, t in zip(opts, terms):
                    opt.zero_grad(set_to_none=True)
                    t.backward()
                    opt.step()
            end = [t.item() for t in terms]
            print(v, start, end)
            assert all(y < x * 0.4 for x, y in zip(start, end))
        print(v, "independent")
    print("PASS")


def loop(e, d, arrays, steps, ep, opts, params, reuse):
    dev = e.magscale.device
    rng = torch.Generator(device=dev).manual_seed(e.cfg["seed"] + ep)
    order = {}
    for k, a in arrays.items():
        n = len(a["cat"])
        ix = torch.randperm(n, device=dev, generator=rng) if opts else torch.arange(n, device=dev)
        order[k] = ix.tensor_split(steps)
    sums = torch.zeros(5, device=dev)
    grad = {}
    with torch.set_grad_enabled(bool(opts)):
        for i in range(steps):
            batch = {k: take(a, order[k][i]) for k, a in arrays.items()}
            g = [geometry_loss(e, d, k, batch[k]) for k in "BR"]
            s = [] if reuse else [semantic_loss(e, d, k, batch[k]) for k in "BRP"]
            for j, (term, k) in enumerate(zip(g + s, "BRBRP")):
                sums[j] += term.detach() * len(order[k][i]) / len(arrays[k]["cat"])
            if opts:
                for opt, p, terms, key in zip(opts, params, [g, s], ["geo", "sem"]):
                    opt.zero_grad(set_to_none=True)
                    torch.stack(terms).mean().backward()
                    norm = torch.nn.utils.clip_grad_norm_(p, 1.0)
                    if not i:
                        grad["grad_" + key] = float(norm)
                    opt.step()
    assert sums.isfinite().all()
    return dict(zip(["geo_B", "geo_R", "sem_B", "sem_R", "sem_P"], sums.tolist())) | grad


def train(v, dev):
    folder = root / v
    folder.mkdir()
    torch.cuda.reset_peak_memory_stats()
    e, d = init(v, dev)
    c = e.cfg
    reuse = c["entity"] == 48
    if reuse:
        src = root / run_name("E8-64", seed_of(v))
        prior = pd.read_csv(src / "history.csv")
        assert len(prior) == 61
    datasets = [
        {k: move(fixed_data(k, s, slice(None), c), dev) for k in ("BR" if reuse else "BRP")}
        for s in ("training", "validation")
    ]
    params = groups(e, d)
    opts = [
        torch.optim.AdamW(p, lr=c["lr"], weight_decay=c["weight_decay"], fused=True)
        for p in params[: 1 if reuse else 2]
    ]
    history = []
    for ep in range(61):
        if reuse:
            transfer(e, d, load(src / f"e{ep}.pt"))
        start = time.monotonic()
        lr = c["lr"] * (ep / 3 if ep <= 3 else 0.05 + 0.475 * (1 + math.cos(math.pi * (ep - 3) / 57)))
        for opt in opts:
            opt.param_groups[0]["lr"] = lr
        row = loop(e, d, datasets[0], 96, ep, opts if ep else None, params, reuse)
        row.update(
            {"val_" + key: x for key, x in loop(e, d, datasets[1], 40, ep, None, params, reuse).items()}
        )
        if reuse:
            for name in prior.columns:
                if "sem" in name:
                    row[name] = prior.loc[ep, name]
        for prefix in ("", "val_"):
            for name, ks in [("geo", "BR"), ("sem", "BRP")]:
                row[prefix + name] = sum(row[prefix + name + "_" + k] for k in ks) / len(ks)
            row[prefix + "loss"] = row[prefix + "geo"] + row[prefix + "sem"]
        row.update(
            epoch=ep,
            lr=lr,
            seconds=time.monotonic() - start,
            GB=torch.cuda.max_memory_allocated() / 1e9,
        )
        history.append(row)
        torch.save(save(e, d, ep), folder / f"e{ep}.pt")
        pd.DataFrame(history).to_csv(folder / "history.csv", index=False)
        print(v, ep, row["val_geo"], row["val_sem"], row["seconds"])
    a = pd.DataFrame(history)
    g, s, j = [int(a[key].idxmin()) for key in ["val_geo", "val_sem", "val_loss"]]
    for key, n in [("geometry_best", g), ("semantic_best", s), ("joint", j), ("final", 60)]:
        (folder / (key + ".pt")).symlink_to(f"e{n}.pt")
    e, d = restore(v, g)
    transfer(e, d, load(folder / f"e{s}.pt"))
    ck = save(e, d, g if g == s else 61) | {"geometry_epoch": g, "semantic_epoch": s}
    torch.save(ck, folder / "best.pt")
    del ck["decoder"]
    torch.save(ck, folder / "encoder.pt")
    solo = load_entity_encoder(folder / "encoder.pt")
    for k in "BRP":
        b = fixed_data(k, "validation", slice(512), c)
        assert torch.equal(solo(k, b), e(k, b))
    (folder / "done").touch()


if __name__ == "__main__":
    lock, dev = device(int(sys.argv[1]))
    if "smoke" in sys.argv:
        smoke(dev)
    else:
        for i in map(int, sys.argv[2:]):
            if not (root / fresh[i] / "done").exists():
                train(fresh[i], dev)
