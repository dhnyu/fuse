import numpy as np
import torch as t
from objectives import relation, vic
from run_obj import Encoder, U, X, models

t.manual_seed(10)
q, k, b = [t.randn(n, 8, dtype=t.double, requires_grad=True) for n in (7, 7, 31)]
mask = t.rand(7, 31) > 0.2
for lam in [None, 0.25, 0.5, 0.75, 1]:
    l, h, p, y = relation(q, k, b, mask, lam)
    assert (p[..., -31:][~mask] == 0).all() and (h[~mask] == 0).all()
    for z in [p, h, y]:
        assert t.allclose(z.sum(1), t.ones_like(z[:, 0]))
    if lam is not None:
        assert (y[:, 0] == lam).all()
    ref = []
    for i, m in enumerate(mask):
        a = b[m].detach()
        target = ((a @ k[i].detach()) / (0.04 if lam is None else 0.05)).softmax(0)
        if lam is not None:
            a = t.cat([k[i : i + 1].detach(), a])
            target = t.cat([target.new_tensor([lam]), target * (1 - lam)])
        ref.append(-(target * (a @ q[i] * 10).log_softmax(0)).sum())
    r = t.stack(ref).mean()
    t.testing.assert_close(l, r)
    g = t.autograd.grad(l, [q, k, b], allow_unused=True)
    assert g[1:] == (None, None)
    t.testing.assert_close(g[0], t.autograd.grad(r, q)[0])
    print(lam, float((l - r).detach()))
l, _ = vic(q, k)
r = 25 * (q - k).square().mean()
for z in [q, k]:
    c = t.cov(z.T)
    r = (
        r
        + 12.5 * (1 - (z.var(0) + 1e-4).sqrt()).relu().mean()
        + c.triu(1).square().sum() * 2 / 8
    )
t.testing.assert_close(l, r)
t.testing.assert_close(t.autograd.grad(l, q), t.autograd.grad(r, q))
a = relation(q * 0.1, q * 0.04, b, mask)
t.testing.assert_close(a[1], a[2])
assert Encoder("A", 101)(t.zeros(2, 70, 257)).isfinite().all()
for m in models:
    d = X / "test" / (m + "-152973715")
    np.testing.assert_equal(
        np.load(d / "z0.npy"), np.load(U / "runs/A-152973715/z0.npy")
    )
for e in [0, 1]:

    def state(d):
        return t.load(d / f"{e}.pt", map_location="cpu")

    x, y = state(X / "test/O1-152973715"), state(U / "runs/A-152973715")
    print(e, max((x[a] - y[a]).abs().max().item() for a in x))
    for a in x:
        t.testing.assert_close(x[a], y[a])
# Bias-free EMA formula and an independent single-direction positive CE
old = t.randn(8, 4, dtype=t.double)
online = t.randn_like(old)
teacher = old.clone()
t._foreach_mul_([teacher], 0.999)
t._foreach_add_([teacher], [online], alpha=0.001)
t.testing.assert_close(teacher, old * 0.999 + online * 0.001)
r = relation(q, k, b, mask, 1.0)[0]
logits = t.cat([(q * k).sum(1, keepdim=True), (q @ b.T).masked_fill(~mask, -t.inf)], 1)
t.testing.assert_close(
    r, t.nn.functional.cross_entropy(logits / 0.1, t.zeros(len(q), dtype=t.long))
)
for n in [1, 7]:
    z = t.zeros(n, 8)
    assert t.isfinite(relation(z, z, b.float(), mask[:n])[0])
assert t.isfinite(vic(t.zeros(32, 128), t.zeros(32, 128))[0])
