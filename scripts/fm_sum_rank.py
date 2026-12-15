"""Exact full-gallery cosine rankings and paired diagnostics; no quality selection."""

import os

for k in ["OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"]:
    os.environ[k] = "4"
import sys, time, itertools
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from supplementary.fm_sum import *
import pandas as pd
from scipy.spatial.distance import cdist

STUDY = Path("/mnt/hdd002/dhnyu/fusedata/experiments/ablation10_20261119")
ids = read(RANDOM / "embeddings/scene_ids.json")
assert ids == sorted(set(ids)) and len(ids) == 9000
n = len(ids)
table = pd.read_csv(STUDY / "scene_ids.csv").set_index("scene_id").loc[ids]
xy = table[["center_x", "center_y"]].to_numpy()
geo = cdist(xy, xy)
ret = ROOT / "retrieval"
ret.mkdir(exist_ok=True)
diag = ROOT / "diagnostics"
diag.mkdir(exist_ok=True)
np.save(ret / "centres.npy", xy)
write(ret / "scene_ids.json", ids)
models = {"FM": STUDY / "FM/embeddings.npy", "FM-Sum": ROOT / "embeddings/FM-Sum/embeddings.npy"}
assert pd.read_csv(STUDY / "scene_ids.csv").scene_id.tolist() == ids
for name in ["FM", "FM-Sum"]:
    assert read(ROOT / "embeddings" / name / "scene_ids.json") == ids
start = time.monotonic()
tops = {}
positions = {}
geostats = []
georank = []
geoqueries = []
decay = []
embstats = []
bins = np.array(
    [
        0,
        50,
        100,
        250,
        500,
        650,
        700,
        725,
        750,
        775,
        800,
        850,
        1000,
        1500,
        2000,
        3000,
        5000,
        10000,
        20000,
        50000,
        np.inf,
    ]
)
tri = np.triu_indices(n, 1)
gd = geo[tri]
binid = np.searchsorted(bins, gd, side="right") - 1
for name, path in models.items():
    z = np.load(path)
    assert (
        z.shape == (n, 256) and np.isfinite(z).all() and np.max(abs(np.linalg.norm(z, axis=1) - 1)) < 2e-5
    )
    _, dup = np.unique(z, axis=0, return_inverse=True)
    np.save(ret / f"{name}_duplicate_groups.npy", dup)
    sim = np.empty((n, n), np.float32)
    for st in range(0, n, 128):
        sim[st : st + 128] = z[st : st + 128] @ z.T
    np.save(ret / f"{name}_cosines.npy", sim)
    dist = 1 - sim[tri]
    ev = np.linalg.eigvalsh(np.cov(z.astype(float), rowvar=False))
    p = np.maximum(ev, 0)
    p /= p.sum()
    embstats.append(
        dict(
            model=name,
            effective_rank=float(np.exp(-(p[p > 0] * np.log(p[p > 0])).sum())),
            cosine_median=float(np.median(1 - dist)),
            mean_vector_norm=float(np.linalg.norm(z.mean(0))),
        )
    )
    for b in range(len(bins) - 1):
        v = dist[binid == b]
        if len(v):
            decay.append(
                dict(
                    model=name,
                    lower_m=bins[b],
                    upper_m=bins[b + 1],
                    pairs=len(v),
                    mean_dissimilarity=float(v.mean()),
                    std_dissimilarity=float(v.std()),
                    q05=float(np.quantile(v, 0.05)),
                    q50=float(np.median(v)),
                    q95=float(np.quantile(v, 0.95)),
                )
            )
    del dist
    for mode, threshold in [("standard", 0), ("nonlocal", 2000)]:
        rp = np.lib.format.open_memmap(
            ret / f"{name}_{mode}_rank_positions.npy", mode="w+", dtype=np.uint16, shape=(n, n)
        )
        rp[:] = 0
        top = np.empty((n, 100), np.int32)
        for st in range(0, n, 128):
            en = min(n, st + 128)
            qi = np.arange(st, en)
            sc = sim[st:en].copy()
            eligible = geo[st:en] >= threshold
            eligible[np.arange(en - st), qi] = False
            sc[~eligible] = -np.inf
            order = np.argsort(-sc, axis=1, kind="stable")
            top[st:en] = order[:, :100]
            for j, q in enumerate(qi):
                v = order[j, : eligible[j].sum()]
                assert len(v) >= 100 and q not in v
                assert np.all(geo[q, v] >= threshold)
                rp[q, v] = np.arange(1, len(v) + 1, dtype=np.uint16)
        rp.flush()
        if name == "FM":
            old = pd.read_parquet(STUDY / "analysis" / f"FM_{mode}_top10.parquet")
            expected = (
                old.pivot(index="query_scene_id", columns="rank", values="candidate_scene_id")
                .loc[ids]
                .to_numpy()
            )
            assert np.array_equal(np.array(ids)[top[:, :10]], expected), (
                "Historical FM Top10 changed",
                mode,
            )
        positions[name, mode] = rp
        tops[name, mode] = top
        np.save(ret / f"{name}_{mode}_top100.npy", top)
        g = geo[np.arange(n)[:, None], top]
        delta = abs(xy[:, None] - xy[top])
        inter = np.maximum(500 - delta, 0).prod(2)
        scores = sim[np.arange(n)[:, None], top]
        pd.DataFrame(
            dict(
                model=name,
                query_scene_id=np.repeat(ids, 100),
                candidate_scene_id=np.array(ids)[top].ravel(),
                rank=np.tile(np.arange(1, 101), n),
                cosine_similarity=scores.ravel(),
                geographic_distance_m=g.ravel(),
                window_overlap_fraction=(inter / 250000).ravel(),
                window_IoU=(inter / (500000 - inter)).ravel(),
            )
        ).to_parquet(ret / f"{name}_{mode}_top100.parquet", index=False)
        for rank in range(100):
            georank.append(
                dict(
                    model=name,
                    mode=mode,
                    rank=rank + 1,
                    mean_m=float(g[:, rank].mean()),
                    median_m=float(np.median(g[:, rank])),
                    q05_m=float(np.quantile(g[:, rank], 0.05)),
                    q95_m=float(np.quantile(g[:, rank], 0.95)),
                )
            )
        for k in [1, 5, 10, 20, 50, 100]:
            a = g[:, :k]
            geoqueries.append(
                pd.DataFrame(
                    dict(
                        model=name,
                        mode=mode,
                        K=k,
                        query_scene_id=ids,
                        mean_distance_m=a.mean(1),
                        median_distance_m=np.median(a, axis=1),
                        q05_m=np.quantile(a, 0.05, axis=1),
                        q95_m=np.quantile(a, 0.95, axis=1),
                        rank1_distance_m=g[:, 0],
                        rank1_within750=g[:, 0] < 750,
                        rank1_within2000=g[:, 0] < 2000,
                    )
                )
            )
            geostats.append(
                dict(
                    model=name,
                    mode=mode,
                    K=k,
                    mean_distance_m=float(a.mean()),
                    median_distance_m=float(np.median(a)),
                    q05_m=float(np.quantile(a, 0.05)),
                    q95_m=float(np.quantile(a, 0.95)),
                    rank1_under750=float((g[:, 0] < 750).mean()),
                    rank1_under2000=float((g[:, 0] < 2000).mean()),
                )
            )
        print("RANK", name, mode, time.monotonic() - start, flush=True)
    del sim
