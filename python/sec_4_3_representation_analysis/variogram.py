"""§4.3.3. Each unordered pair enters exactly one distance bin."""

import sys, yaml
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.spatial.distance import pdist

cfg = yaml.safe_load(Path(sys.argv[1]).read_text())
root = Path(cfg["study_root"])
x = np.load(root / "FM/embeddings.npy").astype(float)
scenes = pd.read_csv(root / "scene_ids.csv")
dist = pdist(scenes[["center_x", "center_y"]])
gamma = 0.5 * pdist(x, "sqeuclidean")
edges = np.r_[cfg["variogram"]["edges_m"], np.inf]
rows = []
for lo, hi in zip(edges, edges[1:]):
    mask = (dist >= lo) & (dist < hi)
    if mask.any():
        rows.append(
            [
                lo,
                hi,
                mask.sum(),
                dist[mask].mean(),
                gamma[mask].mean(),
                *np.quantile(gamma[mask], [0.25, 0.5, 0.75]),
            ]
        )
pd.DataFrame(rows, columns="lower upper count distance semivariance q1 median q3".split()).to_csv(
    sys.argv[2], index=False
)
sample = pd.read_parquet(cfg["cloud"])
for col in ("i", "j"):
    if not np.array_equal(scenes.scene_id.to_numpy()[sample[col]], sample["scene_id_" + col]):
        raise ValueError("Cloud sample does not match this gallery")
pd.DataFrame(dict(distance=dist[sample.pair_id], semivariance=gamma[sample.pair_id])).to_parquet(
    sys.argv[3]
)
