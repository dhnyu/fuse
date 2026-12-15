"""Publication figures and additional descriptive diagnostics; existing outputs only."""

from supplementary.downstream_academic_analysis import *
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import TwoSlopeNorm
from matplotlib.patches import FancyBboxPatch, Rectangle
from PIL import Image
import io, importlib.util, subprocess

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "savefig.dpi": 300,
        "pdf.fonttype": 42,
    }
)
FIGS = []


def figure(fig, num, name, caption, supplementary=False):
    folder = A / "figures" / ("supplementary" if supplementary else "main")
    stem = f"{num:02d}_{name}"
    fig.savefig(folder / (stem + ".png"), dpi=300, bbox_inches="tight", facecolor="white")
    fig.savefig(folder / (stem + ".pdf"), bbox_inches="tight", facecolor="white")
    plt.close(fig)
    FIGS.append(
        dict(
            number=num,
            name=name,
            png=str(folder / (stem + ".png")),
            pdf=str(folder / (stem + ".pdf")),
            caption=caption,
            supplementary=supplementary,
        )
    )


def points(ax, xy, c=None, **kw):
    sc = ax.scatter(xy[:, 0] / 1000, xy[:, 1] / 1000, c=c, s=2, linewidths=0, rasterized=True, **kw)
    ax.set_aspect("equal")
    ax.set_xlabel("Easting (km)")
    ax.set_ylabel("Northing (km)")
    return sc