pd.DataFrame(georank).to_csv(diag / "geographic_distance_by_rank.csv", index=False)
pd.concat(geoqueries).to_parquet(diag / "query_geographic_distances.parquet", index=False)
pd.DataFrame(decay).to_csv(diag / "distance_decay.csv", index=False)
pd.DataFrame(embstats).to_csv(diag / "embedding_geometry.csv", index=False)
pd.DataFrame(geostats).to_csv(diag / "geographic_distances.csv", index=False)
frames = []
for mode in ["standard", "nonlocal"]:
    for left, right in [("FM", "FM-Sum")]:
        aa, bb = tops[left, mode], tops[right, mode]
        ra, rb = positions[left, mode], positions[right, mode]
        rho = []
        rbo = []
        ds = []
        iou = []
        for q in range(n):
            ok = ra[q] > 0
            assert np.array_equal(ok, rb[q] > 0)
            m = ok.sum()
            d = ra[q, ok].astype(float) - rb[q, ok]
            rho.append(1 - 6 * np.square(d).sum() / (m * (m * m - 1)))
            prefix = np.array([len(set(aa[q, :k]) & set(bb[q, :k])) / k for k in range(1, 101)])
            p = 0.9
            rbo.append((1 - p) * np.sum(prefix * p ** np.arange(100)) + prefix[-1] * p**100)
        delta = abs(xy[aa[:, 0]] - xy[bb[:, 0]])
        intersection = np.maximum(500 - delta, 0).prod(1)
        centre = np.linalg.norm(delta, axis=1)
        for k in [1, 5, 10, 20, 50, 100]:
            common = np.array([len(set(a[:k]) & set(b[:k])) for a, b in zip(aa, bb)])
            frames.append(
                pd.DataFrame(
                    dict(
                        query_scene_id=ids,
                        left=left,
                        right=right,
                        mode=mode,
                        K=k,
                        overlap_ratio=common / k,
                        jaccard=common / (2 * k - common),
                        full_eligible_Spearman=rho,
                        RBO_p09_depth100_extrapolated=rbo,
                        retrieved_rank1_centres_distance_m=centre,
                        retrieved_rank1_window_IoU=intersection / (500000 - intersection),
                    )
                )
            )
metrics = pd.concat(frames)
metrics.to_parquet(diag / "query_comparison.parquet", index=False)
metrics.groupby(["left", "right", "mode", "K"]).mean(numeric_only=True).to_csv(
    diag / "aggregate_comparison.csv"
)
write(
    diag / "ranking_validation.json",
    dict(
        status="PASS",
        queries=n,
        models=list(models),
        gallery="same original9000",
        standard="self excluded",
        nonlocal_rule="self excluded and EPSG5186 centre distance >=2000m",
        tie="descending float32 cosine then lexical scene ID",
        full_rank_positions="uint16 1-based, 0 ineligible",
        Spearman="entire identical eligible gallery, not truncated Top100",
        RBO="finite extrapolated RBO p=.9 depth100; not infinite ranking exact RBO",
        source_hash=sha(__file__),
        seconds=time.monotonic() - start,
        embedding_hashes={k: sha(v) for k, v in models.items()},
        human_similarity="UNASSESSED",
    ),
)
print("PASS", flush=True)
