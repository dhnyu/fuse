import pandas as pd
from common_dims import best
from dimensions import out, runs

table = []
for v in runs:
    r = {"model": v, "epoch": best(v)}
    for k, keys in [
        ("B", ["fourier", "angle", "compact_r2", "A9_f1"]),
        ("R", ["fourier", "bend_r2", "ROAD_RANK_f1"]),
        ("P", ["path5_acc", "path5_f1", "path5_rare_f1"]),
    ]:
        x = (
            pd.read_csv(out / f"probe_{k}_{v}.csv")
            .query('group=="validation" and state=="best" and stage=="fused"')
            .iloc[0]
        )
        r.update({k + key: x[key] for key in keys})
        policy = "include" if k != "P" else "exclude5"
        z = (
            pd.read_csv(out / f"search_validation_{k}_{policy}_{v}.csv")
            .query('K==5 and state=="best" and stage=="fused"')
            .iloc[0]
        )
        for key in ["prefix"] if k == "P" else ["shape", "axis", "A9" if k == "B" else "ROAD_RANK"]:
            r[k + "_" + key] = z[key]
    r["enc"] = pd.read_csv(out / "cost.csv").query("model==@v").enc.iloc[0]
    table.append(r)
a = pd.DataFrame(table).set_index("model")
a.to_csv(out / "selection.csv")
print(a.round(4).to_string())
print(a.groupby(a.index.str.split("_").str[0]).mean().round(4).to_string())
