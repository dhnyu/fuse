"""Two weighting conventions. Missing distances never count as zero."""

import io
import json
import os
from multiprocessing import get_context

import numpy as np
import pandas as pd
from graph import root, scenes, settings

m = root / "measure"


def join(suffix):
    files = [(m / f"{i}.{suffix}").read_text().splitlines() for i in range(2421)]
    return pd.read_csv(
        io.StringIO("\n".join([files[0][0]] + [r for f in files for r in f[1:]]))
    )


def batch(first):
    df = pd.concat(
        [
            pd.read_parquet(m / str(i), use_threads=False)
            for i in range(first, min(2421, first + 100))
        ],
        ignore_index=True,
    )
    df.to_parquet(root / f"block{first}.parquet", index=False)
    print(first)


def report(group):
    sel = groups[group]
    out = []
    for col in metrics:
        z = f[col].values[sel].astype(float)
        sc = f.scene.values[sel]
        finite = np.isfinite(z)
        z = z[finite]
        if len(z):
            ii = sc[finite]
            cnt = np.bincount(ii)
            means = np.bincount(ii, z)[cnt > 0] / cnt[cnt > 0]
            for weight, val in [("object", z), ("scene", means)]:
                out.append(
                    [
                        group,
                        col,
                        weight,
                        len(val),
                        val.mean(),
                        *np.percentile(val, [10, 25, 50, 75, 90, 95, 99, 100]),
                    ]
                )
    return out


def save(d, name):
    d.to_csv(root / (name + ".csv"), index=False, float_format="%.9g")


def model(j):
    a = f.filter(regex=f"^{j}_").rename(columns=lambda c: c.split("_", 1)[1])
    for key in ["", "sn"]:
        z = a[[k + key for k in "BPR"]].values
        a["div" + key] = (z > 0).sum(1)
        a["mono" + key] = a["div" + key] == 1
        a["onlyP" + key] = (z[:, 1] > 0) & (z[:, 0] + z[:, 2] == 0)
    a["isolated"] = a.degree == 0
    a["noSend"] = a.sent == 0
    a["roadAccess"] = a.R > 0
    a["otherHost"] = a.h3other > 0
    a["nearAll"] = a.h3share >= 0.9
    a["sup16"] = a.sn > 16
    a["scene"] = f.scene
    tab = a.groupby("scene").mean().reset_index()
    tab["graph"] = j
    save(tab, "node_scene" + str(j))
    data = []
    for name, sel in groups.items():
        subset = a.loc[sel]
        by = subset.groupby("scene").mean()
        for weight, v in [("object", subset), ("scene", by)]:
            data.append(
                dict(
                    graph=j,
                    group=name,
                    weight=weight,
                    n=len(v),
                    **v.mean().drop("scene", errors="ignore").to_dict(),
                )
            )
    return data


