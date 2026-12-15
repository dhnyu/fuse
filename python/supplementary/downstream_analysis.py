"""English figures and scientific reports; no representation/predictor changes."""

from supplementary.downstream_common import *
from supplementary.downstream_prediction import metrics
from scipy.spatial import cKDTree
from scipy import sparse
from scipy.stats import spearmanr
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm


def markdown(d):
    return (
        "| "
        + " | ".join(map(str, d.columns))
        + " |\n|"
        + "|".join(["---"] * len(d.columns))
        + "|\n"
        + "\n".join(
            "| "
            + " | ".join(
                "NA" if pd.isna(v) else str(round(v, 5)) if isinstance(v, float) else str(v) for v in row
            )
            + " |"
            for row in d.itertuples(index=False, name=None)
        )
    )


def report(kind, body, status):
    r = root()
    p = (
        REPO
        / "reports"
        / f"{datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y%m%d_%H%M')}_downstream_prediction_{kind}_report.md"
    )
    if p.exists():
        p = (
            REPO
            / "reports"
            / f"{datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).strftime('%Y%m%d_%H%M')}_downstream_prediction_{kind}_report_revision_{len(list(REPO.joinpath('reports').glob('*downstream_prediction*')))}.md"
        )
    before = json.load(open(r / "evidence/repository_before.json"))
    header = f"""# Downstream prediction {kind} report

Status: **{status}**. Created: {stamp()} (Asia/Seoul).

Input prompt: execute supplementary Phase 2A target construction, 2B shared nested CV, and 2C frozen Ridge/cosine-kNN evaluation for ten FINAL representations and eleven fixed external targets. No encoder inference/training, handcrafted predictors, dissertation edits, commits or pushes.

Implementation HEAD: `{before[str(REPO)]["head"].strip()}`. Dissertation HEAD: `{before["/members/dhnyu/dhnyu-masters-dissertation"]["head"].strip()}`. Historical ablation execution snapshot remains the model authority; current HEAD does not replace its provenance. Existing working-tree changes were preserved. [Configuration]({REPO / "config/downstream_prediction.yml"}), [external run]({r}), [target contracts]({r / "contracts/TARGET_CONTRACTS.yaml"}), [prediction protocol]({r / "contracts/PREDICTION_CONTRACT.json"}).

"""
    p.write_text(header + body + "\n")
    write_json(r / "manifest" / f"report_{kind}.json", dict(path=str(p), sha256=sha(p)))
    return p


def savefig(fig, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path.with_suffix(".png"), dpi=180, bbox_inches="tight")
    fig.savefig(path.with_suffix(".pdf"), bbox_inches="tight")
    plt.close(fig)


def dependence(xy, y):
    n = len(y)
    if n < 10 or np.var(y) == 0:
        return [], dict(
            moran_i=np.nan,
            n=n,
            weight_definition="symmetric binary 8-nearest-neighbor graph; no IID significance test",
        )
    tree = cKDTree(xy)
    nn = tree.query(xy, k=min(9, n))[1][:, 1:]
    rr = np.repeat(np.arange(n), nn.shape[1])
    cc = nn.ravel()
    W = sparse.coo_matrix((np.ones(len(rr)), (rr, cc)), shape=(n, n)).tocsr()
    W = W.maximum(W.T)
    W.data[:] = 1
    z = y - y.mean()
    m = float(n / W.sum() * (z @ (W @ z)) / (z @ z))
    rng = np.random.default_rng(20261130)
    a = rng.integers(0, n, 100000)
    b = rng.integers(0, n, 100000)
    ok = a != b
    a = a[ok]
    b = b[ok]
    distance = np.linalg.norm(xy[a] - xy[b], axis=1)
    sem = 0.5 * (y[a] - y[b]) ** 2
    edges = np.arange(0, 30001, 1000)
    rows = []
    for lo, hi in zip(edges[:-1], edges[1:]):
        keep = (distance >= lo) & (distance < hi)
        rows.append(
            dict(
                distance_m=(lo + hi) / 2,
                semivariance=float(sem[keep].mean()) if keep.any() else np.nan,
                pair_count=int(keep.sum()),
            )
        )
    return rows, dict(
        moran_i=m,
        n=n,
        weight_definition="symmetric binary 8-nearest-neighbor graph; exploratory, no IID p-value",
    )


