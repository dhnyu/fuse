"""Freeze the E7 diagnosis before optimizing E8."""

import pandas as pd
import torch
from dimensions import out
from stages import encoder, prior, root, states


def record():
    rows = []
    for v in prior:
        for state, ep in states(v).items():
            e = encoder(v, ep)
            W = e.fuse[0].weight[:, :96].double()
            s = torch.linalg.svdvals(W)
            rows.append(
                {
                    "model": v,
                    "state": state,
                    "epoch": ep,
                    "rank": torch.linalg.matrix_rank(W).item(),
                    "sigma_min": s.min().item(),
                    "sigma_max": s.max().item(),
                    "condition": (s.max() / s.min()).item(),
                }
            )
    pd.DataFrame(rows).to_csv(root / "spectrum.csv", index=False)
    tables = []
    for k, key in [("B", "A9_f1"), ("R", "ROAD_RANK_f1"), ("P", "path5_acc")]:
        for v in prior:
            a = pd.read_csv(root / f"linear_{k}_{v}.csv").query('group=="validation"')
            ref = pd.read_csv(out / f"probe_{k}_{v}.csv").query('group=="validation"')
            check = a.merge(ref, on=["model", "stage", "state", "group"], suffixes=("", "_ref"))
            assert (check[key] - check[key + "_ref"]).abs().max() < 1e-6
            tables.append(
                a[["model", "stage", "state", "kind", key, "delta_" + key]].rename(
                    columns={key: "score", "delta_" + key: "delta"}
                )
            )
    x = pd.concat(tables)
    x.to_csv(root / "phaseA.csv", index=False)
    print(
        x.query("state=='best'")
        .pivot_table(index=["model", "kind"], columns="stage", values="score")
        .round(4)
    )


if __name__ == "__main__":
    record()
