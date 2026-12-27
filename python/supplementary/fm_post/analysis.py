"""Chronology, validation and paired geographic comparisons. No model fitting."""

import json
import os
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from threadpoolctl import threadpool_limits

out = Path(os.environ["OUT"])
root = out / "main"
report = Path(os.environ["REPORT"])
selected = json.loads((report / "selection.json").read_text())
keys = [
    "G",
    "J",
    "J100",
    "B2",
    "B5",
    "B10",
    "Rbuf",
    "axis",
    "R50",
    "KDE",
    "Global",
    "Conditional",
    "Empty",
    "agreement",
    "macroIoU",
    "composition",
    "LC50",
    "LC100",
    "elevation",
    "spread",
    "centeredRMSE",
    "correlation",
    "slopeW1",
    "east",
    "north",
]
diag = [
    "norm",
    "effective_rank",
    "PR",
    "CKA",
    "cosine",
    "cosine_sd",
    "overlap5",
    "overlap10",
    "top1_init",
    "turnover",
    "retained",
    "top5",
    "gap",
]
lower = ["elevation", "spread", "centeredRMSE", "slopeW1", "Empty"]


@lru_cache(48)
def table(label):
    return pd.read_parquet(root / "paired" / f"{label}.parquet", columns=keys)


def paired():
    xy = pd.read_csv(out / "gallery.csv")[["center_x", "center_y"]].values
    blocks = np.unique(np.floor(xy / 2000), axis=0, return_inverse=True)[1]
    n = 1 + blocks.max()
    freq = (
        np.random.default_rng(152973715)
        .multinomial(n, np.full(n, 1 / n), 10000)
        .astype(float)
    )

    def compare(a, b, delta):
        den = np.stack(
            [
                np.bincount(blocks, valid, minlength=n)
                for valid in delta.notna().values.T
            ],
            1,
        )
        num = np.stack(
            [np.bincount(blocks, x, minlength=n) for x in delta.fillna(0).values.T], 1
        )
        with np.errstate(invalid="ignore", divide="ignore"):
            low, high = np.nanquantile(
                (freq @ num) / (freq @ den), [0.025, 0.975], axis=0
            )
        return pd.DataFrame(
            dict(
                model=a,
                baseline=b,
                metric=delta.columns,
                n=den.sum(0).astype(int),
                blocks=(den > 0).sum(0),
                difference=delta.mean().values,
                lo=low,
                hi=high,
                wins=(
                    (delta * np.array([-1 if k in lower else 1 for k in delta.columns]))
                    > 0
                )
                .sum()
                .values,
            )
        )

    contrasts = set()
    for m, cp in selected.items():
        for e in set(
            [1, 3, 5, 9, 20, 31, 60, 71, 80, 100, 119]
            + [i for t, i in cp.items() if t != "virtual_stop"]
        ):
            contrasts.add((f"{m}-{e}", "FM0-0"))
            if e <= 119:
                contrasts.add((f"FM1-{e}", f"FM0-{e}"))
        for a in ("retrieval", "original", "semantic", "geometry", "raster", "final"):
            for b in ("FM", "GS2", "FM0-60"):
                contrasts.add((f"{m}-{cp[a]}", b))
    for k in ("retrieval", "original", "geometry", "semantic", "raster"):
        contrasts.add(
            ("FM1-" + str(selected["FM1"][k]), "FM0-" + str(selected["FM0"][k]))
        )
    for m in ["FM", "G0-equal", "GS1", "GS2", "G5"]:
        contrasts.add((m, "FM0-0"))
    results = []
    for a, b in sorted(contrasts):
        if a != b:
            results.append(compare(a, b, table(a) - table(b)))
    # Equal query weight after averaging within each query's shared valid epochs.
    sums = np.zeros((9000, len(keys)))
    counts = np.zeros_like(sums)
    both = []
    for e in range(120):
        d = table(f"FM1-{e}") - table(f"FM0-{e}")
        sums += d.fillna(0).values
        counts += d.notna().values
        a, b = [np.load(root / m / f"r{e}.npz")["id"][1, :, :5] for m in selected]
        both.append(
            dict(
                epoch=e,
                common5=(a[:, :, None] == b[:, None, :]).any(2).mean(),
                common1=(a[:, 0] == b[:, 0]).mean(),
                **d.mean().to_dict(),
                **d.count().add_prefix("n_").to_dict(),
            )
        )
    pd.DataFrame(both).to_csv(report / "matched_epochs.csv", index=False)
    result = pd.DataFrame(sums / np.where(counts > 0, counts, np.nan), columns=keys)
    results.append(compare("FM1 E0–119", "FM0 E0–119", result))
    pd.concat(results, ignore_index=True).to_csv(report / "paired.csv", index=False)