def phase_a_report():
    r = root()
    ss = scene()
    table = pd.read_parquet(r / "phase2a/targets/scene_target.parquet").merge(
        ss, on="scene_id", validate="many_to_one"
    )
    acc = pd.read_csv(r / "phase2a/qc/TARGET_ACCEPTANCE.csv")
    for t, label in zip(TARGETS, LABELS):
        d = table[table.target_id == t]
        fig, axes = plt.subplots(2, 3, figsize=(13, 8))
        xy = d[["center_x", "center_y"]].to_numpy() / 1000
        for ax, values, title in [
            (axes[0, 0], d.spatial_coverage_full_window, "Full-window coverage"),
            (axes[0, 1], d.eligible.astype(int), "Eligibility"),
            (axes[0, 2], d.value.where(d.eligible), "Observed eligible target"),
            (axes[1, 0], (~d.eligible).astype(int), "Missing/ineligible scenes"),
        ]:
            sc = ax.scatter(xy[:, 0], xy[:, 1], c=values, s=2)
            fig.colorbar(sc, ax=ax)
            ax.set(title=title, aspect="equal", xlabel="EPSG:5186 x (km)", ylabel="y (km)")
        axes[1, 1].hist(d.loc[d.eligible, "value"], bins=45)
        axes[1, 1].set_title("Eligible target distribution")
        axes[1, 2].hist(d.spatial_coverage_eligible_domain.dropna(), bins=40)
        axes[1, 2].set_title("Eligible-domain coverage")
        fig.suptitle(label)
        savefig(fig, r / f"phase2a/figures/{t}_coverage")
    body = (
        "## Actual execution and acceptance\n\n"
        + markdown(acc[["target_id", "eligible_scenes", "ineligible_scenes", "status"]])
        + f"""\n\nAll 99,000 combinations remain in [scene_target.parquet]({r / "phase2a/targets/scene_target.parquet"}). Five SGIS grids, 365 daily living files, all Seoul land-value records intersecting the scene extent, and all 79 ECOSTRESS observations were processed. [Source SHA-256 manifest]({r / "manifest/SOURCE_MANIFEST.csv"}) binds raw inputs. Historical 1,600-scene target values were not reused. Male/female counts are excluded.

## Method and limitations

SGIS uses released, privacy-protected counts, area interpolation, explicit observed zero, and a conservative 90% valid area gate over the supplied grid lattice. No habitable-domain mask is inferred from missing records; suppression and omitted cells remain unavailable. Counts are not inflated to the full scene. Living population requires at least90% valid spatial support per hour and90% of expected hours per temporal category; the prior >=1-hour partial-support rule is not used. The validated holiday calendar includes January27 and June3. Geometry intersections are reused through sparse matrices.

Land prices must be positive. Same-ID duplicates are rejected. Invalid polygons are repaired in memory; source files stay unchanged. Distinct parcels with unresolved overlapping area >0.1m² cause scene exclusion. No arbitrary parcel-price priority is used. Coverage uses union cadastral support and valid-price union; roads/water without parcels are not labeled missing-price parcels. Numerical and genuine overlapping support are reported separately. This conservative exclusion may concentrate eligibility geographically.

LST uses native70m pixel overlap, mandatory QC00, cloud0 and the official finite Kelvin range. Per-acquisition coverage >=50%, >=12 accepted acquisitions, and all four quarters are required. The annual summary averages sampled acquisition means, not continuous annual temperature. Dates differ across targets; this is not temporal forecasting.

## Validation and resources

Unique scene/target keys, finite eligible values, transforms, expected dates/hours/acquisitions, geometry validity, original support denominators and independent SGIS numerical oracle were checked. [QC]({r / "phase2a/qc"}) and [resource measurements]({r / "resources"}) include failed pilots and corrected runs. Pilot Date storage-type and acquisition timestamp parsing errors were corrected before production. Original source-gap numerical tolerance is0.1m²; larger discrepancies exclude affected scenes. Source values and eligibility are frozen before any prediction fits.

[Coverage figures]({r / "phase2a/figures"}), [coverage summaries]({r / "phase2a/coverage"}), [support incidence]({r / "phase2a/source_support"}). Next: target-specific nested CV acceptance; a dataset pass is not a CV or prediction pass.
"""
    )
    return report("phase_2a", body, "COMPLETE WITH LIMITATIONS")