def run():
    ms = models().set_index("model_id").loc[ORDER]
    labels = ms.display_name.to_dict()
    ss = scene()
    xy = ss[["center_x", "center_y"]].to_numpy()
    target = pd.read_parquet(root() / "phase2a/targets/scene_target.parquet")
    m = pd.read_csv(A / "tables/VERIFIED_POOLED_METRICS.csv")
    s = m[m.cv_scheme.eq("spatial") & m.model_id.isin(ORDER)]
    o = pd.read_parquet(root() / "phase2c/predictions/OOF_PREDICTIONS.parquet")
    fm = o[o.model_id.eq("FM") & o.cv_scheme.eq("spatial")]
    fig, ax = plt.subplots(figsize=(10, 4.2))
    ax.axis("off")
    boxes = [
        (
            0.02,
            0.63,
            0.28,
            0.27,
            "Existing scene encoders\n10 configurations · 9,000 scenes\nFrozen 256-D normalized embeddings",
        ),
        (
            0.02,
            0.08,
            0.28,
            0.30,
            "External observations\nSGIS · living population\nLand value · ECOSTRESS\nFixed target eligibility",
        ),
        (
            0.38,
            0.32,
            0.24,
            0.40,
            "Scene-ID alignment\nTarget-specific population\n\nNested 5 × 5 spatial CV\n4 km blocks · 500 m window gap\nNo shared source support",
        ),
        (0.70, 0.58, 0.27, 0.27, "Ridge regression\nTrain-only standardization\nInner-CV regularization"),
        (
            0.70,
            0.20,
            0.27,
            0.27,
            "Cosine k-NN\nUnchanged similarity geometry\nInner-CV neighbors / weights",
        ),
    ]
    for x, y, w, h, text in boxes:
        ax.add_patch(
            FancyBboxPatch(
                (x, y), w, h, boxstyle="round,pad=.012", facecolor="#edf2f5", edgecolor="#3e5666"
            )
        )
        ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=9)
    for a, b in [
        ((0.31, 0.75), (0.37, 0.6)),
        ((0.31, 0.23), (0.37, 0.43)),
        ((0.63, 0.59), (0.69, 0.71)),
        ((0.63, 0.43), (0.69, 0.34)),
    ]:
        ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle="->", color="#35566a", lw=1.5))
    ax.text(0.82, 0.05, "Outer OOF predictions → R², RMSE, MAE", ha="center", fontsize=9)
    figure(
        fig,
        1,
        "evaluation_framework",
        "Frozen encoders and independently observed targets meet only at scene-ID alignment. Tuning uses inner training/validation observations; outer tests remain reserved for evaluation.",
    )
    fig, axes = plt.subplots(3, 4, figsize=(11, 9))
    points(axes.flat[0], xy, "#455a64")
    axes.flat[0].set_title("All evaluation scenes (n = 9,000)")
    for ax, t, label in zip(list(axes.flat)[1:], TARGETS, LABELS):
        e = target[target.target_id == t].set_index("scene_id").reindex(ss.scene_id).eligible.to_numpy()
        points(ax, xy, "#dddddd")
        points(ax, xy[e], "#0072B2")
        ax.set_title(f"{label}\nn = {e.sum():,} ({e.mean():.1%})", fontsize=8)
    fig.tight_layout()
    figure(
        fig,
        2,
        "target_coverage",
        "Seoul evaluation scene centers. Blue points are eligible for each target; grey points are ineligible. Each point represents a 500 m × 500 m window, not an independent pixel. Axes use EPSG:5186.",
    )
    master = pd.read_parquet(root() / "phase2b/folds/MASTER_SCENE_BLOCKS.parquet")
    folds = pd.read_parquet(root() / "phase2b/folds/OUTER_SPATIAL_FOLDS.parquet")
    exc = pd.read_parquet(root() / "phase2b/exclusions/TARGET_SPECIFIC_TRAINING_EXCLUSIONS.parquet")
    t = "official_land_value"
    testfold = 0
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.8))
    points(axes[0], xy, master.set_index("scene_id").loc[ss.scene_id].spatial_fold_candidate, cmap="tab10")
    axes[0].set_title("(a) Fixed five-fold master blocks")
    q = folds[(folds.target_id == t) & (folds.outer_fold == testfold)]
    e = exc[(exc.target_id == t) & (exc.outer_fold == testfold)]
    points(axes[1], xy, "#eeeeee")
    for role, color in [("train", "#009E73"), ("test", "#D55E00")]:
        p = ss[ss.scene_id.isin(q[q.role == role].scene_id)]
        axes[1].scatter(
            p.center_x / 1000, p.center_y / 1000, s=3, c=color, label=f"{role} ({len(p)})", rasterized=True
        )
    for role, color in [("window_buffer", "#E69F00"), ("shared_source_support", "#CC79A7")]:
        p = ss[ss.scene_id.isin(e[e.reason == role].scene_id)]
        axes[1].scatter(
            p.center_x / 1000,
            p.center_y / 1000,
            s=5,
            c=color,
            label=f"{role.replace('_', ' ')} ({len(p)})",
            rasterized=True,
        )
    axes[1].legend(fontsize=6, loc="lower right")
    axes[1].set_title("(b) Land value · outer fold 1")
    ax = axes[2]
    ax.add_patch(Rectangle((0, 0), 0.5, 0.5, color="#D55E00", alpha=0.5))
    ax.add_patch(Rectangle((1, 0), 0.5, 0.5, color="#009E73", alpha=0.5))
    ax.annotate("", xy=(1, 0.25), xytext=(0.5, 0.25), arrowprops=dict(arrowstyle="<->"))
    ax.text(0.75, 0.32, "≥500 m", ha="center")
    ax.text(0.25, -0.12, "Test window", ha="center")
    ax.text(1.25, -0.12, "Retained train", ha="center")
    ax.text(0.75, -0.4, "No common contributing source IDs\nSame constraints in inner CV", ha="center")
    ax.set(xlim=(-0.1, 1.6), ylim=(-0.6, 0.9))
    ax.axis("off")
    ax.set_title("(c) Window gap, not center gap")
    fig.tight_layout()
    figure(
        fig,
        3,
        "spatial_cv",
        "Actual master folds and retained/excluded land-value scene centers for outer fold 1, plus a conceptual window-distance diagram. Source exclusion is additional to the buffer; overlapping test windows themselves are not prohibited.",
    )
    mats = [
        s[s.predictor == p]
        .pivot(index="model_id", columns="target_id", values="r2")
        .reindex(index=ORDER, columns=TARGETS)
        for p in ["ridge", "cosine_knn"]
    ]
    lo = min(z.min().min() for z in mats)
    hi = max(z.max().max() for z in mats)
    norm = TwoSlopeNorm(vmin=min(lo, -0.01), vcenter=0, vmax=hi)
    fig, axes = plt.subplots(2, 1, figsize=(11.5, 10), layout="constrained")
    for ax, mat, title in zip(axes, mats, ["(a) Ridge regression", "(b) Cosine k-NN"]):
        im = ax.imshow(mat, cmap="RdBu", norm=norm, aspect="auto")
        ax.set_yticks(range(10), [labels[x] for x in ORDER], fontsize=8)
        ax.set_xticks(range(11), SHORT, rotation=35, ha="right")
        ax.set_title(title)
        for i in range(10):
            for j in range(11):
                ax.text(
                    j,
                    i,
                    f"{mat.iloc[i, j]:.3f}",
                    ha="center",
                    va="center",
                    fontsize=7,
                    color="white" if abs(norm(mat.iloc[i, j]) - 0.5) > 0.36 else "black",
                    weight="bold" if mat.iloc[i, j] == mat.iloc[:, j].max() else "normal",
                )
    fig.colorbar(im, ax=axes, label="Original-scale pooled OOF R²", shrink=0.75)
    figure(
        fig,
        4,
        "spatial_r2_heatmaps",
        "Primary buffered Spatial CV. Both panels share a zero-centered color scale; negative R² values remain visible. Bold cells denote the highest observed value within a target and predictor, without a significance claim. Target populations differ across columns.",
    )
    refs = pd.read_csv(A / "tables/Table_7_references.csv").set_index("target_id").loc[TARGETS]
    fig, ax = plt.subplots(figsize=(10, 4.8))
    for col, label, color, marker in [
        ("training_mean", "Training mean", "#777777", "x"),
        ("coordinate_ridge", "Coordinate Ridge", "#E69F00", "s"),
        ("FM_Ridge", "FM Ridge", "#0072B2", "o"),
        ("FM_kNN", "FM cosine k-NN", "#009E73", "^"),
    ]:
        ax.plot(range(11), refs[col], label=label, color=color, marker=marker, lw=1)
    ax.axhline(0, color="black", lw=0.7)
    ax.set_xticks(range(11), SHORT, rotation=35, ha="right")
    ax.set_ylabel("Original-scale pooled OOF R²")
    ax.legend(ncol=2)
    fig.tight_layout()
    figure(
        fig,
        5,
        "fm_references",
        "FM compared with training-fold original-scale mean and coordinate-only Ridge references under identical buffered spatial folds. The coordinate reference is a linear spatial trend, not a strong spatial interpolation baseline.",
    )
    d = pd.read_csv(A / "tables/ABLATION_RECALCULATED.csv")
    limit = abs(d.delta_r2).max()
    fig, axes = plt.subplots(2, 1, figsize=(11.5, 8.3), layout="constrained")
    for ax, pred, title in zip(axes, ["ridge", "cosine_knn"], ["(a) Ridge", "(b) Cosine k-NN"]):
        mat = (
            d[d.predictor == pred]
            .pivot(index="contrast", columns="target_id", values="delta_r2")
            .reindex(index=[f"MC{i}" for i in range(1, 9)], columns=TARGETS)
        )
        im = ax.imshow(mat, cmap="RdBu", vmin=-limit, vmax=limit, aspect="auto")
        ax.set_yticks(range(8), mat.index)
        ax.set_xticks(range(11), SHORT, rotation=35, ha="right")
        ax.set_title(title)
        for i in range(8):
            for j in range(11):
                ax.text(
                    j,
                    i,
                    f"{mat.iloc[i, j]:+.3f}",
                    ha="center",
                    va="center",
                    fontsize=7,
                    color="white" if abs(mat.iloc[i, j]) > 0.7 * limit else "black",
                )
    fig.colorbar(im, ax=axes, label="ΔR² = model B − model A", shrink=0.7)
    figure(
        fig,
        6,
        "ablation_effects",
        "MC1–MC8 use the dissertation directions in Table 10. Positive values favor model B. Contrasts are paired on identical target-specific test populations; they are not causal component effects.",
    )
    diff = pd.read_csv(A / "tables/Table_11_FM_cv.csv")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), sharey=True)
    for ax, pred in zip(axes, ["ridge", "cosine_knn"]):
        q = diff[diff.predictor == pred].set_index("target_id").loc[TARGETS]
        for i, z in enumerate(q.itertuples()):
            ax.plot([i, i], [z.r2_spatial, z.r2_random], color="#aab5bc", lw=2)
        ax.scatter(range(11), q.r2_spatial, label="Buffered spatial", color="#0072B2")
        ax.scatter(range(11), q.r2_random, label="Random", color="#D55E00", marker="^")
        ax.set_xticks(range(11), SHORT, rotation=50, ha="right")
        ax.set_title(pred.replace("_", " "))
        ax.legend(fontsize=8)
        ax.set_ylabel("OOF R²")
    fig.tight_layout()
    figure(
        fig,
        7,
        "random_spatial",
        "FM Random versus buffered Spatial CV on identical target-specific eligible populations. Differences combine separation, overlap/support controls and reduced retained training size; they do not isolate one causal source of optimism.",
    )
    examples = ["workers", "households", "official_land_value", "ecostress_lst"]
    fig, axes = plt.subplots(4, 2, figsize=(9, 13))
    for i, t in enumerate(examples):
        for j, pred in enumerate(["ridge", "cosine_knn"]):
            q = fm[(fm.target_id == t) & (fm.predictor == pred)]
            ax = axes[i, j]
            ax.scatter(q.observed, q.predicted, s=3, alpha=0.35, rasterized=True, color="#0072B2")
            low = min(q.observed.min(), q.predicted.min())
            high = max(q.observed.max(), q.predicted.max())
            ax.plot([low, high], [low, high], color="black", lw=0.8)
            ax.set_xlabel("Observed")
            ax.set_ylabel("OOF predicted")
            unit = (
                "K"
                if t == "ecostress_lst"
                else "KRW/m²"
                if t == "official_land_value"
                else "released count"
            )
            ax.set_title(f"{LABELS[TARGETS.index(t)]} ({unit}) · {pred}")
    fig.tight_layout()
    figure(
        fig,
        8,
        "observed_predicted",
        "Original-scale FM predictions include both stronger and weaker targets. All panels include the 1:1 line. Points represent overlapping scene windows; the plots are not evidence of independent residuals.",
    )
    # Existing Inspector maps are reused byte-for-byte before compositing.
    case = pd.read_parquet(A / "derived_analysis/SELECTED_ANALOGY_CASES.parquet")
    mapdir = STUDY / "viewer_publication_official_20261119_v1/publication_maps"
    fig, axes = plt.subplots(4, 4, figsize=(12, 12))
    assetpins = {}
    for i, c in enumerate(case.itertuples()):
        sid = [c.scene_id] + list(c.neighbor_scene_ids[:2])
        for j, id in enumerate(sid):
            path = mapdir / f"{id}.json"
            item = json.load(open(path))
            assert item["scene_id"] == id
            assetpins[str(path)] = sha(path)
            svg = item["svg"]
            img = Image.open(
                io.BytesIO(
                    subprocess.run(
                        ["rsvg-convert", "-w", "650", "-h", "650"],
                        input=svg.encode(),
                        capture_output=True,
                        check=True,
                    ).stdout
                )
            )
            axes[i, j].imshow(img)
            axes[i, j].axis("off")
            if j == 0:
                title = f"Query · {c.target_id}\nObserved {c.observed:,.2f}"
            else:
                axy = ss.set_index("scene_id").loc[id, ["center_x", "center_y"]].to_numpy(float)
                qxy = ss.set_index("scene_id").loc[c.scene_id, ["center_x", "center_y"]].to_numpy(float)
                dist = np.linalg.norm(axy - qxy) / 1000
                title = f"Neighbor {j}: {dist:.2f} km; cosine {c.neighbor_similarities[j - 1]:.3f}\nObserved {c.neighbor_observed[j - 1]:,.2f}"
            axes[i, j].set_title(title, fontsize=8)
        ax = axes[i, 3]
        ax.axis("off")
        ax.text(0, 0.85, c.case_type.replace("_", " ").capitalize(), fontsize=9, weight="bold", wrap=True)
        ax.text(
            0,
            0.62,
            f"Predicted: {c.predicted:,.2f}\nResidual: {c.residual:,.2f}\nk = {c.k}; effective n = {c.effective_neighbor_count:.1f}\nMean distance: {c.mean_distance / 1000:.2f} km\nMean cosine: {c.mean_cosine:.3f}\nNeighbor SD: {c.neighbor_target_sd:,.2f}",
            va="top",
            fontsize=9,
        )
    fig.tight_layout()
    figure(
        fig,
        9,
        "geographic_analogies",
        "Four deterministic cases balance accurate distant/relatively nearby analogues and inaccurate high-similarity/heterogeneous-target analogues. Only the first two selected neighbors are displayed; prediction uses all tuned neighbors. Original Inspector maps share the same 500 m scale and depict land cover, buildings, roads and POIs, not predicted targets. Rows use different target units (persons, households, KRW/m², Kelvin). Selection rules and IDs are supplied in the appendix.",
    )
    write_json(A / "manifest/ANALOGY_ASSET_HASHES.json", assetpins)
    fig, axes = plt.subplots(4, 4, figsize=(12, 12))
    for i, t in enumerate(examples):
        q = fm[(fm.target_id == t) & fm.predictor.eq("ridge")].merge(ss, on="scene_id")
        k = fm[(fm.target_id == t) & fm.predictor.eq("cosine_knn")].set_index("scene_id").loc[q.scene_id]
        v = q[["center_x", "center_y"]].to_numpy()
        lo = min(q.observed.min(), q.predicted.min())
        hi = max(q.observed.max(), q.predicted.max())
        lim = max(abs(q.residual).max(), abs(k.residual).max())
        for j, (vals, title) in enumerate(
            [
                (q.observed, "Observed"),
                (q.predicted, "Ridge prediction"),
                (q.residual, "Ridge residual"),
                (k.residual, "k-NN residual"),
            ]
        ):
            im = points(
                axes[i, j],
                v,
                vals,
                cmap="viridis" if j < 2 else "RdBu_r",
                vmin=lo if j < 2 else -lim,
                vmax=hi if j < 2 else lim,
            )
            axes[i, j].set_title(f"{SHORT[TARGETS.index(t)]}: {title}", fontsize=8)
            fig.colorbar(im, ax=axes[i, j], fraction=0.035, pad=0.02).ax.tick_params(labelsize=6)
    fig.tight_layout()
    figure(
        fig,
        10,
        "spatial_residuals",
        "Scene-center maps for four targets. Observed and Ridge-predicted values share each row’s original-unit scale; both residual columns share a zero-centered scale. Residual = observed − predicted. Units are released persons, households, KRW/m² and Kelvin by row. No continuous prediction surface is implied.",
    )
    # Join source-hash-verified geographic resemblance statistics.
    src = (
        STUDY
        / "dissertation_section_4_4/descriptor_comparison_v2/20261122_231401/manifests/source_manifest.json"
    )
    provenance = json.load(open(src))["source_hashes"]
    for z in ms.itertuples():
        assert (
            provenance[z.embedding_path] == z.embedding_sha256
            and provenance[z.checkpoint_path] == z.checkpoint_sha256
        )
    qs = pd.read_csv(A / "tables/RETRIEVAL_Q_SOURCE.csv")
    modelstats = pd.read_csv(A / "tables/MODEL_RETRIEVAL_STATISTICS.csv").set_index("model_id")
    qmean = qs.groupby("model").median_Q.mean()
    modelstats["mean_descriptor_median_Q"] = qmean
    avg = s.groupby(["model_id", "predictor"]).r2.mean().unstack()
    joined = modelstats.join(avg)
    save(joined.reset_index(), "RETRIEVAL_PREDICTION_JOINED")
    corr = []
    for p in ["ridge", "cosine_knn"]:
        corr.append(
            dict(
                predictor=p,
                metric="mean_descriptor_median_Q",
                n=10,
                pearson=pearsonr(joined.mean_descriptor_median_Q, joined[p]).statistic,
                spearman=spearmanr(joined.mean_descriptor_median_Q, joined[p]).statistic,
            )
        )
    save(pd.DataFrame(corr), "GEOGRAPHIC_ALIGNMENT_CORRELATIONS")
    fig, axes = plt.subplots(2, 3, figsize=(11, 7.5))
    for i, p in enumerate(["ridge", "cosine_knn"]):
        for j, (col, label) in enumerate(
            [
                ("validation_retrieval_loss", "Augmented-view validation loss"),
                ("effective_rank", "Effective rank"),
                ("mean_descriptor_median_Q", "Mean of 22 descriptor median Q values"),
            ]
        ):
            ax = axes[i, j]
            ax.scatter(joined[col], joined[p], color="#0072B2")
            ax.set_xlabel(label, fontsize=8)
            ax.set_ylabel(f"{p}: mean spatial R²")
            for k, id in enumerate(ORDER):
                ax.annotate(
                    str(k + 1),
                    (joined.loc[id, col], joined.loc[id, p]),
                    fontsize=7,
                    xytext=(3, 2),
                    textcoords="offset points",
                )
    fig.tight_layout()
    figure(
        fig,
        11,
        "retrieval_prediction",
        "Ten-model exploratory associations. Point numbers follow Table 1. Validation loss concerns augmented-view source identity, whereas Q concerns independently occurring scenes; lower Q indicates closer geographic resemblance relative to random eligible candidates. Neither measure is an independent downstream label. Mean R² weights all targets equally; no significance or generalization claim is attached to these ten configurations.",
    )
    fig, axes = plt.subplots(1, 2, figsize=(11, 5.5))
    family = (
        s.assign(family=s.target_id.map(FAMILY))
        .groupby(["model_id", "predictor", "family"])
        .r2.mean()
        .reset_index()
    )
    save(family, "MODEL_TARGET_FAMILY_MEANS")
    for ax, pred in zip(axes, ["ridge", "cosine_knn"]):
        mat = (
            family[family.predictor == pred]
            .pivot(index="model_id", columns="family", values="r2")
            .reindex(index=ORDER, columns=list(dict.fromkeys(FAMILY.values())))
        )
        im = ax.imshow(mat, cmap="RdBu", norm=norm, aspect="auto")
        ax.set_xticks(range(5), mat.columns, rotation=45, ha="right")
        ax.set_yticks(range(10), [labels[x] for x in ORDER], fontsize=8)
        ax.set_title(pred)
        for i in range(10):
            for j in range(5):
                ax.text(j, i, f"{mat.iloc[i, j]:.2f}", ha="center", va="center", fontsize=8)
    fig.tight_layout()
    figure(
        fig,
        12,
        "model_family_summary",
        "Descriptive mean Spatial CV R² within five target families. Every target has equal weight within its family. Family means combine different eligible populations and are not new pooled test metrics.",
    )
    # Duplicate-input confirmation, original Inspector counts only; no feature construction.
    idxpath = STUDY / "viewer_percentiles_7db01fac802e5b8ba11b/index.json"
    ix = json.load(open(idxpath))
    idx = pd.DataFrame(ix["rows"], columns=ix["columns"])
    dup = pd.read_parquet(root() / "phase2c/qc/DUPLICATE_SCENES.parquet")
    empty = set(idx[idx.n_obj == 0].scene_id)
    evidence = []
    for model in ORDER:
        q = dup[dup.model_id == model]
        dids = set(q.scene_id)
        evidence.append(
            dict(
                model_id=model,
                duplicate_scenes=len(dids),
                empty_scenes=373,
                empty_and_duplicate=len(empty & dids),
                nonempty_duplicate=len(dids - empty),
            )
        )
    save(pd.DataFrame(evidence), "DUPLICATE_EMPTY_INPUT_EVIDENCE")
    write_json(
        A / "manifest/DUPLICATE_INPUT_PROVENANCE.json",
        dict(
            index_path=str(idxpath),
            sha256=sha(idxpath),
            note="existing scene inventory n_obj; not a newly engineered predictor",
        ),
    )
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))
    z = pd.DataFrame(evidence).set_index("model_id").loc[ORDER]
    axes[0].barh(range(10), z.empty_and_duplicate, label="Empty input scenes", color="#0072B2")
    axes[0].barh(
        range(10),
        z.nonempty_duplicate,
        left=z.empty_and_duplicate,
        label="Nonempty input scenes",
        color="#E69F00",
    )
    axes[0].set_yticks(range(10), [labels[x] for x in ORDER], fontsize=8)
    axes[0].invert_yaxis()
    axes[0].set_xlabel("Scenes in exact-duplicate groups")
    axes[0].legend(fontsize=7)
    did = set(dup[dup.model_id == "VM-all"].scene_id)
    points(axes[1], xy, "#dddddd")
    points(axes[1], ss[ss.scene_id.isin(did)][["center_x", "center_y"]].to_numpy(), "#D55E00")
    axes[1].set_title("VM-all duplicate scene centers")
    fig.tight_layout()
    figure(
        fig,
        1,
        "duplicate_scenes",
        "Exact duplicate scene embeddings remain in evaluation. Empty input means zero buildings, roads and POIs in the existing Inspector inventory; this is observed inventory evidence, not proof of every hidden preprocessing mechanism.",
        True,
    )
    # Coverage selection descriptives.
    cov = pd.read_csv(A / "tables/ELIGIBILITY_DESCRIPTOR_COMPARISON.csv")
    fig, axes = plt.subplots(1, 3, figsize=(11, 4.2))
    for ax, col, label in zip(
        axes,
        ["building_coverage", "poi_density", "mean_elevation"],
        ["Building coverage", "POI density (km⁻²)", "Mean elevation (m)"],
    ):
        z = (
            cov[cov.descriptor == col]
            .pivot(index="target_id", columns="eligible", values="median")
            .reindex(TARGETS)
        )
        ax.scatter(range(11), z[True], label="Eligible", color="#0072B2")
        ax.scatter(range(11), z[False], label="Ineligible", color="#999999")
        ax.set_xticks(range(11), SHORT, rotation=70, ha="right", fontsize=7)
        ax.set_ylabel(label)
        ax.legend(fontsize=7)
    fig.tight_layout()
    figure(
        fig,
        2,
        "coverage_selection",
        "Previously computed descriptors are used only to describe eligible/ineligible populations. They never enter the downstream predictors. Missing ineligible LST statistics are expected because all scenes are eligible.",
        True,
    )
    write_json(A / "manifest/FIGURES.json", FIGS)
    print("FIGURES COMPLETE", len(FIGS), flush=True)


if __name__ == "__main__":
    run()
