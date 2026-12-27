"""Equal-mass fractional mark exchange. Geometry stays fixed."""

import numpy as np
import pandas as pd
import torch
from diagnose import network, raw
from scene import U, V, arrays, blocks, free, inputs, unit
from selection import epochs
from train_gs import jobs


@torch.no_grad()
def evaluate():
    z, t = arrays("evaluation")
    torch.set_num_threads(5)
    rows = []
    for j, (a, b) in enumerate(blocks):
        masses = z[:, 0, a : b - 3, 0].real
        idx = np.flatnonzero((masses > 0).sum(1) >= 2)
        idx = np.random.default_rng(204).choice(idx, 256, replace=False)
        z0 = torch.tensor(z[idx, 0], dtype=torch.complex128)
        t0 = torch.tensor(t[idx, 0], dtype=torch.float64)
        classes = np.argsort(-masses[idx], axis=1)[:, :2] + a
        i = np.arange(256)
        c, u = classes.T

        def change(h):
            first = z0[i, c, 0].real
            second = z0[i, u, 0].real
            x = h.clone()
            d = (h[i, c] * (second / first)[:, None] - h[i, u]) * 0.5
            x[i, c] -= d
            x[i, u] += d
            assert torch.allclose(x.sum(1), h.sum(1), atol=1e-9)
            return x

        z1 = change(z0)
        assert torch.allclose(z1[:, :, 0], z0[:, :, 0])
        g, h = inputs(torch.cat([z0, z1]))
        grid = torch.cat([t0, change(t0)])
        for k in free + [f"{m}-{s}" for m, s in jobs]:
            if k in free:
                y = raw(k, g, h, grid)
            else:
                d = U / "runs" / k
                y = network(d, epochs(d)[1])(torch.cat([g, h], -2).float())
            x, w = unit(y.double()).chunk(2)
            r = 1 - (x * w).sum(-1)
            rows.append([k, "BRP"[j], len(r), r.mean().item(), r.median().item()])
    pd.DataFrame(rows, columns=["model", "type", "n", "mean", "median"]).to_csv(
        V / "exchange.csv", index=False
    )


if __name__ == "__main__":
    evaluate()
