import pickle
from study import labels
from bank import A, O, T
from spectral import features
import numpy as np
import pandas as pd
import spatial as sp
from audit import retrieval, sim, unit
from scipy.spatial.distance import cdist

z = np.load(A / "study.npy")
m = np.load(A / "shape.npy")
rows = []
detail = []
raw = pickle.load(open(O / "validation.wkb", "rb"))
for h, (k, d) in enumerate(labels):
    y = z[:, [0, 1 + 2 * h, 2 + 2 * h]]
    x = features(y)
    u = unit(x.reshape(1000, 3, 3, 257)).reshape(x.shape)
    v = y[:, :, :, 1:] / (y[:, :, :, :1] + 1e-12)
    for mode, a, b, idx in [("OA", 0, 1, 0), ("AB", 1, 2, 2)]:
        f, g = v[:, a], v[:, b]
        diff = abs(f - g).reshape(-1, 3, 8, 16)
        row = dict(
            aug=k,
            strength=d or 0,
            pair=mode,
            cos=sim(x[:, a], x[:, b]),
            equal=sim(u[:, a], u[:, b]),
            identical=np.max(abs(x[:, a] - x[:, b]), 1) < 1e-8,
            mag=abs(abs(f) - abs(g)).mean((1, 2)),
            phase=np.nanmean(
                np.where(abs(f * g) > 1e-12, abs(np.angle(f * g.conj())), np.nan),
                (1, 2),
            ),
            empty=~np.any(x[:, 0], 1),
        )
        for j, c in enumerate("BRP"):
            row[c] = sim(
                x[:, a, 257 * j : 257 * j + 257], x[:, b, 257 * j : 257 * j + 257]
            )
            row[c + "dc"] = abs(y[:, a, j, 0] - y[:, b, j, 0]) * [250000, 500, 1][j]
        for c, t in zip(
            ["low", "mid", "high"], [diff[:, :, :3], diff[:, :, 3:6], diff[:, :, 6:]]
        ):
            row[c] = t.mean((1, 2, 3))
        frame = pd.DataFrame(row | dict(zip(sp.keys, m[:, idx, h].T)))
        detail.append(frame)
        for group, mask in [
            ("all", np.ones(len(x), bool)),
            ("observed", ~frame["empty"]),
            (
                "sparse",
                (np.array([sum(map(len, g)) for g in raw]) <= 20) & ~frame["empty"],
            ),
        ]:
            sub = frame[mask]
            rec = sub.mean(numeric_only=True).to_dict()
            for c in ["cos", "equal", "B", "R", "P"]:
                for q in [0.05, 0.50, 0.95]:
                    rec[c + "_q" + str(int(q * 100))] = sub[c].quantile(q)
            if group == "all":
                for name, vec in [("raw", x), ("eq", u)]:
                    metrics = retrieval(vec if a == 0 else vec[:, 1:])
                    rec.update({name + left: w for left, w in metrics.items()})
            rows.append(dict(aug=k, pair=mode, group=group, n=len(sub), **rec))
pd.concat(detail).to_parquet(A / "detail.parquet")
pd.DataFrame(rows).to_csv(T / "study.csv", index=False)
train = pd.read_parquet(A / "training.parquet")
train.groupby("strategy").mean(numeric_only=True).to_csv(T / "bank.csv")
o = np.load(O / "training_features.npy")
new = np.load(A / "training_features.npy")
xy = pd.read_csv(O / "training.csv")[["center_x", "center_y"]].values
dist = cdist(xy, xy)
order = np.load(O / "order152973715.npy")[0]
logs = []
for k, x in zip(
    ["A0", "S1", "S2", "S3"],
    [o] + [np.concatenate([o[:, :1], v], 1) for v in new.transpose(1, 0, 2, 3)],
):
    for model in ["G0", "equal"]:
        if model == "equal":
            x = unit(x.reshape(-1, 3, 257)).reshape(x.shape)
        r = unit(x[:, 0]) @ unit(x[:, 0]).T
        actual = np.partition(np.where(dist >= 2000, r, -np.inf), -10)[:, -10:]
        for pair in ["OA", "AB"]:
            i, left, h = order.reshape(-1, 3).T
            p = x[i, left if pair == "AB" else left * 0]
            q = x[i, h]
            v = unit(np.stack([p, q], 1).reshape(-1, 771))
            neg = []
            for t in range(0, len(v), 64):
                simmat = v[t : t + 64] @ v[: t + 64].T
                neg.append(
                    simmat[
                        dist[i[t // 2 : t // 2 + 32, None], i[: (t + 64) // 2]]
                        .repeat(2, 0)
                        .repeat(2, 1)
                        >= 750
                    ]
                )
            for key, val in [
                ("positive", sim(p, q)),
                ("negative", np.concatenate(neg)),
                ("nonlocal10", actual),
            ]:
                logs.append(
                    [
                        k,
                        model,
                        pair,
                        key,
                        val.mean(),
                        *np.quantile(val, [0.05, 0.5, 0.95]),
                        (np.max(abs(p - q), 1) < 1e-8).mean(),
                    ]
                )
pd.DataFrame(
    logs, columns="aug model pair comparison mean p05 p50 p95 same_pair".split()
).to_csv(T / "pairs.csv", index=False)
