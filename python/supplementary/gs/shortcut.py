"""Count/missing-only queries and matched geometry checks."""

import numpy as np
import pandas as pd
import torch
from audit import unit as l2
from bank import A, O
from diagnose import cross
from learn import cols
from scene import U, V, arrays
from selection import epochs, vector

torch.set_num_threads(6)
z = arrays("evaluation", True)[0]
x = torch.tensor(z[:, :, :, 0].real)
counts = np.load(O / "counts.npy")[:, :3]
t = arrays("evaluation")[1][:, 0]
miss = t[:, 34].sum(1) / np.maximum(t[:, :37].sum((1, 2)), 1e-12)
print("missing", miss.mean())
a = pd.read_parquet(A / "evaluation.parquet")
assert len(a) == 54000
n = np.stack(
    [(a[k + "n"] - a[k + "drop"]).to_numpy().reshape(9000, 6) for k in "BRP"], -1
)
n = np.concatenate([counts[:, None], n], 1)
y = torch.tensor(n, dtype=torch.float).log1p()
r = x[:, :, 34:35] / x[:, :, :37].sum(-1, keepdim=True).clamp_min(1e-12)
rows = cross("counts", y) + cross("missing", torch.cat([y, r], 2))
pd.DataFrame(rows, columns=["model", "family", *cols]).to_csv(
    V / "shortcut.csv", index=False
)
# Train-independent random pair correlations with missingness and object counts
ix = np.random.default_rng(202).integers(0, 9000, (2, 100000))
left, right = ix
good = (counts.sum(1) > 0)[ix].all(0)


def corr(a, b):
    from scipy.stats import spearmanr

    return spearmanr(a[good], b[good]).statistic


stat = []
for p in sorted((U / "selected").glob("*_best_rank.npy")):
    d = U / "runs" / p.name.split("_")[0]
    e = epochs(d)[1]
    v = vector(d, e)
    cos = np.concatenate(
        [(l2(v[a]) * l2(v[b])).sum(1) for a, b in np.array_split(ix, 40, axis=1)]
    )
    stat.append(
        [
            d.name,
            corr(cos, -abs(miss[left] - miss[right])),
            corr(
                cos,
                -np.linalg.norm(
                    np.log1p(counts[left]) - np.log1p(counts[right]), axis=1
                ),
            ),
        ]
    )
pd.DataFrame(stat, columns=["run", "missing", "count"]).to_csv(
    V / "correlations.csv", index=False
)
