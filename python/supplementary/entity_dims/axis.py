"""Pairwise-complete axis agreement. Non-elongated buildings have no axis."""

import numpy as np
import pandas as pd
import torch
from common_dims import deltas, features, shape, states, trials
from data import frame, raw, take
from dimensions import config, out, plan
from panel import indices
from scipy.stats import rankdata
from torch.nn import functional as F


@torch.inference_mode()
def run(k, split):
    n = 8192 if split == "validation" else 32768
    ix = indices(split, k)["ix"][:n]
    a = take(raw(split, k), ix)
    centers = frame(split)[["center_x", "center_y"]].values[a["scene"].numpy()]
    q = np.arange(plan["queries"])
    rng = np.random.default_rng(config["probe_seed"])
    j = np.stack(
        [
            rng.choice(
                np.flatnonzero(np.linalg.norm(centers - centers[i], axis=1) >= 2000), 256, replace=False
            )
            for i in q
        ]
    )
    angle = shape(k, split, ix)["angle"]
    y = -abs((angle[q, None] - angle[j] + 90) % 180 - 90)
    good = np.isfinite(y)

    def norm(x):
        z = rankdata(np.where(good, x, np.nan), axis=1, nan_policy="omit")
        z = np.nan_to_num(z - (good.sum(1, keepdims=True) + 1) * 0.5)
        return z / np.maximum(np.linalg.norm(z, axis=1, keepdims=True), 1e-10)

    target = norm(y)
    rows = []
    for v in trials:
        for ep in sorted(set(states(v).values())):
            for stage, x in features(v, ep, k, split, ix).items():
                u = F.normalize(x.double())
                sims = (u[q] @ u.T).numpy()
                r = norm(np.take_along_axis(sims, j, axis=1))
                ok = (target != 0).any(1) & (r != 0).any(1)
                for state, epoch in states(v).items():
                    if epoch == ep:
                        rows.append(
                            {
                                "model": v,
                                "kind": k,
                                "split": split,
                                "stage": stage,
                                "state": state,
                                "epoch": ep,
                                "n": ok.sum(),
                                "rho_axis": (target * r).sum(1)[ok].mean(),
                            }
                        )
    return rows


if __name__ == "__main__":
    df = pd.DataFrame([r for k in "BR" for s in ["validation", "evaluation"] for r in run(k, s)])
    deltas(df, ["model", "kind", "split", "stage"]).to_csv(out / "axis.csv", index=False)
