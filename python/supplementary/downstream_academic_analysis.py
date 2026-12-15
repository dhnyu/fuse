"""Read-only post hoc analysis of fixed OOF predictions; no fitting or inference."""

import os

for k in ["OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "BLIS_NUM_THREADS"]:
    os.environ[k] = "1"
from supplementary.downstream_common import *
from scipy.stats import spearmanr, pearsonr
import re, shutil

A = root() / "academic_report"
DISS = Path("/members/dhnyu/dhnyu-masters-dissertation/template")
STUDY = DATA / "experiments/ablation10_20261119"
ORDER = [
    "FM",
    "fm_semantic_context",
    "RM",
    "VM-all",
    "VM-all-context",
    "vm_all_semantic_context",
    "VM-geographic",
    "VM-geographic-context",
    "VM-semantic",
    "VM-semantic-context",
]
SHORT = [
    "Pop.",
    "Households",
    "Housing",
    "Estab.",
    "Workers",
    "WD day",
    "WD night",
    "WE day",
    "WE night",
    "Land value",
    "LST",
]
FAMILY = {
    t: (
        "Residential"
        if i < 3
        else "Economic activity"
        if i < 5
        else "Human activity"
        if i < 9
        else "Land value"
        if i == 9
        else "Environment"
    )
    for i, t in enumerate(TARGETS)
}
PINS = {}


def pin(p):
    p = Path(p)
    PINS[str(p)] = sha(p)
    return p


def readcsv(p, **kw):
    return pd.read_csv(pin(p), **kw)


def readpq(p, **kw):
    return pd.read_parquet(pin(p), **kw)


def save(d, name):
    d.to_csv(A / "tables" / f"{name}.csv", index=False)
    return d


def run():
    # Original metadata snapshot includes all pre-existing Phase2 files, excluding new report subtree.
    original = [p for p in root().rglob("*") if p.is_file() and A not in p.parents]
    write_json(
        A / "manifest/ORIGINAL_FILE_METADATA.json",
        {str(p): [p.stat().st_size, p.stat().st_mtime_ns] for p in original},
    )
    write_json(
        A / "manifest/DISSERTATION_HASHES.json",
        {str(p): sha(p) for p in DISS.rglob("*") if p.is_file() and p.suffix in [".typ", ".bib", ".csl"]},
    )
    sourcefiles = (
        list(DISS.glob("sections/**/*.typ"))
        + list(DISS.glob("materials/tables/*model*.typ"))
        + list(REPO.glob("reports/20261130_*downstream*.md"))
    )
    rows = []
    for p in sourcefiles:
        text = p.read_text()
        pin(p)
        rows.append(
            dict(
                path=str(p),
                characters=len(text),
                headings="; ".join(re.findall(r"^(?:=+|#+)\s+(.+)$", text, re.M)),
            )
        )
    save(pd.DataFrame(rows), "READ_SOURCE_INVENTORY")
    ms = readcsv(root() / "manifest/models.csv").set_index("model_id").loc[ORDER].reset_index()
    labels = ms.set_index("model_id").display_name.to_dict()
    o = readpq(root() / "phase2c/predictions/OOF_PREDICTIONS.parquet")
    targets = readpq(root() / "phase2a/targets/scene_target.parquet")
    ss = readcsv(root() / "manifest/scenes.csv")
    old = readcsv(root() / "phase2c/metrics/POOLED_METRICS.csv")
    key = ["target_id", "model_id", "predictor", "cv_scheme"]
    assert len(o) == 1630772 and not o.duplicated(key + ["scene_id"]).any()
    mean = o[o.predictor == "training_mean"][["scene_id", "target_id", "cv_scheme", "predicted"]].rename(
        columns={"predicted": "reference_predicted"}
    )
    o = o.merge(mean, on=["scene_id", "target_id", "cv_scheme"], validate="many_to_one")
    recomputed = []
    folds = []
    tail = []
    eligible = targets[targets.eligible].groupby("target_id").scene_id.agg(set).to_dict()
    for scheme in ["spatial", "random"]:
        assignments = readpq(root() / f"phase2b/folds/OUTER_{scheme.upper()}_FOLDS.parquet")
        assignments = assignments[assignments.role == "test"][["target_id", "scene_id", "outer_fold"]]
        v = o[o.cv_scheme == scheme].merge(
            assignments, on=["scene_id", "target_id"], validate="many_to_one"
        )
        assert (v.outer_fold_x == v.outer_fold_y).all()
    for k, g in o.groupby(key, sort=False):
        assert set(g.scene_id) == eligible[k[0]] and np.isfinite(g.predicted).all()
        assert np.array_equal(g.residual, g.observed - g.predicted)
        y = g.observed.to_numpy()
        p = g.predicted.to_numpy()
        e = y - p
        sse = np.sum(e * e)
        sst = np.sum((y - y.mean()) ** 2)
        ref = np.sum((y - g.reference_predicted.to_numpy()) ** 2)
        row = dict(zip(key, k))
        row.update(
            scene_count=len(y),
            r2=1 - sse / sst,
            rmse=np.sqrt(np.mean(e * e)),
            mae=np.mean(abs(e)),
            skill_mean=1 - sse / ref,
            negative_prediction_count=int((p < 0).sum()),
        )
        ut = g.observed_transformed.to_numpy()
        pt = g.predicted_transformed.to_numpy()
        er = ut - pt
        row.update(
            transformed_r2=1 - np.sum(er**2) / np.sum((ut - ut.mean()) ** 2),
            transformed_rmse=np.sqrt(np.mean(er**2)),
            transformed_mae=np.mean(abs(er)),
        )
        recomputed.append(row)
        for f, q in g.groupby("outer_fold"):
            yy = q.observed.to_numpy()
            pp = q.predicted.to_numpy()
            den = np.sum((yy - yy.mean()) ** 2)
            folds.append(
                dict(
                    zip(key, k),
                    outer_fold=f,
                    n=len(q),
                    training_count=q.training_sample_count.iloc[0],
                    r2=1 - np.sum((yy - pp) ** 2) / den if den else np.nan,
                    rmse=np.sqrt(np.mean((yy - pp) ** 2)),
                    mae=np.mean(abs(yy - pp)),
                )
            )
        high = y >= np.quantile(y, 0.9)
        tail.append(
            dict(
                zip(key, k),
                top_decile_count=int(high.sum()),
                top_decile_mean_observed=np.mean(y[high]),
                top_decile_mean_predicted=np.mean(p[high]),
                top_decile_mean_residual=np.mean(e[high]),
                top_decile_underprediction_fraction=np.mean(e[high] > 0),
            )
        )
    m = save(pd.DataFrame(recomputed), "VERIFIED_POOLED_METRICS")
    save(pd.DataFrame(folds), "APPENDIX_FOLD_METRICS")
    save(pd.DataFrame(tail), "TAIL_RESIDUAL_DIAGNOSTICS")
    check = m.merge(old, on=key, suffixes=("_new", "_old"), validate="one_to_one")
    rec = []
    for metric in [
        "r2",
        "rmse",
        "mae",
        "skill_mean",
        "transformed_r2",
        "transformed_rmse",
        "transformed_mae",
    ]:
        delta = abs(check[metric + "_new"] - check[metric + "_old"])
        tol = 1e-10 * np.maximum(1, abs(check[metric + "_old"]))
        assert (delta <= tol).all()
        rec.extend(
            [
                dict(
                    **{c: row[c] for c in key},
                    metric=metric,
                    recomputed=row[metric + "_new"],
                    recorded=row[metric + "_old"],
                    absolute_difference=abs(row[metric + "_new"] - row[metric + "_old"]),
                    pass_check=True,
                )
                for row in check.to_dict("records")
            ]
        )
    pd.DataFrame(rec).to_csv(A / "validation/METRIC_RECONCILIATION.csv", index=False)
    s = m[(m.cv_scheme == "spatial") & m.model_id.isin(ORDER)].copy()
    s["rank"] = s.groupby(["target_id", "predictor"]).r2.rank(ascending=False, method="min")
    for predictor, num in [("ridge", 5), ("cosine_knn", 6)]:
        mat = (
            s[s.predictor == predictor]
            .pivot(index="model_id", columns="target_id", values="r2")
            .reindex(index=ORDER, columns=TARGETS)
        )
        mat.index = mat.index.map(labels)
        mat.reset_index().to_csv(A / "tables" / f"Table_{num}_spatial_r2.csv", index=False)
        for metric in ["rmse", "mae"]:
            mat = (
                s[s.predictor == predictor]
                .pivot(index="model_id", columns="target_id", values=metric)
                .reindex(index=ORDER, columns=TARGETS)
            )
            mat.index = mat.index.map(labels)
            mat.reset_index().to_csv(A / "tables" / f"APPENDIX_{predictor}_{metric}.csv", index=False)
    summary = []
    references = []
    best = []
    for (model, pred), g in s.groupby(["model_id", "predictor"], sort=False):
        f = s[(s.model_id == "FM") & (s.predictor == pred)].set_index("target_id")
        ref = m[(m.cv_scheme == "spatial") & (m.predictor == "training_mean")].set_index("target_id")
        coord = m[(m.cv_scheme == "spatial") & (m.predictor == "coordinate_ridge")].set_index("target_id")
        gg = g.set_index("target_id")
        summary.append(
            dict(
                model_id=model,
                model=labels[model],
                predictor=pred,
                mean_r2=g.r2.mean(),
                median_r2=g.r2.median(),
                mean_rank=g["rank"].mean(),
                median_rank=g["rank"].median(),
                best_targets=int((g["rank"] == 1).sum()),
                top_three=int((g["rank"] <= 3).sum()),
                positive_r2=int((g.r2 > 0).sum()),
                mean_difference_from_FM=(gg.r2 - f.r2).mean(),
                mean_difference_from_mean=(gg.r2 - ref.r2).mean(),
                mean_difference_from_coordinate=(gg.r2 - coord.r2).mean(),
                mean_skill_mean=g.skill_mean.mean(),
            )
        )
    for t in TARGETS:
        q = m[(m.target_id == t) & (m.cv_scheme == "spatial")]
        get = lambda model, pred: float(q[(q.model_id == model) & (q.predictor == pred)].r2.iloc[0])
        references.append(
            dict(
                target_id=t,
                target=LABELS[TARGETS.index(t)],
                training_mean=get("training_mean", "training_mean"),
                coordinate_ridge=get("coordinate_reference", "coordinate_ridge"),
                FM_Ridge=get("FM", "ridge"),
                FM_kNN=get("FM", "cosine_knn"),
            )
        )
        for pred in ["ridge", "cosine_knn"]:
            q = s[(s.target_id == t) & (s.predictor == pred)]
            b = q.loc[q.r2.idxmax()]
            f = q[q.model_id == "FM"].iloc[0]
            best.append(
                dict(
                    target_id=t,
                    predictor=pred,
                    best_model=labels[b.model_id],
                    best_r2=b.r2,
                    FM_r2=f.r2,
                    FM_rank=f["rank"],
                    difference_from_FM=b.r2 - f.r2,
                )
            )
    save(pd.DataFrame(summary), "Table_9_overall_summaries")
    save(pd.DataFrame(references), "Table_7_references")
    save(pd.DataFrame(best), "Table_8_best_models")
    save(s, "SPATIAL_MODEL_RANKINGS")
    reg = readcsv(AUDIT / "ABLATION_COMPARISON_REGISTRY.csv")
    reg = reg[reg.contrast_id.str.match("MC[1-8]")]
    deltas = []
    for c in reg.itertuples():
        aa = s[s.model_id == c.reference_model]
        bb = s[s.model_id == c.comparison_model]
        pair = aa.merge(bb, on=["target_id", "predictor"], validate="one_to_one", suffixes=("_A", "_B"))
        for z in pair.itertuples():
            deltas.append(
                dict(
                    contrast=c.contrast_id,
                    reference=c.reference_model,
                    comparison=c.comparison_model,
                    target_id=z.target_id,
                    predictor=z.predictor,
                    delta_r2=z.r2_B - z.r2_A,
                    delta_rmse=z.rmse_B - z.rmse_A,
                    delta_mae=z.mae_B - z.mae_A,
                )
            )
    d = save(pd.DataFrame(deltas), "ABLATION_RECALCULATED")
    ab = (
        d.groupby(["contrast", "reference", "comparison", "predictor"], sort=False)
        .agg(
            mean_delta_r2=("delta_r2", "mean"),
            median_delta_r2=("delta_r2", "median"),
            improved_targets=("delta_r2", lambda x: int((x > 0).sum())),
            min_delta=("delta_r2", "min"),
            max_delta=("delta_r2", "max"),
        )
        .reset_index()
    )
    save(ab, "Table_10_ablation_summary")
    sp = m[m.cv_scheme == "spatial"]
    ra = m[m.cv_scheme == "random"]
    diff = ra.merge(
        sp,
        on=["target_id", "model_id", "predictor"],
        suffixes=("_random", "_spatial"),
        validate="one_to_one",
    )
    diff["delta_r2"] = diff.r2_random - diff.r2_spatial
    diff["delta_rmse"] = diff.rmse_spatial - diff.rmse_random
    save(diff, "RANDOM_SPATIAL_ALL")
    save(
        diff[diff.model_id == "FM"][
            ["target_id", "predictor", "r2_random", "r2_spatial", "delta_r2", "delta_rmse"]
        ],
        "Table_11_FM_cv",
    )
    save(
        diff.groupby(["model_id", "predictor"])
        .agg(mean_reduction=("delta_r2", "mean"), median_reduction=("delta_r2", "median"))
        .reset_index(),
        "CV_REDUCTION_SUMMARY",
    )
    cov = []
    # Existing descriptors, only for diagnostic selection comparisons.
    descriptor_path = (
        DATA
        / "analysis_data/reduced/s11_representation/df3b397b64b6aeebde547b2e/descriptor_acceptance/accepted/descriptors.parquet"
    )
    desc = readpq(descriptor_path) if descriptor_path.exists() else None
    for t in TARGETS:
        q = targets[targets.target_id == t].merge(ss, on="scene_id", validate="one_to_one")
        e = q.eligible
        row = dict(
            target_id=t,
            target=LABELS[TARGETS.index(t)],
            eligible=int(e.sum()),
            proportion=e.mean(),
            coverage_median=q.spatial_coverage_eligible_domain.median(),
            eligible_coverage_median=q.loc[e, "spatial_coverage_eligible_domain"].median(),
            temporal_coverage_median=q.temporal_coverage.median(),
        )
        cov.append(row)
    save(pd.DataFrame(cov), "Table_3_coverage")
    save(
        targets.groupby(["target_id", "missing_reason"], dropna=False).size().reset_index(name="scenes"),
        "APPENDIX_MISSINGNESS",
    )
    selection = []
    if desc is not None:
        for t in TARGETS:
            q = targets[targets.target_id == t][["scene_id", "eligible"]].merge(
                desc, on="scene_id", validate="one_to_one"
            )
            for col in ["building_coverage", "poi_density", "road_density", "mean_elevation"]:
                if col in q:
                    for e, v in q.groupby("eligible")[col]:
                        selection.append(
                            dict(
                                target_id=t,
                                eligible=e,
                                descriptor=col,
                                n=v.notna().sum(),
                                median=v.median(),
                                mean=v.mean(),
                            )
                        )
    save(pd.DataFrame(selection), "ELIGIBILITY_DESCRIPTOR_COMPARISON")
    hyper = readcsv(root() / "phase2c/tuning/HYPERPARAMETER_SELECTION.csv")
    hyp = hyper.copy()
    hyp["alpha"] = pd.to_numeric(
        hyp.selected_hyperparameter_id.str.extract(r"alpha_(.+)")[0], errors="coerce"
    )
    hyp["k"] = pd.to_numeric(hyp.selected_hyperparameter_id.str.extract(r"^k(\d+)")[0], errors="coerce")
    hyp["weighting"] = hyp.selected_hyperparameter_id.str.extract(r"^k\d+_(uniform|exponential)")[0]
    hyp["tau"] = pd.to_numeric(
        hyp.selected_hyperparameter_id.str.extract(r"_tau([\d.]+)")[0], errors="coerce"
    )
    save(hyp, "APPENDIX_HYPERPARAMETERS")
    save(
        hyp.groupby(["cv_scheme", "model_id", "predictor", "selected_hyperparameter_id"])
        .size()
        .reset_index(name="outer_folds"),
        "HYPERPARAMETER_COUNTS",
    )
    # Neighbour descriptions and case selection use existing eligible neighbor lists only.
    neighbors = readpq(root() / "phase2c/neighbors/KNN_NEIGHBOR_DIAGNOSTICS.parquet")
    n = neighbors[neighbors.cv_scheme == "spatial"].merge(
        o[o.cv_scheme.eq("spatial") & o.predictor.eq("cosine_knn")][
            ["scene_id", "target_id", "model_id", "observed", "predicted", "residual"]
        ],
        on=["scene_id", "target_id", "model_id"],
        validate="one_to_one",
    )
    n["absolute_error"] = abs(n.residual)
    nr = []
    for (model, t), q in n.groupby(["model_id", "target_id"]):
        row = dict(
            model_id=model,
            target_id=t,
            scenes=len(q),
            mean_neighbor_distance_m=q.mean_distance.mean(),
            median_query_mean_distance_m=q.mean_distance.median(),
            mean_nonlocal_fraction=q.nonlocal_2km_fraction.mean(),
            neighbor_weighted_nonlocal_fraction=np.average(q.nonlocal_2km_fraction, weights=q.k),
            mean_similarity=q.mean_cosine.mean(),
            median_effective_neighbors=q.effective_neighbor_count.median(),
            cutoff_tie_fraction=q.cutoff_tie.mean(),
        )
        for c in ["mean_distance", "mean_cosine", "neighbor_target_sd"]:
            row["rho_error_" + c] = spearmanr(q[c], q.absolute_error).statistic
        nr.append(row)
    save(pd.DataFrame(nr), "ANALOGY_SUMMARY")
    cases = []
    for t, kind in [
        ("workers", "accurate_distant"),
        ("households", "accurate_nearby"),
        ("official_land_value", "inaccurate_high_similarity"),
        ("ecostress_lst", "inaccurate_heterogeneous"),
    ]:
        q = n[(n.model_id == "FM") & (n.target_id == t)].copy()
        q = q.sort_values("scene_id")
        if kind == "accurate_distant":
            q = q[q.mean_distance >= q.mean_distance.quantile(0.75)].sort_values(
                ["absolute_error", "scene_id"]
            )
        elif kind == "accurate_nearby":
            q = q[q.mean_distance <= q.mean_distance.quantile(0.25)].sort_values(
                ["absolute_error", "scene_id"]
            )
        elif kind == "inaccurate_high_similarity":
            q = q[q.mean_cosine >= q.mean_cosine.quantile(0.75)].sort_values(
                ["absolute_error", "scene_id"], ascending=[False, True]
            )
        else:
            q = q[q.neighbor_target_sd >= q.neighbor_target_sd.quantile(0.75)].sort_values(
                ["absolute_error", "scene_id"], ascending=[False, True]
            )
        row = q.iloc[0].to_dict()
        row["case_type"] = kind
        cases.append(row)
    parquet(A / "derived_analysis/SELECTED_ANALOGY_CASES.parquet", pd.DataFrame(cases))
    save(
        pd.DataFrame(cases).drop(
            columns=["neighbor_scene_ids", "neighbor_similarities", "neighbor_weights", "neighbor_observed"]
        ),
        "ANALOGY_CASE_SELECTION",
    )
    dup = readpq(root() / "phase2c/qc/DUPLICATE_SCENES.parquet")
    ds = []
    distinguish = []
    embed = {}
    for model in ORDER:
        z = ms.set_index("model_id").loc[model]
        arr = np.load(pin(z.embedding_path), allow_pickle=False)
        sceneids = readcsv(z.scene_ids_path).scene_id
        embed[model] = (pd.Index(sceneids), arr)
    for model in ORDER:
        ids, arr = embed[model]
        u, inv, cnt = np.unique(arr, axis=0, return_inverse=True, return_counts=True)
        di = set(ids[cnt[inv] > 1])
        ds.append(
            dict(
                model_id=model,
                duplicate_scenes=len(di),
                duplicate_vectors_beyond_first=int(np.sum(cnt - 1)),
                largest_group=int(cnt.max()),
                groups=int((cnt > 1).sum()),
            )
        )
        for group in np.flatnonzero(cnt > 1):
            scenes = ids[inv == group]
            record = dict(model_id=model, group=int(group), size=len(scenes))
            for comp in ["FM", "RM"]:
                ci, cx = embed[comp]
                record[comp + "_distinct_vectors"] = len(np.unique(cx[ci.get_indexer(scenes)], axis=0))
            if desc is not None:
                dd = desc.set_index("scene_id").reindex(scenes)
                for c in ["building_coverage", "road_density", "poi_density"]:
                    if c in dd:
                        record[c + "_zero_scenes"] = int((dd[c] == 0).sum())
            distinguish.append(record)
        for (t, pred), q in o[(o.model_id == model) & (o.cv_scheme == "spatial")].groupby(
            ["target_id", "predictor"]
        ):
            for flag, v in q.groupby(q.scene_id.isin(di)):
                # Counts and conditional MAE; no IID hypothesis test.
                ds.append(
                    dict(
                        model_id=model,
                        target_id=t,
                        predictor=pred,
                        duplicate_subset=flag,
                        n=len(v),
                        mae=abs(v.residual).mean(),
                    )
                )
    save(pd.DataFrame(ds), "DUPLICATE_ERROR_DIAGNOSTICS")
    save(pd.DataFrame(distinguish), "DUPLICATE_GROUP_RASTER_DISTINCTION")
    # Model-level retrieval identity is checked, not inferred from display aliases.
    validation = readcsv(STUDY / "validation_summary.csv")
    validation = validation.rename(columns={"model": "model_id"})
    embaudit = readcsv(AUDIT / "MULTIMODEL_EMBEDDING_AUDIT.csv")
    for z in validation.itertuples():
        assert z.checkpoint_sha256 == ms.set_index("model_id").loc[z.model_id, "checkpoint_sha256"]
    qdir = STUDY / "dissertation_section_4_4/descriptor_comparison_v2/20261122_231401"
    qsummary = readcsv(qdir / "tables/descriptor_Q_summary.csv")
    save(qsummary, "RETRIEVAL_Q_SOURCE")
    write_json(A / "derived_analysis/q_schema.json", dict(columns=qsummary.columns.tolist()))
    modelstats = validation.merge(embaudit, on="model_id", suffixes=("", "_audit"), validate="one_to_one")
    save(modelstats, "MODEL_RETRIEVAL_STATISTICS")
    correlations = []
    for pred in ["ridge", "cosine_knn"]:
        avg = s[s.predictor == pred].groupby("model_id").r2.mean()
        joined = modelstats.set_index("model_id").join(avg.rename("mean_r2"))
        for c in [
            "validation_retrieval_loss",
            "mean_source_separation_margin",
            "MRR",
            "HIT@1",
            "effective_rank",
            "exact_duplicate_vectors_beyond_first",
        ]:
            if c in joined:
                correlations.append(
                    dict(
                        predictor=pred,
                        metric=c,
                        n=len(joined),
                        pearson=pearsonr(joined[c], joined.mean_r2).statistic,
                        spearman=spearmanr(joined[c], joined.mean_r2).statistic,
                    )
                )
    save(pd.DataFrame(correlations), "RETRIEVAL_PREDICTION_CORRELATIONS")
    # Model architecture table follows authoritative matrix, not naming heuristics.
    config = readcsv(AUDIT / "MODEL_CONFIGURATION_MATRIX.csv").set_index("model_id").loc[ORDER]
    c = config[
        [
            "display_name",
            "relative_position",
            "geometry_encoding",
            "semantic_encoding",
            "entity_background",
            "contextualization",
            "raster_branch",
            "embedding_dimension",
        ]
    ].reset_index(drop=True)
    save(c, "Table_1_configurations")
    for p in [
        root() / "contracts/TARGET_CONTRACTS.yaml",
        root() / "contracts/PREDICTION_CONTRACT.json",
        root() / "phase2b/CV_MANIFEST.json",
        root() / "phase2b/qc/SOURCE_SUPPORT_LEAKAGE_AUDIT.csv",
        root() / "phase2b/qc/FOLD_SAMPLE_SIZE_SUMMARY.csv",
        root() / "phase2c/residuals/RESIDUAL_MORAN_I.csv",
        root() / "phase2c/residuals/RESIDUAL_SEMIVARIOGRAM.csv",
    ]:
        pin(p)
    write_json(A / "manifest/INPUT_HASHES.json", PINS)
    write_json(
        A / "validation/NUMERICAL_VALIDATION.json",
        dict(
            status="PASS",
            rows=len(o),
            groups=len(m),
            reconciled_metric_values=len(rec),
            max_metric_difference=float(max(x["absolute_difference"] for x in rec)),
            one_oof_per_scene=True,
            identical_target_population=True,
            identical_saved_fold_assignments=True,
            paired_ablations=True,
            no_fitting=True,
        ),
    )
    print("ACADEMIC ANALYSIS COMPLETE", flush=True)


if __name__ == "__main__":
    run()
