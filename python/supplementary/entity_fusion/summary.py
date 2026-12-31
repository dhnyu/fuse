"""Report paired observations, default runs and sample standard deviations without pooling seeds."""

import json
import sys
import zipfile
from pathlib import Path

import pandas as pd
from dimensions import out
from stages import fresh, prior, root, seed_of


def history(v):
    return pd.read_csv((out if v in prior else root) / v / "history.csv")


def combine(key):
    files = sorted(root.glob(key + "_*.csv"))
    n = {
        "search": 210,
        "mixed": 42,
        "linear": 63,
        "mlp": 63,
        "scaled": 21,
        "window": 21,
        "influence": 21,
        "spectrum": 0,
        "cost": 0,
        "history": 0,
    }.get(key, 9)
    if key == "history":
        df = pd.concat([history(v).assign(model=v) for v in prior + fresh])
    elif n == 0:
        df = pd.read_csv(root / (key + ".csv"))
    else:
        assert len(files) == n, (key, len(files), n)
        if n == 9:
            files.extend([out / f"{key}_{v}.csv" for v in prior])
        df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    assert set(df.model) == set(prior + fresh) if key != "spectrum" else set(df.model) == set(prior)
    idx = [
        x
        for x in [
            "state",
            "kind",
            "stage",
            "group",
            "split",
            "policy",
            "K",
            "index",
            "key",
            "variable",
            "lower",
        ]
        if x in df
    ]
    if key == "history":
        idx.append("epoch")
    assert not df.duplicated(["model", *idx]).any(), key
    if key in ("influence", "spectrum"):
        base = df[df.state == "init"].set_index(["model", *idx[1:]])
        fields = [c for c in df.select_dtypes("number") if c not in ("epoch", "n", "dim")]
        diff = (
            df[fields].values
            - base[fields]
            .reindex(df.model if len(idx) == 1 else pd.MultiIndex.from_frame(df[["model", *idx[1:]]]))
            .values
        )
        df = pd.concat(
            [df, pd.DataFrame(diff, columns=["delta_" + c for c in fields], index=df.index)], axis=1
        )
    df = df.copy()
    df["seed"] = df.model.map(seed_of)
    df["family"] = df.model.str.split("_").str[0]
    df.to_csv(root / ("all-" + key + ".csv"), index=False)
    fields = [c for c in df.select_dtypes("number") if c not in ["seed", "epoch", *idx]]
    grouped = df.groupby(["family", *idx], dropna=False)
    assert grouped.size().eq(3).all()
    stats = grouped[fields].agg(["mean", "std"])
    stats.columns = ["_".join(c) for c in stats.columns]
    stats.to_csv(root / ("stats-" + key + ".csv"))
    return df


def summary(d, split):
    group = "validation" if split == "validation" else "all"
    keys = ["model", "state", "kind", "stage"]

    def select(key, fields):
        a = d[key]
        return a[a.group == group][keys + fields]

    def unified(x, ds):
        return x[ds].bfill(axis=1).iloc[:, 0]

    names = ["fourier", "A9_f1", "ROAD_RANK_f1", "path5_acc", "path5_f1", "A9_rare_f1", "path5_rare_f1"]
    x = select("linear", names + ["delta_" + n for n in names])
    x = x.merge(
        select("mlp", names + ["delta_" + n for n in names]),
        on=keys,
        suffixes=("", "_mlp"),
        validate="1:1",
    )
    x = x.merge(
        select("scaled", ["fourier", "delta_fourier"]).rename(
            columns={"fourier": "scaled", "delta_fourier": "delta_scaled"}
        ),
        on=keys,
        how="left",
    )
    a = d["search"]
    r = a[
        (a.split == split)
        & (a.K == 5)
        & (((a.kind == "P") & (a.policy == "exclude5")) | ((a.kind != "P") & (a.policy == "include")))
    ].copy()
    r["agreement"] = unified(r, ["A9", "ROAD_RANK", "prefix"])
    r["delta_agreement"] = unified(r, ["delta_A9", "delta_ROAD_RANK", "delta_prefix"])
    x = x.merge(
        r[
            keys
            + [
                "shape",
                "axis",
                "rho_fourier",
                "agreement",
                "delta_shape",
                "delta_agreement",
                "overlap_GS",
            ]
        ],
        on=keys,
        validate="1:1",
    )
    for suffix in ["", "_mlp"]:
        for prefix in ["", "delta_"]:
            x[prefix + "score" + suffix] = unified(
                x, [prefix + s + suffix for s in ["A9_f1", "ROAD_RANK_f1", "path5_acc"]]
            )
    x["family"] = x.model.str.split("_").str[0]
    x["seed"] = x.model.map(seed_of)
    x.to_csv(root / (split + ".csv"), index=False)
    s = x.groupby(["family", "kind", "stage", "state"])[
        list(x.select_dtypes("number").columns.drop("seed"))
    ].agg(["mean", "std"])
    s.columns = ["_".join(name) for name in s.columns]
    s.to_csv(root / ("means-" + split + ".csv"))
    return x


def dashboard(d):
    def rows(x):
        return json.loads(x.to_json(orient="records", double_precision=7))

    payload = {"history": {v: rows(history(v)) for v in prior + fresh}, "cost": rows(d["cost"])}
    diag = d["influence"]
    for split in ["validation", "evaluation"]:
        a = summary(d, split)
        a = a.merge(
            diag[["model", "kind", "state", "stage", "norm", "variance", "rank", "ratio", "dim"]],
            on=["model", "kind", "state", "stage"],
        )
        payload[split] = rows(a)
    (root / "dashboard.json").write_text(json.dumps(payload, separators=(",", ":")))


if __name__ == "__main__":
    if "validation" in sys.argv:
        d = {k: combine(k) for k in ["linear", "mlp", "scaled", "search"]}
        summary(d, "validation")
    else:
        d = {
            k: combine(k)
            for k in [
                "linear",
                "mlp",
                "scaled",
                "search",
                "mixed",
                "influence",
                "window",
                "cost",
                "spectrum",
                "history",
                "native",
                "classes",
                "strata",
                "frequency",
            ]
        }
        dashboard(d)
        with zipfile.ZipFile(root / "study.zip", "w", zipfile.ZIP_DEFLATED) as z:
            for f in root.glob("*.csv"):
                if "_" not in f.name or f.name.startswith("choice"):
                    z.write(f, f.name)
            for f in [Path(__file__).with_name("config.json"), root / "selection.txt"]:
                z.write(f, f.name)
            z.write(Path(__file__).parents[1] / "entity_ae/config.json", "optimizer.json")
