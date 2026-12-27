import json

import numpy as np
import pandas as pd
import score
from bank import O
from scene import U, V, arrays, free, names
from selection import selected
from viewer import arr, models, tile


def get(k, i):
    d = U / "base" / (k + "_rank.npy")
    return [i, *map(int, np.load(d if d.exists() else selected / d.name)[1, i, :5])]


def q(k):
    return np.load(U / "pairs" / (k + ".npy"))


s = 152973715
panel = {}
panel["models"] = {
    m: get(k, 20)
    for m, k in zip(
        [
            "G0-equal",
            "G5",
            "GS0",
            "GS1",
            "GS2",
            "Null",
            "Residual",
            "A",
            "B",
            "D",
            "D-prime",
        ],
        [
            "G0-equal",
            "G5_" + str(s),
            *[v + "_0.5" for v in free],
            *[f"{k}-{s}_best" for k in models[:4]],
        ],
    )
}
d = U / "runs" / f"Dp-{s}"
h = json.load(open(d / "done"))
panel["track"] = {
    f"E{e}" + (" CL" if e == h["best"] else " Sem" if e == h["semantic"] else ""): [
        20,
        *map(int, arr(d / "ids.npy")[e, 20]),
    ]
    for e in sorted(set([0, 1, 5, 10, 20, 50, 100, 150, 200, h["best"], h["semantic"]]))
}
x = q("GS2_0.5") - q("Null_0.5")
gain = x[:, [score.names.index(k + "4joint") for k in "BRP"]].mean(1)
good = (np.load(O / "counts.npy")[:, :3] > 0).all(1) & np.isfinite(gain)
candidates = np.flatnonzero(good)
i, j = [
    int(candidates[np.argmin(abs(gain[good] - np.quantile(gain[good], p)))])
    for p in [0.95, 0.05]
]
panel["cases"] = {
    k + str(a): get(k + "_0.5", a) for a in [i, j] for k in ["GS2", "Null"]
}
print(i, j, gain[[i, j]])
idx = set(sum([z for group in panel.values() for z in group.values()], []))
maps = {str(k): tile(k) for k in idx}
maps["permute"] = tile(20, "permute")
maps["masked"] = tile(20, "S6")
json.dump(dict(panel=panel, maps=maps), open(U / "maps.json", "w"))
z = arrays("evaluation")[0][20, 0]
k = int(abs(z[:34, 0]).argmax())
f = z[k, 1:] / z[:37, 0].sum()
u = z[k, 0] * z[:37, 1:].sum(0) / z[:37, 0].sum() ** 2
pd.DataFrame(
    dict(
        category=k,
        rho=np.repeat(np.arange(8), 16),
        angle=np.tile(np.arange(16), 8),
        GS2=abs(f),
        Null=abs(u),
        Residual=abs(f - u),
    )
).to_csv(V / "spectrum.csv", index=False)
print(names[k])
