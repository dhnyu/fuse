import torch
from data import device, kinds, move, take
from dimensions import fixed_data, initialize, losses, runs, seeds
from fit import gradients

lock, dev = device(0)
for seed in seeds:
    common = {}
    for run in runs:
        if (int(run.split("_")[1]) if "_" in run else seeds[0]) != seed:
            continue
        e, d = initialize(run, dev)
        for mod, obj in enumerate([e, d]):
            for key, p in obj.named_parameters():
                assert torch.equal(p, common.setdefault((mod, key, p.shape), p.detach().clone())), key
        data = {k: move(fixed_data(k, "training", slice(0, 64000, 1000), e.cfg), dev) for k in kinds}
        for k, a in data.items():
            if not d.full:
                assert (
                    not set(a) & {"xy", "bg", "scene", "local"}
                    and not hasattr(e, "pos")
                    and not hasattr(d, "xy")
                )
            h = e(k, a)
            torch.testing.assert_close(h[:2], e(k, take(a, slice(2))), atol=1e-5, rtol=1e-4)
            assert h.shape == (64, e.cfg["entity"])
        hook = e.geometry.register_forward_hook(lambda *args: (_ for _ in ()).throw(AssertionError()))
        e("P", data["P"])
        hook.remove()
        if seed != seeds[0]:
            continue
        opt = torch.optim.AdamW([*e.parameters(), *d.parameters()], lr=0.004)
        for it in range(90):
            l = torch.stack([losses(d, k, a, e(k, a)) for k, a in data.items()]).mean(0)
            if it == 0:
                start = l.sum().item()
                assert min(t for k, t in gradients(e, l).items() if k.startswith("grad")) > 0
            opt.zero_grad()
            l.sum().backward()
            opt.step()
        print(run, start, l.sum().item())
        assert l.sum().item() < start * 0.3
print("PASS")
