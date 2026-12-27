import torch
import torch.nn.functional as F


def relation(q, k, bank, valid, lam=None):
    k, bank = k.detach(), bank.detach()
    t = (
        ((k @ bank.T) / (0.04 if lam is None else 0.05))
        .masked_fill(~valid, -torch.inf)
        .softmax(1)
    )
    s = (q @ bank.T / 0.1).masked_fill(~valid, -torch.inf)
    y = t
    if lam is not None:
        s = torch.cat([(q * k).sum(1, keepdim=True) / 0.1, s], 1)
        y = F.pad(t * (1 - lam), (1, 0), value=lam)
    log = s.log_softmax(1)
    return -(y * log.masked_fill(log.isneginf(), 0)).sum(1).mean(), t, log.exp(), y


def vic(x, y):
    inv = (x - y).square().mean()
    var = cov = 0
    for z in [x, y]:
        z = z - z.mean(0)
        c = z.T @ z / (len(z) - 1)
        var = var + 0.5 * F.relu(1 - (c.diag() + 1e-4).sqrt()).mean()
        cov = cov + (c - torch.diag(c.diag())).square().sum() / c.size(0)
    return 25 * inv + 25 * var + cov, (inv, var, cov)


@torch.no_grad()
def snapshot(i, view, ids, age, t, p, y, q, k, bank, valid):
    n = len(ids)

    def entropy(a):
        return -torch.special.xlogy(a, a).sum(-1)

    u = p[:, -n:]
    u = u / u.sum(1, keepdim=True).clamp_min(1e-30)
    js = entropy((u + t) / 2) - (entropy(t) + entropy(u)) / 2
    kl = (t * (t.clamp_min(1e-30).log() - u.clamp_min(1e-30).log())).sum(1)

    def group(a):
        return a.new_zeros((len(a), 2421)).scatter_add_(1, ids.expand_as(a), a)

    m = group(t)
    h = group(u)
    mult = ids.bincount(minlength=2421)
    assert not (t[~valid].any() or p[:, -n:][~valid].any())
    vals = [
        entropy(t).mean(),
        entropy(u).mean(),
        entropy(p).mean(),
        js.mean(),
        kl.mean(),
        entropy(m).mean(),
        m.max(1).values.mean(),
        (m.topk(5).indices[:, :, None] == h.topk(5).indices[:, None])
        .any(2)
        .float()
        .mean(),
        (mult > 0).sum(),
        mult.max(),
        age.float().mean(),
        age.max(),
        (group(valid.float()) > 0).float().sum(1).mean(),
        (q * k).sum(1).mean(),
        (p - y).abs().sum(1).mean() * 10,
    ]
    rec = dict(
        zip(
            "Ht Hs Hfull JS KL Hscene topmass overlap5 unique maxmult age oldest eligible pos force".split(),
            torch.stack(vals).tolist(),
        )
    )
    raw = dict(
        i=i[0],
        view=view[0],
        ids=ids,
        age=age,
        t=t[0],
        p=p[0],
        y=y[0],
        s=q[0] @ bank.T,
        teacher=k[0] @ bank.T,
    )
    return rec, {a: b.cpu().numpy() for a, b in raw.items()}
