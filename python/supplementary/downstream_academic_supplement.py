from supplementary.downstream_academic_figures import *
from scipy.spatial.distance import pdist


def run():
    ss = scene()
    m = pd.read_csv(A / "tables/VERIFIED_POOLED_METRICS.csv")
    ms = models().set_index("model_id").loc[ORDER]
    s = m[(m.cv_scheme == "spatial") & m.model_id.isin(ORDER)]
    o = pd.read_parquet(root() / "phase2c/predictions/OOF_PREDICTIONS.parquet")
    target = pd.read_parquet(root() / "phase2a/targets/scene_target.parquet")
    # Descriptive acquisition support, original timestamps retained without timezone inference.
    rows = []
    for p in sorted((root() / "phase2a/coverage/lst_acquisitions").glob("*.parquet")):
        q = pd.read_parquet(p)
        rows.append(
            dict(
                acquisition=p.stem,
                month=int(p.stem[4:6]),
                hour_label=int(p.stem[9:11]),
                accepted_scenes=int(q.accepted.sum()),
                mean_spatial_coverage=q.spatial_coverage.mean(),
            )
        )
    save(pd.DataFrame(rows), "LST_ACQUISITION_COVERAGE")
    config = yaml.safe_load((root() / "contracts/TARGET_CONTRACTS.yaml").read_text())["contracts"]
    rows = []
    units = (
        ["Persons", "Households", "Housing units", "Establishments", "Persons"]
        + ["Mean hourly persons"] * 4
        + ["KRW/m²", "Kelvin"]
    )
    for i, t in enumerate(TARGETS):
        rows.append(
            dict(
                family="SGIS"
                if i < 5
                else "Living population"
                if i < 9
                else "Official land value"
                if i == 9
                else "ECOSTRESS",
                target=LABELS[i],
                period="2024" if i < 5 else "2026" if i == 9 else "2025",
                support="100 m cells"
                if i < 5
                else "250 m cells × hours"
                if i < 9
                else "Parcels"
                if i == 9
                else "Native 70 m pixels",
                unit=units[i],
                aggregation="Area-fraction sum"
                if i < 5
                else "Area-fraction sum; mean hours"
                if i < 9
                else "Valid-price area mean"
                if i == 9
                else "Area mean; acquisition mean",
                eligible=int(target[target.target_id == t].eligible.sum()),
            )
        )
    save(pd.DataFrame(rows), "Table_2_datasets")
    cv = [
        ("Primary CV", "4 km blocks; 5 outer × 5 inner folds"),
        ("Buffer", "500 m minimum observation-window gap"),
        ("Source support", "No common observed support; temporal base-cell superset"),
        ("Diagnostic CV", "Random 5 outer × 5 inner folds; no buffer"),
        ("Seed", "20261130; master assignment shared by all models"),
        ("Predictor input", "Frozen normalized 256-D embeddings only"),
        ("Ridge preprocessing", "Training-only mean and population SD; zero SD → 1"),
        ("Ridge alpha", "10^−6 to 10^6, powers of ten; intercept unpenalized"),
        ("k-NN k", "1, 3, 5, 10, 20, 30, 50, 100"),
        ("k-NN weights", "Uniform or exponential; τ = .025, .05, .1, .2, .5"),
        ("Tuning objective", "Pooled original-scale inner-validation RMSE"),
        ("Exact ties", "Ridge: larger alpha; kNN: uniform, larger k, larger tau"),
        ("Similarity ties", "Ascending canonical scene_id"),
        ("Transforms", "Counts/activity: log1p; land value: log; LST: identity"),
        ("Inverse prediction", "Direct inverse; no clipping or smearing correction"),
    ]
    save(pd.DataFrame(cv, columns=["Item", "Configuration"]), "Table_4_protocol")
    counts = pd.read_csv(root() / "phase2b/qc/FOLD_SAMPLE_SIZE_SUMMARY.csv")
    save(
        counts[counts.inner_fold == -1]
        .groupby(["target_id", "cv_scheme"])
        .agg(
            train_min=("training_count", "min"),
            train_mean=("training_count", "mean"),
            train_max=("training_count", "max"),
            test_min=("validation_count", "min"),
            test_max=("validation_count", "max"),
        )
        .reset_index(),
        "FOLD_SIZE_COMPARISON",
    )
    leakage = pd.read_csv(root() / "phase2b/qc/SOURCE_SUPPORT_LEAKAGE_AUDIT.csv")
    save(
        leakage[leakage.inner_fold == -1]
        .groupby(["target_id", "cv_scheme"])[
            ["positive_area_overlap_pairs", "shared_source_support", "window_gap_violation_pairs"]
        ]
        .agg(["min", "mean", "max"])
        .reset_index(),
        "APPENDIX_LEAKAGE_COUNTS",
    )
    # Linear CKA describes existing feature spaces; no new scene encoder evaluation.
    mats = {}
    norms = {}
    pairs = []
    for id in ORDER:
        row = ms.loc[id]
        ids = pd.read_csv(row.scene_ids_path).scene_id
        x = np.load(row.embedding_path)[pd.Index(ids).get_indexer(ss.scene_id)].astype(float)
        x -= x.mean(0)
        mats[id] = x
        norms[id] = np.sum((x.T @ x) ** 2)
    for a in ORDER:
        for b in ORDER:
            if ORDER.index(b) < ORDER.index(a):
                continue
            val = np.sum((mats[a].T @ mats[b]) ** 2) / np.sqrt(norms[a] * norms[b])
            pairs.append(dict(model_A=a, model_B=b, linear_CKA=val))
    save(pd.DataFrame(pairs), "REPRESENTATION_LINEAR_CKA")
    # Relate similarity of spaces to fixed prediction agreement, not model accuracy.
    retrieval = pd.read_csv(STUDY / "analysis/nonlocal_agreement_top10.csv", index_col=0)
    save(retrieval.reset_index(), "RETRIEVAL_AGREEMENT_SOURCE")
    for pred in ["ridge", "cosine_knn"]:
        q = o[(o.cv_scheme == "spatial") & o.predictor.eq(pred) & o.model_id.isin(ORDER)].pivot(
            index=["target_id", "scene_id"], columns="model_id", values="predicted"
        )
        rows = []
        for a in ORDER:
            for b in ORDER:
                if ORDER.index(b) < ORDER.index(a):
                    continue
                co = [v[a].corr(v[b]) for t, v in q.groupby(level=0)]
                rows.append(dict(model_A=a, model_B=b, mean_prediction_correlation=np.mean(co)))
        save(pd.DataFrame(rows), f"PREDICTION_AGREEMENT_{pred}")
    # Existing effective-rank and Q correlations, sensitivity excluding geographic-only configurations.
    j = pd.read_csv(A / "tables/RETRIEVAL_PREDICTION_JOINED.csv").set_index("model_id")
    small = j.drop(index=["VM-geographic", "VM-geographic-context"])
    save(
        pd.DataFrame(
            [
                dict(
                    predictor=p,
                    n=8,
                    pearson=pearsonr(small.mean_descriptor_median_Q, small[p]).statistic,
                    spearman=spearmanr(small.mean_descriptor_median_Q, small[p]).statistic,
                )
                for p in ["ridge", "cosine_knn"]
            ]
        ),
        "ALIGNMENT_EIGHT_MODEL_SENSITIVITY",
    )
    # Compact report evidence values derived from the verified tables.
    hyp = pd.read_csv(A / "tables/APPENDIX_HYPERPARAMETERS.csv")
    delta = pd.read_csv(A / "tables/ABLATION_RECALCULATED.csv")
    summary = pd.read_csv(A / "tables/Table_9_overall_summaries.csv")
    red = pd.read_csv(A / "tables/CV_REDUCTION_SUMMARY.csv")
    neighbors = pd.read_csv(A / "tables/ANALOGY_SUMMARY.csv")
    res = pd.read_csv(root() / "phase2c/residuals/RESIDUAL_MORAN_I.csv")
    write_json(
        A / "derived_analysis/REPORT_FACTS.json",
        dict(
            mean_FM_Ridge=float(
                summary[(summary.model_id == "FM") & summary.predictor.eq("ridge")].mean_r2.iloc[0]
            ),
            mean_FM_kNN=float(
                summary[(summary.model_id == "FM") & summary.predictor.eq("cosine_knn")].mean_r2.iloc[0]
            ),
            FM_knn_wins_over_ridge=int(
                (
                    s[s.model_id == "FM"]
                    .pivot(index="target_id", columns="predictor", values="r2")
                    .eval("cosine_knn > ridge")
                ).sum()
            ),
            negative_spatial_R2=int((s.r2 < 0).sum()),
            FM_Moran_range=[res.moran_i.min(), res.moran_i.max()],
            FM_distance_range_km=[
                neighbors[neighbors.model_id == "FM"].mean_neighbor_distance_m.min() / 1000,
                neighbors[neighbors.model_id == "FM"].mean_neighbor_distance_m.max() / 1000,
            ],
            FM_nonlocal_range=[
                neighbors[neighbors.model_id == "FM"].mean_nonlocal_fraction.min(),
                neighbors[neighbors.model_id == "FM"].mean_nonlocal_fraction.max(),
            ],
            all_predictions_negative=int(m.negative_prediction_count.sum()),
        ),
    )
    print("SUPPLEMENT COMPLETE")


if __name__ == "__main__":
    run()
