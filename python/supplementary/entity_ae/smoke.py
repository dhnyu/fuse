import torch
from data import device, ip, kinds, load, move, raw, root, take
from encoder import load_entity_encoder
from objective import losses, phase_mask, statistics
from train import build, gradients, state

lock, dev = device(0)
data = {k: raw("training", k) for k in kinds}
m = statistics(data)
x, g = load(min(ip.glob("orig/*.pt")))[0]
init = {}
for v in ["E3", "E4", "E5"]:
    e, d = build(v, m, dev)
    for key, p in e.state_dict().items():
        if not key.startswith(("geometry", "mag.", "phase.")):
            assert torch.equal(p, init.setdefault(key, p.clone()))
    for ks, n in [("B", 1), ("BRP", 32)]:
        e, d = build(v, m, dev)
        a = {
            k: move(take(data[k], torch.linspace(0, len(data[k]["xy"]) - 1, n).long()), dev) for k in ks
        }
        if n > 1:
            hook = e.geometry.register_forward_hook(
                lambda *args: (_ for _ in ()).throw(AssertionError())
            )
            assert e.encode_type("P", a["P"])["geometry"].abs().sum() == 0
            hook.remove()
            for k, b in a.items():
                h = e.encode_type(k, b)["fused"]
                torch.testing.assert_close(
                    h.flip(0), e.encode_type(k, take(b, torch.arange(n - 1, -1, -1)))["fused"]
                )
                torch.testing.assert_close(
                    h[:1], e.encode_type(k, take(b, slice(1)))["fused"], atol=1e-5, rtol=1e-4
                )
                if k != "P":
                    mag, co, si = b["geo"].chunk(3, 1)
                    torch.testing.assert_close(co**2 + si**2, torch.ones_like(mag))
                    assert phase_mask(mag, 0.05).any(1).all()
            b = take(a["B"], slice(None))
            b["num"] = b["num"].clone()
            b["num"][:, 3] = 1
            h = e.encode_type("B", b)["fused"]
            l = losses(d, "B", b, h)
            b["num"][:, 1] = 99
            assert torch.equal(l, losses(d, "B", b, h))
        opt = torch.optim.AdamW([*e.parameters(), *d.parameters()], lr=0.004)

        def loss(mode="normal", a=a, e=e, d=d):
            terms = []
            for k, b in a.items():
                h = e.encode_type(k, b)["fused"]
                if mode == "zero":
                    h = h * 0
                if mode == "swap":
                    h = h.roll(1, 0)
                terms.append(losses(d, k, b, h))
            return torch.stack(terms).mean(0)

        l = loss()
        start = l.sum().item()
        assert min(val for key, val in gradients(e, l).items() if key.startswith("grad")) > 0
        for i in range(300):
            opt.zero_grad()
            loss().sum().backward()
            if i == 0:
                assert sum(p.grad.norm() for p in d.parameters() if p.grad is not None) > 0
            opt.step()
        end, zero, swap = [loss(key).sum().item() for key in ["normal", "zero", "swap"]]
        print(v, n, start, end, zero, swap)
        assert end < 0.35 * start and zero > end and (n == 1 or swap > end)
    e.cpu()
    torch.save(state(e, -1), root / "test.pt")
    net = load_entity_encoder(root / "test.pt")
    assert torch.equal(net((x, g)), e((x, g))) and not net((x, g)).requires_grad
print("PASS")