def phase_b_report():
    r = root()
    ss = scene()
    table = pd.read_parquet(r / "phase2a/targets/scene_target.parquet").merge(
        ss, on="scene_id", validate="many_to_one"
    )
    acc = pd.read_csv(r / "phase2b/qc/SPATIAL_CV_ACCEPTANCE.csv")
    master = pd.read_parquet(r / "phase2b/folds/MASTER_SCENE_BLOCKS.parquet")
    vario = []
    morans = []
    fig, ax = plt.subplots(figsize=(8, 7))
    sc = ax.scatter(
        master.center_x / 1000, master.center_y / 1000, c=master.spatial_fold_candidate, s=2, cmap="tab10"
    )
    fig.colorbar(sc, ax=ax)
    ax.set(
        title="Fixed 4 km spatial blocks / five outer folds",
        aspect="equal",
        xlabel="EPSG:5186 x (km)",
        ylabel="y (km)",
    )
    savefig(fig, r / "phase2b/figures/master_spatial_blocks")
    for t, label in zip(TARGETS, LABELS):
        d = table[(table.target_id == t) & table.eligible]
        v, m = dependence(d[["center_x", "center_y"]].to_numpy(), d.value.to_numpy())
        vario.extend([dict(target_id=t, **z) for z in v])
        morans.append(dict(target_id=t, **m))
        fig, ax = plt.subplots(figsize=(6, 4))
        ax.plot([q["distance_m"] / 1000 for q in v], [q["semivariance"] for q in v], marker=".")
        ax.set(
            title=label + " — empirical semivariogram",
            xlabel="Distance (km)",
            ylabel="Semivariance (original units²)",
        )
        savefig(fig, r / f"phase2b/figures/{t}_semivariogram")
        split = json.load(open(r / f"phase2b/folds/{t}.json"))
        fig, axes = plt.subplots(1, 5, figsize=(18, 4))
        for ax, f in zip(axes, split["schemes"]["spatial"]):
            train = ss.scene_id.isin(f["train_scene_ids"])
            test = ss.scene_id.isin(f["test_scene_ids"])
            eligible = ss.scene_id.isin(d.scene_id)
            excluded = eligible & ~train & ~test
            for mask, color, lab in [
                (excluded, "#bbbbbb", "Excluded"),
                (train, "#3182bd", "Train"),
                (test, "#e6550d", "Test"),
            ]:
                ax.scatter(
                    ss.loc[mask, "center_x"] / 1000,
                    ss.loc[mask, "center_y"] / 1000,
                    c=color,
                    s=1,
                    label=lab,
                )
            ax.set(title=f"Fold {f['outer_fold']}", aspect="equal")
            ax.tick_params(labelsize=6)
        axes[0].legend(markerscale=4, fontsize=7)
        fig.suptitle(label + " — retained train/test/excluded")
        savefig(fig, r / f"phase2b/figures/{t}_folds")
    pd.DataFrame(vario).to_csv(r / "phase2b/qc/TARGET_SEMIVARIOGRAM.csv", index=False)
    pd.DataFrame(morans).to_csv(r / "phase2b/qc/TARGET_MORAN_I.csv", index=False)
    body = (
        "## CV acceptance\n\n"
        + markdown(acc)
        + f"""\n\nThe Phase1 master 4km blocks and seed20261130 assignments were preserved. Eligible scenes appear exactly once as outer tests. Buffer exclusion only removes training candidates. Outer and inner spatial splits enforce500m window distance and no common original source support; no model-specific folds are generated. Inner folds use only retained outer-training blocks. Original random master assignments are reused without spatial buffering.

Temporal support uses a conservative base-cell superset: proving no shared100m/250m/raster cell also proves no shared contributing grid-hour or acquisition-pixel. The same acquisition alone is never a shared source ID. Valid parcel IDs are explicitly excluded even beyond the buffer. [Leakage audit]({r / "phase2b/qc/SOURCE_SUPPORT_LEAKAGE_AUDIT.csv"}) reports random overlap instead of hiding it.

Minimum samples: outer train500/test100; inner train250/validation50. No threshold was relaxed after seeing model performance. [Fold counts]({r / "phase2b/qc/FOLD_SAMPLE_SIZE_SUMMARY.csv"}), [distributions]({r / "phase2b/qc/FOLD_TARGET_DISTRIBUTION_SUMMARY.csv"}), [figures]({r / "phase2b/figures"}). Exploratory semivariograms use fixed random pair samples; Moran's I uses symmetric binary8-neighbor weights, without IID p-values. These diagnostics do not tune prediction hyperparameters.

The encoders already saw Seoul through unsupervised pretraining. This evaluates held-out target prediction within Seoul, not transfer to an unseen pretraining city. Random/spatial differences also reflect training sample sizes and exclusion rules, not only spatial autocorrelation. [Immutable CV manifest]({r / "phase2b/CV_MANIFEST.json"}). Only PASS targets proceed to fitting.
"""
    )
    return report(
        "phase_2b", body, "COMPLETE WITH LIMITATIONS" if (acc.status == "PASS").any() else "BLOCKED"
    )


