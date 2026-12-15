"""Canonical 22-descriptor Q: exact eligible Random, complete Top10, paired support."""

import os

for k in ["OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"]:
    os.environ[k] = "2"
import sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from supplementary.fm_sum import *
import pandas as pd
from scipy.spatial.distance import cdist

DESC = Path(
    "/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/s11_representation/df3b397b64b6aeebde547b2e/descriptor_acceptance/accepted"
)
ret = ROOT / "retrieval"
ids = read(ret / "scene_ids.json")
n = len(ids)
xy = np.load(ret / "centres.npy")
geo = cdist(xy, xy)
df = pd.read_parquet(DESC / "descriptors.parquet").set_index("scene_id").loc[ids]
models = ["FM", "FM-Sum"]
top = {
    (m, mode): np.load(ret / f"{m}_{mode}_top100.npy")[:, :10]
    for m in models
    for mode in ["standard", "nonlocal"]
}
frames = []
start = time.monotonic()
for spec in read(DESC / "dictionary.json"):
    key = spec["id"]
    vals = df[key].tolist()
    ok = np.array([v is not None and not (np.isscalar(v) and pd.isna(v)) for v in vals])
    good = np.asarray([v for v, g in zip(vals, ok) if g], float)
    good = good[:, None] if spec["kind"] == "scalar" else good
    v = np.full((n, good.shape[1]), np.nan)
    v[ok] = good
    delta = cdist(v, v)
    for mode, threshold in [("standard", 0), ("nonlocal", 2000)]:
        eligible = (geo >= threshold) & ~np.eye(n, dtype=bool) & np.isfinite(delta)
        den = np.divide(
            np.where(eligible, delta, 0).sum(1),
            eligible.sum(1),
            out=np.full(n, np.nan),
            where=eligible.sum(1) > 0,
        )
        for m in models:
            errors = delta[np.arange(n)[:, None], top[m, mode]]
            valid = np.isfinite(errors).sum(1)
            q = np.divide(errors.mean(1), den, out=np.full(n, np.nan), where=den > 0)
            frames.append(
                pd.DataFrame(
                    dict(
                        model=m,
                        query_scene_id=ids,
                        descriptor=key,
                        family=spec["family"],
                        mode=mode,
                        Q=q,
                        top10_mean_difference=errors.mean(1),
                        random_expectation=den,
                        primary_complete=(valid == 10) & np.isfinite(q),
                        valid_top10=valid,
                        random_valid_candidates=eligible.sum(1),
                    )
                )
            )
    print(key, time.monotonic() - start, flush=True)
allq = pd.concat(frames)
diag = ROOT / "diagnostics"
allq.to_parquet(diag / "descriptor_Q_queries.parquet", index=False)
summary = []
paired = []
for (m, k, mode), g in allq.groupby(["model", "descriptor", "mode"]):
    a = g[g.primary_complete]
    summary.append(
        dict(
            model=m,
            descriptor=k,
            mode=mode,
            n=len(a),
            q25=a.Q.quantile(0.25),
            q75=a.Q.quantile(0.75),
            median_Q=float(a.Q.median()),
            fraction_below1=float(a.Q.lt(1).mean()),
        )
    )
for (k, mode), g in allq.groupby(["descriptor", "mode"]):
    for l, r in [("FM", "FM-Sum")]:
        a = g[g.model == l].set_index("query_scene_id")
        b = g[g.model == r].set_index("query_scene_id")
        ok = a.primary_complete & b.primary_complete
        paired.append(
            dict(
                left=l,
                right=r,
                descriptor=k,
                mode=mode,
                common_queries=int(ok.sum()),
                left_median_Q=float(a.loc[ok, "Q"].median()),
                right_median_Q=float(b.loc[ok, "Q"].median()),
                median_paired_difference=float((b.loc[ok, "Q"] - a.loc[ok, "Q"]).median()),
            )
        )
pd.DataFrame(summary).to_csv(diag / "descriptor_Q_summary.csv", index=False)
pd.DataFrame(paired).to_csv(diag / "descriptor_Q_pairwise.csv", index=False)
write(
    diag / "descriptor_Q_receipt.json",
    dict(
        status="PASS",
        seconds=time.monotonic() - start,
        source=str(DESC),
        source_hash=sha(DESC / "descriptors.parquet"),
        dictionary_hash=sha(DESC / "dictionary.json"),
        formula="scalar absolute / composition Euclidean; exact eligible random expectation; complete Top10; pairwise common support; no missingness imputation",
        human_similarity="UNASSESSED",
    ),
)
