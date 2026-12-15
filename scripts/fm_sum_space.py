"""§4.3. Same FM UMAP fit, palette, Moran permutation test, cloud and bins."""

import os

os.environ["NUMBA_NUM_THREADS"] = "1"
import sys, yaml
from supplementary.fm_sum import *
import pandas as pd
from scipy.spatial.distance import pdist
from scipy.stats import rankdata
from sklearn.manifold import trustworthiness
import umap, matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from supplementary import fm_figures as figures
from supplementary.fm_figures import palette as colors

cfg = yaml.safe_load(Path("config/study.yml").read_text())
ref = Path(cfg["cloud"]).parents[1]
desc = Path(cfg["descriptor_root"])
sc = pd.read_csv(REF / "scene_ids.csv")
geo = sc[["center_x", "center_y"]].to_numpy()
df = pd.read_parquet(desc / "descriptors.parquet").set_index("scene_id").loc[sc.scene_id]
cloud = pd.read_parquet(ref / "umap/variogram_cloud_pairs.parquet")
assert (sc.scene_id.values[cloud.i] == cloud.scene_id_i).all() and (
    sc.scene_id.values[cloud.j] == cloud.scene_id_j
).all()


def spatial(root, x, geo, cfg):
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
            js = np.asarray(tree.query_ball_point(geo[i], np.nextafter(dd[i, -1], np.inf)), dtype=int)
            js = js[js != i]
            d = np.linalg.norm(geo[js] - geo[i], axis=1)
            neighbors.append(js[np.lexsort((js, d))[:k]])
        A = sparse.csr_matrix(
            (np.ones(len(geo) * k), (np.repeat(np.arange(len(geo)), k), np.asarray(neighbors).ravel())),
            shape=(len(geo), len(geo)),
        )
        A = A.maximum(A.T)
        A.setdiag(0)
        A.eliminate_zeros()
        A.data[:] = 1
        W = sparse.diags(1 / np.asarray(A.sum(1)).ravel()) @ A
        if k == 4:
            pd.DataFrame(dict(ratio=pca.explained_variance_ratio_)).to_csv(root / "pca.csv", index=False)
        i, j = A.nonzero()
        adj = np.einsum("ij,ij->i", x[i], x[j])
        other = ((x.sum(0) ** 2).sum() - (x * x).sum() - adj.sum()) / (len(x) * (len(x) - 1) - len(i))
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
                    neighbor=adj.mean(),
                    nonneighbor=other,
                    variable=f"PC{i + 1}",
                    observed=value,
                    explained_variance_ratio=pca.explained_variance_ratio_[i],
                    p_upper=(1 + np.sum(perm[:, i] >= value)) / (len(perm) + 1),
                )
            )
    frame = pd.DataFrame(records)
    frame.to_csv(root / "moran.csv", index=False)


for name in sys.argv[1:] or ["FM", "FM-Sum"]:
    base = ROOT / "space" / name
    for folder in ["tables", "manifests", "umap"]:
        (base / folder).mkdir(parents=True, exist_ok=True)
    path = REF / "FM/embeddings.npy" if name == "FM" else ROOT / "embeddings" / name / "embeddings.npy"
    x = np.load(path)
    xy = umap.UMAP(**cfg["umap"]).fit_transform(x)
    if name == "FM":
        np.testing.assert_array_equal(
            xy, pd.read_parquet(ref / "umap/umap_coordinates.parquet")[["UMAP_1", "UMAP_2"]].values
        )
    uv = np.column_stack([(rankdata(xy[:, j]) - 1) / 8999 for j in range(2)])
    rgb = colors(None, "OpponentHueDisk", uv)
    rgba = np.c_[rgb / 255, np.full(len(x), 0.8)]
    pd.DataFrame(
        dict(scene_id=sc.scene_id, UMAP_1=xy[:, 0], UMAP_2=xy[:, 1], R=rgb[:, 0], G=rgb[:, 1], B=rgb[:, 2])
    ).to_parquet(base / "umap/umap_coordinates.parquet")
    write(
        base / "manifests/color_mapping_manifest.json",
        dict(
            palette="OpponentHueDisk",
            umap=cfg["umap"],
            embedding=sha(path),
            trustworthiness=trustworthiness(x, xy, n_neighbors=30, metric="cosine"),
        ),
    )
    low = xy.min(0) - 0.5
    high = xy.max(0) + 0.5
    layout = dict(viewports=dict(main=[low[0], high[0], low[1], high[1]]), insets={})
    write(base / "manifests/umap_layout.json", layout)
    figures.descriptors(base, xy, df, read(desc / "dictionary.json"))
    figures.seoul(base, xy, geo, rgba, layout)
    spatial(base, x.astype(float), geo, cfg["spatial"])
    distance = pdist(geo)
    gamma = 0.5 * pdist(x.astype(float), metric="sqeuclidean")
    assert len(gamma) == 40495500
    np.testing.assert_allclose(distance[cloud.pair_id], cloud.geographic_distance_m)
    if name == "FM":
        np.testing.assert_allclose(gamma[cloud.pair_id], cloud.semivariance)
    sample = cloud.assign(semivariance=gamma[cloud.pair_id])
    sample.to_parquet(base / "umap/variogram_cloud_pairs.parquet")
    write(
        base / "manifests/variogram_pair_sampling_manifest.json", dict(source=str(ref), sample=len(sample))
    )
    edges = cfg["variogram"]["edges_m"] + [np.inf]
    rows = []
    for lo, hi in zip(edges, edges[1:]):
        mask = (distance >= lo) & (distance < hi)
        v = gamma[mask]
        rows.append(
            dict(
                lower_m=lo,
                upper_m=hi,
                pair_count=len(v),
                mean_distance_m=distance[mask].mean(),
                mean_semivariance=v.mean(),
                q1_semivariance=np.quantile(v, 0.25),
                q3_semivariance=np.quantile(v, 0.75),
            )
        )
    pd.DataFrame(rows).to_csv(base / "tables/variogram_bin_statistics.csv", index=False)
    figures.variogram(base)
    print(name, "PASS", flush=True)
