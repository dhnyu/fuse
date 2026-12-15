"""§4.3 frozen probes. Historical P14 stripes and common spatial folds."""

from supplementary.fm_sum import *
import pandas as pd
from scipy.stats import pearsonr, spearmanr
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.decomposition import PCA
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold
from sklearn.metrics import r2_score, mean_absolute_error

D = ROOT / "diagnostics"
D.mkdir(exist_ok=True)
sc = pd.read_csv(REF / "scene_ids.csv")
xy = sc[["center_x", "center_y"]].to_numpy()
pilot = read(POST / "screening/phase1/screening_checkpoint_evaluations.json")
subset = read(
    Path(next(a["receipt"] for a in pilot if a["variant"] == "sum" and a["rung"] == 512)).parent
    / "scene_ids.json"
)
stripe = np.floor(xy[:, 0] / 4000).astype(int) % 3
fold = np.full(9000, -1)
for i, (_, test) in enumerate(
    GroupKFold(5).split(xy, groups=np.unique(np.floor(xy / 4000), axis=0, return_inverse=True)[1].ravel())
):
    fold[test] = i
sc["fold"] = fold
sc["stripe"] = stripe
sc["pilot"] = sc.scene_id.isin(subset)
assert sc.pilot.sum() == len(subset) and (fold >= 0).all()
sc.to_csv(D / "folds.csv", index=False)
rows = []
norms = []
pred = []
for name in ["FM", "FM-Sum"]:
    base = ROOT / "embeddings" / name
    counts = np.load(base / "counts.npy")
    assert np.array_equal(counts, np.load(ROOT / "embeddings/FM/counts.npy"))
    y = np.c_[counts, np.log1p(counts)]
    pooled = np.load(base / "pooled.npy")
    raw = np.load(base / "raw.npy")
    unit = np.load(REF / "FM/embeddings.npy" if name == "FM" else base / "embeddings.npy")
    assert np.allclose(unit, raw / np.linalg.norm(raw, axis=1, keepdims=True), atol=2e-6)
    for stage, x in [("concat", pooled), ("raw", raw), ("unit", unit)] + [
        (t, pooled[:, j * 256 : (j + 1) * 256]) for j, t in enumerate("BRP")
    ]:
        x = x.astype(float)
        norm = np.linalg.norm(x, axis=1)
        for j, t in enumerate("BRP"):
            norms.append(
                dict(
                    model=name,
                    stage=stage,
                    target=t,
                    median=np.median(norm),
                    p99=np.quantile(norm, 0.99),
                    maximum=norm.max(),
                    pearson=pearsonr(counts[:, j], norm).statistic,
                    spearman=spearmanr(counts[:, j], norm).statistic,
                )
            )
        for protocol, f, keep in [
            ("pilot", stripe, sc.pilot.to_numpy()),
            ("stripe", stripe, np.ones(9000, bool)),
            ("block", fold, np.ones(9000, bool)),
        ]:
            p = np.zeros_like(y)
            for i in np.unique(f):
                tr = (f != i) & keep
                te = (f == i) & keep
                fit = make_pipeline(
                    StandardScaler(), PCA(n_components=32, svd_solver="full"), Ridge(alpha=1)
                )
                p[te] = fit.fit(x[tr], y[tr]).predict(x[te])
            for j, t in enumerate(["B", "R", "P", "logB", "logR", "logP"]):
                if stage in ("B", "R", "P") and stage != t[-1]:
                    continue
                for i in [*np.unique(f), -1]:
                    a = keep if i < 0 else keep & (f == i)
                    o = y[a, j]
                    z = p[a, j]
                    rows.append(
                        dict(
                            model=name,
                            protocol=protocol,
                            fold=i,
                            stage=stage,
                            target=t,
                            n=len(o),
                            r2=r2_score(o, z),
                            rmse=np.sqrt(np.mean((o - z) ** 2)),
                            mae=mean_absolute_error(o, z),
                            pearson=pearsonr(o, z).statistic,
                            spearman=spearmanr(o, z).statistic,
                        )
                    )
                if protocol == "block" and stage == "unit":
                    pred.append(
                        pd.DataFrame(
                            dict(
                                scene_id=sc.scene_id,
                                model=name,
                                target=t,
                                fold=f,
                                observed=y[:, j],
                                prediction=p[:, j],
                            )
                        )
                    )
pd.concat(pred).to_parquet(D / "count_predictions.parquet", index=False)
pd.DataFrame(rows).to_csv(D / "probing.csv", index=False)
pd.DataFrame(norms).to_csv(D / "magnitude.csv", index=False)
# Count Q is supplementary; preserve the original 22 descriptors.
from scipy.spatial.distance import cdist

geo = cdist(xy, xy)
records = []
for mode, cut in [("standard", 0), ("nonlocal", 2000)]:
    ok = geo >= cut
    np.fill_diagonal(ok, False)
    for j, t in enumerate("BRP"):
        delta = cdist(counts[:, j, None], counts[:, j, None])
        den = (delta * ok).sum(1) / ok.sum(1)
        for m in ["FM", "FM-Sum"]:
            top = np.load(ROOT / "retrieval" / f"{m}_{mode}_top100.npy")[:, :10]
            records.append(
                pd.DataFrame(
                    dict(
                        scene_id=sc.scene_id,
                        mode=mode,
                        model=m,
                        target=t,
                        Q=delta[np.arange(9000)[:, None], top].mean(1) / den,
                    )
                )
            )
pd.concat(records).to_parquet(D / "count_Q.parquet", index=False)
