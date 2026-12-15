"""§4.3.1 UMAP sensitivity and Moran's I of the original embedding PCs."""

import sys, yaml
from pathlib import Path
import numpy as np
import pandas as pd
import umap, json
from scipy.spatial import cKDTree

CONFIGS = [
    ("reference", 30, 0.1, 20260904),
    ("seed_20261121", 30, 0.1, 20261121),
    ("seed_42", 30, 0.1, 42),
    ("neighbors_15", 15, 0.1, 20260904),
    ("neighbors_50", 50, 0.1, 20260904),
    ("min_dist_0", 30, 0.0, 20260904),
    ("min_dist_03", 30, 0.3, 20260904),
]


def moran(x, geo, cfg):
    from scipy.spatial import cKDTree
    from scipy import sparse
    from sklearn.decomposition import PCA

    pca = PCA(n_components=256, svd_solver="full", whiten=False)
    scores = pca.fit_transform(x)
    Y = scores[:, : cfg["components"]]
    Z = Y - Y.mean(0)
    den = np.sum(Z * Z, axis=0)
    records = []
    tree = cKDTree(geo)
    for k in cfg["neighbors"]:
        dd, _ = tree.query(geo, k=k + 1, workers=1)
        neighbors = []
        for i in range(len(geo)):
            js = np.asarray(
                tree.query_ball_point(geo[i], np.nextafter(dd[i, -1], np.inf)), dtype=int
            )
            js = js[js != i]
            d = np.linalg.norm(geo[js] - geo[i], axis=1)
            neighbors.append(js[np.lexsort((js, d))[:k]])
        A = sparse.csr_matrix(
            (
                np.ones(len(geo) * k),
                (np.repeat(np.arange(len(geo)), k), np.asarray(neighbors).ravel()),
            ),
            shape=(len(geo), len(geo)),
        )
        A = A.maximum(A.T)
        A.setdiag(0)
        A.eliminate_zeros()
        A.data[:] = 1
        W = sparse.diags(1 / np.asarray(A.sum(1)).ravel()) @ A
        observed = len(geo) / W.sum() * np.sum(Z * (W @ Z), axis=0) / den
        rng = np.random.Generator(np.random.PCG64(cfg["seed"]))
        perm = []
        for _ in range(cfg["permutations"]):
            P = Z[rng.permutation(len(geo))]
            perm.append(np.sum(P * (W @ P), axis=0) / den)
        perm = np.asarray(perm)
        for i, value in enumerate(observed):
            records.append(
                dict(
                    k=k,
                    variable=f"PC{i + 1}",
                    observed=value,
                    explained_variance_ratio=pca.explained_variance_ratio_[i],
                    p_upper=(1 + np.sum(perm[:, i] >= value)) / (len(perm) + 1),
                )
            )
    return pd.DataFrame(records)


def knn(x, k):
    # Exhaustively resolve cutoff ties returned by radius query; distance then ID index.
    tree = cKDTree(x)
    dd, _ = tree.query(x, k=k + 1, workers=1)
    out = np.empty((len(x), k), dtype=np.int32)
    for i in range(len(x)):
        js = np.array(tree.query_ball_point(x[i], np.nextafter(dd[i, -1], np.inf)), dtype=np.int32)
        js = js[js != i]
        dist = np.linalg.norm(x[js] - x[i], axis=1)
        order = np.lexsort((js, dist))
        assert len(order) >= k
        out[i] = js[order[:k]]
    return out


def sensitivity(x, frames, desc, specs):
    n, k = len(x), 30
    unit = x.astype(float)
    unit /= np.linalg.norm(unit, axis=1, keepdims=True)
    ranks = np.empty((n, n), dtype=np.uint16)
    for start in range(0, n, 128):
        q = np.arange(start, min(n, start + 128))
        distances = 1 - unit[q] @ unit.T
        distances[np.arange(len(q)), q] = np.inf
        ranks[q] = np.argsort(np.argsort(distances, kind="stable"), axis=1) + 1
    source = np.repeat(np.arange(n), k)
    baseline = np.random.default_rng(20260904).integers(0, n - 1, len(source))
    baseline += baseline >= source
    rows = []
    for frame in frames:
        neighbors = knn(frame[["u", "v"]].to_numpy(float), k).ravel()
        penalty = np.maximum(ranks[source, neighbors].astype(int) - k, 0).sum()
        trust = 1 - 2 * penalty / (n * k * (2 * n - 3 * k - 1))
        for spec in specs:
            key = spec["id"]
            if key not in [
                "building_coverage",
                "road_orientation_dispersion",
                "building_use_composition",
                "mean_relational_degree",
                "poi_density",
                "landcover_composition",
            ]:
                continue
            dim = 1 if spec["kind"] == "scalar" else len(spec["category_keys"])
            values = np.full((n, dim), np.nan)
            for i, val in enumerate(desc[key]):
                if val is not None:
                    values[i] = val

            def difference(target):
                total = 0.0
                count = 0
                for offset in range(0, len(target), 4096):
                    r = slice(offset, offset + 4096)
                    dist = np.linalg.norm(values[source[r]] - values[target[r]], axis=1)
                    total += np.nansum(dist)
                    count += np.isfinite(dist).sum()
                return total / count

            rows.append(
                dict(
                    run=frame.run.iloc[0],
                    trustworthiness=trust,
                    descriptor=key,
                    neighbor_to_random=difference(neighbors) / difference(baseline),
                )
            )
    return pd.DataFrame(rows)


if __name__ == "__main__":
    cfg = yaml.safe_load(Path(sys.argv[1]).read_text())
    root = Path(cfg["study_root"])
    x = np.load(root / "FM/embeddings.npy")
    scenes = pd.read_csv(root / "scene_ids.csv")
    geo = scenes[["center_x", "center_y"]].to_numpy()
    moran(x.astype(float), geo, cfg["spatial"]).to_csv(sys.argv[3], index=False)
    runs = []
    for name, k, d, seed in CONFIGS:
        params = dict(cfg["umap"], n_neighbors=k, min_dist=d, random_state=seed)
        coords = umap.UMAP(**params).fit_transform(x)
        runs.append(scenes.assign(run=name, u=coords[:, 0], v=coords[:, 1]))
    pd.concat(runs, ignore_index=True).to_parquet(sys.argv[2])

    folder = Path(cfg["descriptor_root"])
    desc = (
        pd.read_parquet(folder / "descriptors.parquet").set_index("scene_id").loc[scenes.scene_id]
    )
    specs = json.loads((folder / "dictionary.json").read_text())
    sensitivity(x, runs, desc, specs).to_csv(sys.argv[4], index=False)
