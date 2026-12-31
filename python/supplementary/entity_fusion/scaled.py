"""Sensitivity check on the MLP Fourier target scale, preserving the raw target run."""

import sys

import pandas as pd
import torch
from common_dims import deltas, m
from panel import indices, splits
from probe import metrics
from probes import small
from stages import data, features, fresh, prior, root, states


def run(v):
    rows = []
    for k in "BR":
        ix = [indices(s, k)["ix"] for s in splits]
        n, b = map(len, ix[:2])
        y = torch.cat([data(s, k)["geo"][i] for s, i in zip(splits, ix)])
        ok = torch.ones(len(y), dtype=torch.bool)
        scale = m["magscale"]["BR".index(k)]
        t = y.clone()
        t[:, :128] /= scale
        for ep in set(states(v).values()):
            z = [features(v, ep, k, s, i) for s, i in zip(splits, ix)]
            for stage in z[0]:
                if stage == "semantic":
                    continue
                x = torch.cat([a[stage] for a in z])
                p, choice = small(x, t, ok, n, b, None, "cpu")
                p[:, :128] *= scale
                for group, sl in [("validation", slice(0, b)), ("all", slice(b, b + 16384))]:
                    out = metrics("fourier", y[n:][sl], p[sl], None, None, m)
                    for state, val in states(v).items():
                        if ep == val:
                            rows.append(
                                dict(
                                    model=v,
                                    state=state,
                                    epoch=ep,
                                    kind=k,
                                    stage=stage,
                                    group=group,
                                    choice=choice,
                                    **out,
                                )
                            )
            print(v, k, ep)
    deltas(pd.DataFrame(rows), ["model", "kind", "stage", "group"]).to_csv(
        root / f"scaled_{v}.csv", index=False
    )


if __name__ == "__main__":
    run((prior if sys.argv[1] == "A" else fresh)[int(sys.argv[2])])