if __name__ == "__main__":
    pool = get_context("fork")
    graph = join("csv")
    assert len(graph) == 9 * 2421
    save(graph, "graphs")
    grid = join("grid")
    save(grid, "grid_scene")

    g = grid.groupby(["r", "k"])
    result = g.sum().reset_index()
    result["degree"] = result.edges / result.n
    result["isolate"] = result.isolated / result.n
    result["diversity"] = result["div"] / result.n
    result["maxmean"] = result.maxsum / (result.n - result.isolated)
    result["farthest"] = g.farthest.max().values
    result["reduction"] = 1 - result.edges / graph.query("graph==0").edges.sum()
    result["MB"] = result.edges * 9 / 1e6
    save(result.drop(columns="scene"), "sensitivity")
    with pool.Pool(10) as p:
        p.map(batch, range(0, 2421, 100))
    f = pd.concat(
        [pd.read_parquet(root / f"block{i}.parquet") for i in range(0, 2421, 100)],
        ignore_index=True,
    )
    print("joined", f.shape)
    detail = pd.read_parquet(root / "detail.parquet")
    assert detail[["scene", "local"]].equals(f[["scene", "local"]])
    f[detail.columns] = detail
    reg = (
        pd.read_csv(
            os.environ["D"]
            + "/experiments/post_defense/init_pairs/20261231_1857/scenes.csv"
        )
        .set_index("scene_id")
        .loc[scenes.scene_id[:2421]]
        .reset_index()
    )
    reg["scene"] = reg.index
    reg["office"] = f.groupby("scene").office.sum().reindex(reg.index, fill_value=0)
    save(reg, "region")
    groups = {
        "all": np.ones(len(f), bool),
        **{k: f.kind.values == k for k in "BRP"},
        "in": f.inside.values,
        "out": ((f.kind == "P") & ~f.inside).values,
    }
    save(
        f.groupby("kind")
        .agg(n=("scene", "size"), unique=("source", "nunique"), clipped=("clip", "sum"))
        .reset_index(),
        "objects",
    )
    f[["scene", "local", "source", "kind", "inside", "host"]].to_parquet(
        root / "lookup.parquet", index=False
    )
    f["eligible"] = ~f.inside
    f["ktrim"] = f.old100 > 16
    f["under"] = (f.old100 < 16) & ~f.inside
    for d in [10, 25, 50, 100]:
        f["edge" + str(d)] = f.border <= d
        f["touch" + str(d)] = f.border_geom <= d
    groups["eligible"] = f.eligible.values
    metrics = [
        c
        for c in f
        if c not in ["scene", "local", "kind", "host", "source"]
        and (not c[0].isdigit() or c.startswith("0_"))
    ]
    sizes = pd.cut(f.border, [-1, 10, 25, 50, 100, 251])
    save(
        f.groupby(["kind", sizes], observed=True)
        .agg(
            n=("scene", "size"),
            degree=("0_degree", "mean"),
            sn=("0_sn", "mean"),
            G4=("4_degree", "mean"),
            clip=("clip", "mean"),
        )
        .reset_index(),
        "boundary",
    )
    for col in ["roadHop", "poiHop"]:
        save(
            f[f.inside][col]
            .value_counts()
            .sort_index()
            .rename_axis("hop")
            .reset_index(),
            "inside_" + col,
        )
    for k, num in [("B", 1000), ("R", 150)]:
        q = f[f.kind == k]
        save(
            q.groupby(q["size"] >= num)
            .agg(
                n=("scene", "size"),
                degree=("0_degree", "mean"),
                reach=("0_h3", "mean"),
                maxDist=("0_h3pmax", "mean"),
                p1=("0_repmax", "mean"),
            )
            .rename_axis("large")
            .reset_index(),
            "large" + k,
        )
    save(
        f.nlargest(50, "0_degree")[
            [
                "scene",
                "local",
                "kind",
                "source",
                "hosted",
                "size",
                "0_degree",
                "0_h3share",
            ]
        ],
        "hubs",
    )
    save(f[f["0_degree"] == 0][["scene", "local", "kind", "source"]], "isolates")
    print("summary")
    with pool.Pool(10) as p:
        jobs = [p.apply_async(model, (j,)) for j in range(9)]
        stats = p.map(report, list(groups))
        save(
            pd.DataFrame(
                [r for block in stats for r in block],
                columns=[
                    "group",
                    "metric",
                    "weight",
                    "n",
                    "mean",
                    "p10",
                    "p25",
                    "p50",
                    "p75",
                    "p90",
                    "p95",
                    "p99",
                    "max",
                ],
            ),
            "distribution",
        )
        av = pd.DataFrame([r for job in jobs for r in job.get()])
    save(av, "means")
    cost = (
        graph.groupby("graph")
        .agg(
            edges=("edges", "sum"),
            average=("edges", "mean"),
            peak=("edges", "max"),
            pairs=("pairs", "sum"),
            components=("components", "mean"),
            largest=("largest", "mean"),
            hub=("maxdegree", "max"),
            select_s=("select_s", "sum"),
            rss=("rss_MiB", "max"),
            multi=("multi", "sum"),
            zero=("zero", "sum"),
            nodir=("nodir", "sum"),
            far=("far", "sum"),
            lost=("lost_global", "sum"),
        )
        .reset_index()
    )
    cost["MB"] = cost.edges * 9 / 1e6
    cost["MiB_GPU"] = (
        cost.peak * (16 + 1 + 4 * (32 + 4 + 256)) + graph.n.max() * 256 * 4 * 4
    ) / 2**20
    cost["saving"] = 1 - cost.edges / cost.edges[0]
    for layer in [1, 2, 3]:
        for name, term in {
            "mean": cost.edges * 96,
            "light": cost.edges * 96 * 2 + len(f) * 96**2,
            "att": cost.edges * 96 * 2 + len(f) * 4 * 96**2,
            "fm": cost.edges * (256 * 2 + 32 * 260) + len(f) * 8 * 256**2,
        }.items():
            cost[name + str(layer)] = layer * term / 1e9
    save(cost, "cost")
    save(
        graph.groupby("graph")[
            [
                "SN",
                "CNT",
                "WIT",
                "INT",
                "CON",
                "BB",
                "BR",
                "BP",
                "RR",
                "PR",
                "PP",
                "cross",
            ]
        ]
        .sum()
        .reset_index(),
        "relations",
    )
    area = []
    for j in range(9):
        tab = reg.merge(
            pd.read_csv(root / f"node_scene{j}.csv"),
            on="scene",
            suffixes=("", "_neighbors"),
        )
        for name, sub in list(tab.groupby("type")) + [
            ("업무 상위", tab.nlargest(30, "office")),
            ("도로 상위", tab.nlargest(30, "road")),
            ("상업 고밀", tab[tab.type == "상업"].nlargest(30, "P")),
        ]:
            area.append(
                {
                    "graph": j,
                    "region": name,
                    "n": len(sub),
                    "example": sub.iloc[0].scene,
                    "degree": sub.degree.mean(),
                    "p10": sub.degree.quantile(0.1),
                    "p90": sub.degree.quantile(0.9),
                    "h3": sub.h3.mean(),
                    "share": sub.h3share.mean(),
                    "far": sub.h3pmax.mean(),
                    "isolated": sub.isolated.mean(),
                }
            )
    save(pd.DataFrame(area), "areas")
    (root / "config.json").write_text(
        json.dumps(
            {
                "settings": settings,
                "radii": [10, 25, 50, 75, 100, 150],
                "k": [4, 8, 16, 32, 0],
                "type_caps": {"B": 3, "R": 2, "P": 3},
                "epsg": 5186,
            },
            indent=2,
        )
    )