def summarize():
    frames = []
    for m, cp in selected.items():
        x = pd.concat(
            [
                pd.read_csv(root / "rows" / f"{m}-{e}.csv")
                for e in range(cp["final"] + 1)
            ],
            ignore_index=True,
        )
        y = pd.read_csv(report / f"{m}_validation.csv")
        x = x.merge(y, on=["model", "epoch"], validate="many_to_one")
        assert len(x) == len(y) * 6
        frames.append(x)
    main = pd.concat(frames, ignore_index=True)
    old = pd.read_csv(report / "FM500_reference.csv")
    ref = pd.concat(
        [pd.read_csv(root / "rows" / f"{m}.csv") for m in old.model.unique()],
        ignore_index=True,
    )
    assert np.allclose(old.iloc[:, 3:], ref[old.columns[3:]], equal_nan=True)
    keep = main[(main["mode"] == "nonlocal") & (main.K == 5)]
    keep.to_csv(report / "epochs.csv", index=False)
    pd.concat([ref, main], ignore_index=True).to_csv(
        report / "retrieval.csv", index=False
    )
    records = []
    corr = []
    peaks = []
    for m, h in keep.groupby("model"):
        h = h.set_index("epoch")
        for tag, e in selected[m].items():
            if tag != "virtual_stop":
                records.append(dict(selection=tag, epoch=e, **h.loc[e].to_dict()))
        for k in keys + diag + ["hit1", "margin", "mrr", "train"]:
            u = h[k].dropna()
            for lo in [0, 1]:
                x = h.loc[lo:, ["ce", k]].dropna()
                corr.append(
                    [
                        m,
                        k,
                        lo,
                        len(x),
                        spearmanr(x.ce, x[k]).statistic,
                        spearmanr(x.ce.diff()[1:], x[k].diff()[1:]).statistic,
                    ]
                )
            if k in keys:
                for lo in [0, 1]:
                    a = u.loc[lo:]
                    e = a.idxmin() if k in lower else a.idxmax()
                    peaks.append([m, k, lo, e, a.loc[e], a.loc[e] - u[0]])
    pd.DataFrame(records).to_csv(report / "checkpoints.csv", index=False)
    pd.DataFrame(
        corr,
        columns=["model", "metric", "first_epoch", "n", "rho", "rho_first_difference"],
    ).to_csv(report / "spearman.csv", index=False)
    pd.DataFrame(
        peaks,
        columns=[
            "model",
            "metric",
            "first_epoch",
            "posthoc_epoch",
            "value",
            "change_from_init",
        ],
    ).to_csv(report / "posthoc.csv", index=False)
    print(
        keep.groupby("model").agg(
            {"seconds": "sum", "turnover": "mean", "altered": "mean"}
        )
    )
    return keep


def cases():
    init = table("FM0-0")
    a = table("FM0-60")
    delta = (a.G - init.G).dropna().sort_values()
    percentiles = (
        a[["G", "agreement", "elevation", "correlation"]].dropna().rank(pct=True)
    )
    env = (
        percentiles.agreement + 1 - percentiles.elevation + percentiles.correlation
    ) / 3
    spread = percentiles.G - env
    picks = dict(
        gain=delta.index[-1],
        loss=delta.index[0],
        median=delta.index[len(delta) // 2],
        geometry=spread.idxmax(),
        environment=spread.idxmin(),
        fixed=20,
    )
    cols = ["G", "J", "agreement", "elevation", "correlation"]
    gal = pd.read_csv(out / "gallery.csv")
    rows = []
    for tag, i in picks.items():
        for m in [
            "FM0-0",
            "FM0-3",
            "FM0-9",
            "FM0-60",
            "FM0-71",
            "FM1-80",
            "G0-equal",
            "GS2",
        ]:
            rows.append(
                dict(
                    case=tag,
                    query=i,
                    scene_id=gal.scene_id[i],
                    model=m,
                    **table(m).loc[i, cols].to_dict(),
                )
            )
    pd.DataFrame(rows).to_csv(report / "cases.csv", index=False)


def strata():
    w = Path(os.environ["W"])
    assert pd.read_csv(w / "evaluation.csv").scene_id.equals(
        pd.read_csv(out / "gallery.csv").scene_id
    )
    counts = np.load(w / "counts.npy")[:, :3]
    have = (counts > 0).sum(1)
    groups = {"BRP": have == 3, "partial": (have > 0) & (have < 3), "empty": have == 0}
    rows = []
    for f in sorted((root / "paired").glob("*.parquet")):
        a = table(f.stem)
        for group, mask in groups.items():
            sub = a.loc[mask]
            rows.append(
                dict(
                    model=f.stem,
                    group=group,
                    queries=len(sub),
                    **sub.mean().to_dict(),
                    **sub.count().add_prefix("n_").to_dict(),
                )
            )
    pd.DataFrame(rows).to_csv(report / "strata.csv", index=False)


if __name__ == "__main__":
    with threadpool_limits(limits=4, user_api="blas"):
        summarize()
        paired()
        cases()
        strata()
