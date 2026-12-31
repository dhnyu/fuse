"""First query in panel order exhibiting opposing geometry and semantic matches."""

import numpy as np
import pandas as pd
import torch.nn.functional as F
from common_dims import categorical
from data import frame, raw, take
from panel import indices, metadata
from retrieval import centered, shape_distance
from stages import features, root, states


def find(k):
    v = "E7-96"
    i = indices("evaluation", k)["ix"][:32768]
    x = take(raw("evaluation", k), i)
    t = metadata("evaluation", k)[i]
    centers = frame("evaluation")[["center_x", "center_y"]].values[x["scene"].numpy()]
    z = features(v, states(v)["best"], k, "evaluation", i)
    y = categorical(k, "evaluation", i, x)["A9" if k == "B" else "ROAD_RANK"]
    g = centered(k, t)
    a = t["angle"]
    u = [F.normalize(z[s].double()) for s in ["geometry", "semantic"]]
    for q in range(512):
        if y[q] < 0 or not np.isfinite(a[q]):
            continue
        valid = np.linalg.norm(centers - centers[q], axis=1) >= 2000
        pairs = []
        for j, mat in enumerate(u):
            rank = np.argsort(np.where(valid, -(mat @ mat[q]).numpy().round(7), np.inf), kind="stable")[
                :5
            ]
            dist = shape_distance(k, g, np.array([q]), rank[None])[0]
            axis = abs((a[q] - a[rank] + 90) % 180 - 90)
            similar = dist < (0.25 if k == "B" else 5)
            far = dist > (0.55 if k == "B" else 15)
            keep = (y[rank] != y[q]) & (y[rank] >= 0) & similar if j == 0 else (y[rank] == y[q]) & far
            if k == "R":
                keep &= axis < 10 if j == 0 else axis > 30
            if keep.any():
                r = np.flatnonzero(keep)[0]
                pairs.append(
                    {
                        "kind": k,
                        "query": i[q],
                        "neighbor": i[rank[r]],
                        "stage": ["geometry", "semantic"][j],
                        "rank": r + 1,
                        "distance": dist[r],
                        "angle": axis[r],
                        "category": y[q],
                        "other": y[rank[r]],
                    }
                )
        if len(pairs) == 2:
            return pairs
    raise ValueError(k)


if __name__ == "__main__":
    pd.DataFrame(find("B") + find("R")).to_csv(root / "cases.csv", index=False)