def analyze():
    r = root()
    o = pd.read_parquet(r / "phase2c/predictions/OOF_PREDICTIONS.parquet")
    ss = scene()
    model = models()
    keys = ["target_id", "model_id", "predictor", "cv_scheme"]
    mean = o[o.predictor == "training_mean"][["scene_id", "target_id", "cv_scheme", "predicted"]].rename(
        columns={"predicted": "mean_prediction"}
    )
    o = o.merge(mean, on=["scene_id", "target_id", "cv_scheme"], validate="many_to_one")
    pooled = []
    foldwise = []
    for key, g in o.groupby(keys, sort=False):
        row = dict(zip(keys, key))
        a = metrics(g.observed.to_numpy(), g.predicted.to_numpy())
        den = float(np.sum((g.observed - g.mean_prediction) ** 2))
        a["skill_mean"] = 1 - float(np.sum((g.observed - g.predicted) ** 2)) / den if den > 0 else np.nan
        for k, v in metrics(g.observed_transformed.to_numpy(), g.predicted_transformed.to_numpy()).items():
            a["transformed_" + k] = v
        pooled.append(
            dict(**row, scene_count=len(g), negative_prediction_count=int((g.predicted < 0).sum()), **a)
        )
        for f, h in g.groupby("outer_fold"):
            q = metrics(h.observed.to_numpy(), h.predicted.to_numpy())
            foldwise.append(
                dict(
                    **row,
                    outer_fold=f,
                    test_count=len(h),
                    training_count=int(h.training_sample_count.iloc[0]),
                    buffer_exclusion_count=int(h.buffer_exclusion_count.iloc[0]),
                    source_exclusion_count=int(h.source_exclusion_count.iloc[0]),
                    selected_hyperparameter_id=h.selected_hyperparameter_id.iloc[0],
                    **q,
                )
            )
    pm = pd.DataFrame(pooled)
    fm = pd.DataFrame(foldwise)
    pm.to_csv(r / "phase2c/metrics/POOLED_METRICS.csv", index=False)
    fm.to_csv(r / "phase2c/metrics/FOLD_METRICS.csv", index=False)
    pm[pm.predictor.isin(["training_mean", "coordinate_ridge"])].to_csv(
        r / "phase2c/metrics/REFERENCE_MODEL_METRICS.csv", index=False
    )
    actual = pm[pm.model_id.isin(model.model_id)].copy()
    actual["rank_r2"] = actual.groupby(["target_id", "predictor", "cv_scheme"]).r2.rank(
        ascending=False, method="min"
    )
    actual.to_csv(r / "phase2c/metrics/MODEL_TARGET_RANKINGS.csv", index=False)
    # Paired ablations with registry direction, same OOF scene IDs.
    registry = pd.read_csv(AUDIT / "ABLATION_COMPARISON_REGISTRY.csv")
    registry = registry[registry.contrast_id.str.match("MC")]
    deltas = []
    for c in registry.itertuples():
        for (t, pred, scheme), g in actual.groupby(["target_id", "predictor", "cv_scheme"]):
            a = g[g.model_id == c.reference_model].iloc[0]
            b = g[g.model_id == c.comparison_model].iloc[0]
            ia = o[
                (o.target_id == t)
                & (o.predictor == pred)
                & (o.cv_scheme == scheme)
                & (o.model_id == c.reference_model)
            ].scene_id
            ib = o[
                (o.target_id == t)
                & (o.predictor == pred)
                & (o.cv_scheme == scheme)
                & (o.model_id == c.comparison_model)
            ].scene_id
            assert set(ia) == set(ib)
            deltas.append(
                dict(
                    contrast_id=c.contrast_id,
                    target_id=t,
                    predictor=pred,
                    cv_scheme=scheme,
                    reference_model=c.reference_model,
                    comparison_model=c.comparison_model,
                    delta_r2=b.r2 - a.r2,
                    delta_rmse=b.rmse - a.rmse,
                    delta_mae=b.mae - a.mae,
                    controlled_comparison=c.controlled_comparison,
                )
            )
    delta = pd.DataFrame(deltas)
    delta.to_csv(r / "phase2c/ablation/ABLATION_DIFFERENCES.csv", index=False)
    random = actual[actual.cv_scheme == "random"]
    spatial = actual[actual.cv_scheme == "spatial"]
    comparison = spatial.merge(
        random, on=["model_id", "target_id", "predictor"], suffixes=("_spatial", "_random")
    )
    comparison["delta_r2_random_minus_spatial"] = comparison.r2_random - comparison.r2_spatial
    comparison["delta_rmse_spatial_minus_random"] = comparison.rmse_spatial - comparison.rmse_random
    comparison.to_csv(r / "phase2c/metrics/RANDOM_VERSUS_SPATIAL.csv", index=False)
    # Heatmaps preserve all11 targets, blocked columns remain visibly NA.
    vmin = min(-0.05, float(actual.r2.min()))
    vmax = max(0.05, float(actual.r2.max()))
    labels = model.display_name.tolist()
    order = model.model_id.tolist()
    for scheme in ["spatial", "random"]:
        for predictor in ["ridge", "cosine_knn"]:
            for metric in ["r2", "rmse", "mae"] if scheme == "spatial" else ["r2"]:
                data = (
                    actual[(actual.cv_scheme == scheme) & (actual.predictor == predictor)]
                    .pivot(index="model_id", columns="target_id", values=metric)
                    .reindex(index=order, columns=TARGETS)
                )
                values = data.to_numpy()
                color = values.copy()
                if metric != "r2":
                    denom = np.nanmax(color, axis=0)
                    color = color / np.where(denom > 0, denom, 1)
                    norm = None
                    cmap = "viridis_r"
                else:
                    norm = TwoSlopeNorm(vmin=vmin, vcenter=0, vmax=vmax)
                    cmap = "RdBu"
                fig, ax = plt.subplots(figsize=(15, 7))
                im = ax.imshow(np.ma.masked_invalid(color), aspect="auto", cmap=cmap, norm=norm)
                ax.set_xticks(range(11), LABELS, rotation=45, ha="right")
                ax.set_yticks(range(10), labels)
                for i in range(10):
                    for j in range(11):
                        ax.text(
                            j,
                            i,
                            "BLOCKED" if not np.isfinite(values[i, j]) else f"{values[i, j]:.3g}",
                            ha="center",
                            va="center",
                            fontsize=6,
                        )
                ax.set_title(
                    f"{scheme.title()} CV — {predictor} — {metric.upper()}"
                    + (
                        " (column/max colors; raw units annotated)"
                        if metric != "r2"
                        else " (zero-centered shared scale)"
                    )
                )
                fig.colorbar(im, ax=ax)
                savefig(fig, r / f"phase2c/figures/{scheme}_{predictor}_{metric}_heatmap")
    # FM maps and original/transformed prediction scatters for every accepted target.
    residual_stats = []
    variograms = []
    for t, label in zip(TARGETS, LABELS):
        d = o[(o.target_id == t) & (o.model_id == "FM") & (o.cv_scheme == "spatial")].merge(
            ss, on="scene_id", validate="many_to_one"
        )
        if d.empty:
            continue
        fig, axes = plt.subplots(1, 5, figsize=(20, 4))
        a = d[d.predictor == "ridge"]
        b = d[d.predictor == "cosine_knn"]
        lo = min(d.observed.min(), d.predicted.min())
        hi = max(d.observed.max(), d.predicted.max())
        lim = max(abs(d.residual).max(), 1e-12)
        for ax, g, col, title in [
            (axes[0], a, "observed", "Observed"),
            (axes[1], a, "predicted", "OOF Ridge"),
            (axes[2], a, "residual", "Ridge residual"),
            (axes[3], b, "predicted", "OOF cosine k-NN"),
            (axes[4], b, "residual", "k-NN residual"),
        ]:
            res = col == "residual"
            im = ax.scatter(
                g.center_x / 1000,
                g.center_y / 1000,
                c=g[col],
                s=3,
                cmap="RdBu" if res else "viridis",
                vmin=-lim if res else lo,
                vmax=lim if res else hi,
            )
            fig.colorbar(im, ax=ax)
            ax.set(title=title, aspect="equal", xlabel="x (km)", ylabel="y (km)")
        fig.suptitle(label + " — original units, point observations (overlapping windows)")
        savefig(fig, r / f"phase2c/figures/{t}_fm_maps")
        fig, axes = plt.subplots(2, 2, figsize=(10, 9))
        for col, (predictor, g) in enumerate([("ridge", a), ("cosine_knn", b)]):
            for row, suffix in enumerate(["", "_transformed"]):
                x = g["observed" + suffix]
                y = g["predicted" + suffix]
                axes[row, col].scatter(x, y, s=3, alpha=0.4)
                low = min(x.min(), y.min())
                high = max(x.max(), y.max())
                axes[row, col].plot([low, high], [low, high], "k--", lw=0.7)
                axes[row, col].set(
                    title=predictor + (" transformed" if suffix else " original"),
                    xlabel="Observed",
                    ylabel="OOF predicted",
                )
            v, m = dependence(g[["center_x", "center_y"]].to_numpy(), g.residual.to_numpy())
            residual_stats.append(dict(target_id=t, predictor=predictor, model_id="FM", **m))
            variograms.extend([dict(target_id=t, predictor=predictor, **q) for q in v])
        fig.suptitle(label)
        savefig(fig, r / f"phase2c/figures/{t}_fm_scatter")
    pd.DataFrame(residual_stats).to_csv(r / "phase2c/residuals/RESIDUAL_MORAN_I.csv", index=False)
    pd.DataFrame(variograms).to_csv(r / "phase2c/residuals/RESIDUAL_SEMIVARIOGRAM.csv", index=False)
    # Association with fixed dissertation validation and representation diagnostics.
    val = pd.read_csv(AUDIT / "evidence/checkpoint_selection_metrics.csv")
    ea = pd.read_csv(AUDIT / "MULTIMODEL_EMBEDDING_AUDIT.csv")
    joined = spatial.merge(val, on="model_id", validate="many_to_one").merge(
        ea, on="model_id", validate="many_to_one"
    )
    joined.to_csv(r / "phase2c/metrics/RETRIEVAL_DOWNSTREAM_ALIGNMENT.csv", index=False)
    cor = []
    for (t, p), g in joined.groupby(["target_id", "predictor"]):
        for x in [
            "validation_retrieval_loss",
            "mean_source_separation_margin",
            "effective_rank",
            "exact_duplicate_vectors_beyond_first",
        ]:
            cor.append(
                dict(
                    target_id=t,
                    predictor=p,
                    variable=x,
                    spearman=float(spearmanr(g[x], g.r2).statistic),
                    n_models=len(g),
                    interpretation="exploratory association among ten independently trained models, not generalization evidence",
                )
            )
    pd.DataFrame(cor).to_csv(r / "phase2c/metrics/MODEL_LEVEL_CORRELATIONS.csv", index=False)
    # Actual vector duplicates, target heterogeneity and errors, never removed.
    duplicates = []
    duplicate_rows = []
    target_table = pd.read_parquet(r / "phase2a/targets/scene_target.parquet")
    for m in model.itertuples():
        ids = pd.read_csv(m.scene_ids_path)
        x = np.load(m.embedding_path)
        _, grp, cnt = np.unique(x, axis=0, return_inverse=True, return_counts=True)
        mapdf = pd.DataFrame(dict(scene_id=ids.scene_id, duplicate_group=grp, group_size=cnt[grp]))
        mapdf = mapdf[mapdf.group_size > 1]
        mapdf["model_id"] = m.model_id
        duplicate_rows.append(mapdf)
        d = target_table.merge(mapdf, on="scene_id")
        d = d[d.eligible]
        for (t, gid), g in d.groupby(["target_id", "duplicate_group"]):
            duplicates.append(
                dict(
                    model_id=m.model_id,
                    target_id=t,
                    duplicate_group=gid,
                    eligible_scenes=len(g),
                    target_variance=g.value.var(ddof=0),
                    minimum=g.value.min(),
                    maximum=g.value.max(),
                )
            )
    parquet(r / "phase2c/qc/DUPLICATE_SCENES.parquet", pd.concat(duplicate_rows))
    pd.DataFrame(duplicates).to_csv(r / "phase2c/qc/DUPLICATE_TARGET_HETEROGENEITY.csv", index=False)
    # Balanced deterministic analogue examples: small/median/large absolute errors per target, FM and best model.
    neigh = pd.read_parquet(r / "phase2c/neighbors/KNN_NEIGHBOR_DIAGNOSTICS.parquet")
    cases = []
    for t in spatial.target_id.unique():
        best = (
            spatial[(spatial.target_id == t) & (spatial.predictor == "cosine_knn")]
            .sort_values(["r2", "model_id"], ascending=[False, True])
            .iloc[0]
            .model_id
        )
        for mid in sorted(set(["FM", best])):
            d = o[
                (o.target_id == t)
                & (o.model_id == mid)
                & (o.predictor == "cosine_knn")
                & (o.cv_scheme == "spatial")
            ].copy()
            d["absolute_error"] = abs(d.residual)
            d = d.sort_values(["absolute_error", "scene_id"])
            take = d.iloc[[0, len(d) // 2, len(d) - 1]].copy()
            take["case_class"] = ["smallest_error", "median_error", "largest_error"]
            cases.append(take)
    case = pd.concat(cases).merge(
        neigh, on=["scene_id", "target_id", "model_id", "cv_scheme", "outer_fold"], validate="one_to_one"
    )
    parquet(r / "phase2c/neighbors/GEOGRAPHIC_ANALOGY_CASES.parquet", case)
    # Main research tables.
    for pred, name in [("ridge", "A"), ("cosine_knn", "B")]:
        spatial[spatial.predictor == pred].pivot(
            index="model_id", columns="target_id", values="r2"
        ).reindex(index=order, columns=TARGETS).to_csv(r / f"phase2c/metrics/TABLE_{name}_SPATIAL_R2.csv")
    main = []
    for (t, p), g in spatial.groupby(["target_id", "predictor"]):
        best = g.sort_values(["r2", "model_id"], ascending=[False, True]).iloc[0]
        full = g[g.model_id == "FM"].iloc[0]
        main.append(
            dict(
                target_id=t,
                predictor=p,
                fm_r2=full.r2,
                fm_rmse=full.rmse,
                fm_mae=full.mae,
                best_model=best.model_id,
                best_r2=best.r2,
                scene_count=full.scene_count,
            )
        )
    pd.DataFrame(main).to_csv(r / "phase2c/metrics/TABLE_C_FM_AND_BEST.csv", index=False)
    comparison[comparison.model_id == "FM"].to_csv(
        r / "phase2c/metrics/TABLE_E_FM_RANDOM_SPATIAL.csv", index=False
    )
    blocked = pd.read_csv(r / "phase2b/qc/SPATIAL_CV_ACCEPTANCE.csv")
    blocked[blocked.status != "PASS"].to_csv(
        r / "phase2c/qc/FAILED_OR_BLOCKED_EXPERIMENTS.csv", index=False
    )
    return final_reports(pm, pd.DataFrame(main), delta, comparison, blocked, o)


def final_reports(pm, main, delta, comparison, accept, o):
    r = root()
    naccepted = int((accept.status == "PASS").sum())
    representation = pm[pm.model_id.isin(models().model_id)]
    count = len(representation)
    state = "COMPLETE WITH LIMITATIONS" if count == naccepted * 10 * 2 * 2 else "PARTIAL"
    spatial = representation[representation.cv_scheme == "spatial"]
    body = (
        "## Executive summary\n\n"
        + f"Ten frozen FINAL representations; {naccepted}/11 targets passed nested spatial CV. Completed {count} model–target–predictor–CV combinations ({count // 2} per CV scheme), plus mean/coordinate references. No representation or target was excluded because of low performance.\n\n"
        + markdown(accept[["target_id", "eligible_scene_count", "status"]])
        + "\n\n## Primary Spatial CV — FM and best model\n\n"
        + markdown(main)
        + "\n\n"
    )
    for pred in ["ridge", "cosine_knn"]:
        d = (
            spatial[spatial.predictor == pred]
            .pivot(index="model_id", columns="target_id", values="r2")
            .reindex(index=models().model_id, columns=TARGETS)
            .reset_index()
        )
        body += "## " + pred + " original-scale OOF R²\n\n" + markdown(d) + "\n\n"
    fmc = comparison[comparison.model_id == "FM"]
    body += (
        "## FM Random versus Spatial CV\n\n"
        + markdown(
            fmc[["target_id", "predictor", "r2_spatial", "r2_random", "delta_r2_random_minus_spatial"]]
        )
        + "\n\n"
    )
    d = delta[delta.cv_scheme == "spatial"]
    summary = (
        d.groupby(["contrast_id", "predictor"])
        .agg(
            mean_delta_r2=("delta_r2", "mean"),
            improved_targets=("delta_r2", lambda x: int((x > 0).sum())),
            compared_targets=("target_id", "count"),
        )
        .reset_index()
    )
    body += "## Architectural contrasts (B minus A)\n\n" + markdown(summary) + "\n\n"
    body += f"""## Interpretation grounded in the recorded results

The FM/best-model table above shows target-specific utility and whether FM leads each comparison. Positive pooled R² means improvement over a pooled constant reference, while Skill_mean separately compares the actual training-fold mean predictions. Negative R² is retained. Ridge tests globally accessible supervised linear relationships; cosine k-NN tests the predictive utility of the unchanged scene similarity. Their differences also depend on target distributions, regularization, neighbor availability and spatial heterogeneity, not merely presence/absence of information.

MC1–MC3 isolate contextualization as an architectural change, but independently trained seeds, parameter counts and selected epochs prevent causal attribution. MC4–MC5 change placement and fusion together. MC6 adds geographic modalities and fusion together. MC7–MC8 add scene-level raster encoding and vector–raster fusion; VM-all already contains entity-level LC/DEM background. RM and geographic/semantic comparisons alter multiple information components. FINAL models do not identify separate B/R/P/LC/DEM removal effects; legacy models were not introduced.

Random/spatial differences are observed rather than assumed. The paired table retains sign, and fold records expose reduced spatial training counts. Random overlap makes it a diagnostic, not primary evidence. Model-level retrieval/effective-rank correlations are exploratory with only ten models. Existing checkpoint selection was not changed. Exact duplicate embeddings were retained, with their target heterogeneity and prediction limitations recorded.

## Verification, resources and limits

Each eligible scene has one outer prediction per experiment; residual=observed−predicted. Pooled metrics are recomputed from original-scale OOF predictions rather than averaging folds. Transformed metrics, correlations, mean-reference skill, fold sample sizes and selected hyperparameters are separate. Direct inverse transformations are used without smearing or clipping; negative predictions are counted, nonfinite predictions fail the unit. The original-scale conditional mean is not generally recovered by inverse-transforming a transformed-target prediction.

All source dates, grid supports, variable units, coverage and unresolved overlaps are in Phase2A; CV support leakage and geometric exclusions are in Phase2B. Data are2024/2025/2026 and do not establish temporal forecasting. All encoders were pretrained within Seoul; this does not establish encoder transfer to an unseen city. Evaluation windows overlap one another, so residuals are not IID. Moran's I and semivariograms are exploratory; no naive individual-scene bootstrap or IID significance claim is used. Training/encoder uncertainty is not estimated by this single-run study.

[Resource measurements]({r / "resources"}), [logs including failed pilots]({r / "logs"}), [OOF predictions]({r / "phase2c/predictions/OOF_PREDICTIONS.parquet"}), [metrics]({r / "phase2c/metrics"}), [selected hyperparameters]({r / "phase2c/tuning/HYPERPARAMETER_SELECTION.csv"}), [ablation differences]({r / "phase2c/ablation/ABLATION_DIFFERENCES.csv"}), [main figures]({r / "phase2c/figures"}), [geographic analogy cases]({r / "phase2c/neighbors/GEOGRAPHIC_ANALOGY_CASES.parquet"}), [duplicate diagnostics]({r / "phase2c/qc"}), [residual diagnostics]({r / "phase2c/residuals"}).

## Thesis-defense summary

- **Tested:** fixed scene representations and the original cosine similarity against independent socioeconomic/environmental observations using shared nested buffered spatial CV.
- **Observed:** the actual target-specific FM, alternative-model and predictor results above, including low/negative values and random/spatial differences.
- **Can conclude:** whether these frozen representations support each accepted target under this within-Seoul prediction design; architectural differences are descriptive associations.
- **Cannot conclude:** causal component effects, separate source-removal effects, unseen-city pretraining transfer, temporal forecasting, or universal superiority of FM.
- **Future research:** improve coverage and overlap provenance, study independent cities/periods and multiple representation seeds, and validate analogy reliability on independent targets.

This is a preliminary supplementary evaluation, not an automatic addition to the dissertation's official results. The dissertation was not edited.
"""
    p = report("phase_2c", body, state)
    f = report("final", body, state)
    return receipt(
        "analysis",
        [p, f, r / "phase2c/metrics/POOLED_METRICS.csv", r / "phase2c/metrics/FOLD_METRICS.csv"],
        dict(status=state, accepted_targets=naccepted, completed_representation_combinations=count),
    )
