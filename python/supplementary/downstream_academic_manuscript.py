"""Compose a scientific manuscript from verified, immutable experimental results."""

from supplementary.downstream_academic_analysis import *
from datetime import datetime
from zoneinfo import ZoneInfo
import subprocess

TITLE = "Evaluating the Downstream Predictive Utility of Learned Spatial Scene Representations: A Spatial Cross-Validation Study"
NOW = datetime.now(ZoneInfo("Asia/Seoul"))
PREFIX = NOW.strftime("%Y%m%d_%H%M")
M = pd.read_csv(A / "tables/VERIFIED_POOLED_METRICS.csv")
C = pd.read_csv(A / "tables/Table_3_coverage.csv")
MODEL = models().set_index("model_id")
FIG = json.load(open(A / "manifest/FIGURES.json"))
FACT = json.load(open(A / "derived_analysis/REPORT_FACTS.json"))


def val(t, p="ridge", model="FM", cv="spatial"):
    return float(
        M[(M.target_id == t) & M.predictor.eq(p) & M.model_id.eq(model) & M.cv_scheme.eq(cv)].r2.iloc[0]
    )


def fmt(x):
    return f"{x:.3f}"


def table(df, precision=3):
    d = df.copy()

    def cell(x):
        if pd.isna(x):
            return "—"
        if isinstance(x, (float, np.floating)):
            return f"{x:.{precision}f}"
        return str(x).replace("|", "/").replace("\n", " ")

    return (
        "| "
        + " | ".join(d.columns.astype(str))
        + " |\n| "
        + " | ".join(["---"] * len(d.columns))
        + " |\n"
        + "\n".join(
            "| " + " | ".join(cell(x) for x in row) + " |" for row in d.itertuples(index=False, name=None)
        )
    )


def tabfile(name, columns=None, rename=None):
    d = pd.read_csv(A / "tables" / f"{name}.csv")
    d = d if columns is None else d[columns]
    return table(d.rename(columns=rename or {}))


def pic(n):
    q = next(x for x in FIG if x["number"] == n and not x["supplementary"])
    return f"![Figure {n}. {q['caption']}]({q['png']})"


def heat_table(num):
    d = pd.read_csv(A / "tables" / f"Table_{num}_spatial_r2.csv")
    d.columns = ["Model"] + SHORT
    for c in d.columns[1:]:
        maximum = d[c].max()
        d[c] = [f"**{x:.3f}**" if x == maximum else f"{x:.3f}" for x in d[c]]
    return table(d)


abstract = f"""Spatial scene embeddings learned through self-supervised contrastive learning can organize heterogeneous geographic observations for similarity assessment, but plausible retrieval does not establish their utility for predicting independently observed phenomena. This study evaluates ten frozen spatial scene representations using eleven socioeconomic and environmental targets in Seoul, South Korea. Existing 256-dimensional embeddings of 9,000 original 500 m × 500 m scenes are evaluated with Ridge regression and cosine k-nearest-neighbor regression. Target-specific eligible populations range from 1,746 to 9,000 scenes. Nested five-fold spatial cross-validation uses 4 km blocks, a 500 m observation-window gap and exclusion of shared original target support; Random CV provides a supplementary diagnostic. Under Spatial CV, the Full Model (FM) achieves Ridge R² of {val("workers"):.3f} for workers and {val("establishments"):.3f} for establishments, while cosine k-NN achieves {val("ecostress_lst", "cosine_knn"):.3f} for land surface temperature and {val("official_land_value", "cosine_knn"):.3f} for official land value. FM exceeds both minimal references for every target but leads only four Ridge and three k-NN comparisons. Contextualization improves the geographic configuration markedly for economic activity, yet has inconsistent benefits for semantic/environmental representations. Adding scene-level rasters to the fully contextualized vector model improves cosine k-NN R² for all eleven targets. FM's mean Random-to-Spatial R² reduction is 0.162 for Ridge and 0.387 for k-NN. The results support task-dependent predictive reuse and geographic analogy within Seoul, rather than universal representation superiority. Restricted target coverage, overlapping evaluation windows, independently trained single configurations and within-city pretraining limit the scope of inference."""
assert 200 <= len(abstract.split()) <= 300
config = pd.read_csv(A / "tables/Table_1_configurations.csv")
config.columns = [
    "Model",
    "Position",
    "Geometry",
    "Semantics",
    "Entity background",
    "Context",
    "Scene raster",
    "d",
]
config = config.replace(
    {
        True: "Yes",
        False: "No",
        "all_active_modalities_after_fusion": "Full",
        "semantic_environmental_before_geographic_fusion": "Partial",
        "none": "None",
    }
)
ref = pd.read_csv(A / "tables/Table_7_references.csv").drop(columns="target_id")
ref.columns = ["Target", "Mean", "Coordinates", "FM Ridge", "FM k-NN"]
over = pd.read_csv(A / "tables/Table_9_overall_summaries.csv")
over = over[
    [
        "model",
        "predictor",
        "mean_r2",
        "median_r2",
        "mean_rank",
        "median_rank",
        "best_targets",
        "top_three",
        "positive_r2",
        "mean_difference_from_FM",
        "mean_difference_from_mean",
        "mean_difference_from_coordinate",
    ]
]
over.columns = [
    "Model",
    "Probe",
    "Mean R²",
    "Median R²",
    "Mean rank",
    "Median rank",
    "Best",
    "Top 3",
    "R² > 0",
    "ΔFM",
    "Δmean",
    "Δcoord.",
]
over["Probe"] = over.Probe.replace({"ridge": "Ridge", "cosine_knn": "k-NN"})
ab = pd.read_csv(A / "tables/Table_10_ablation_summary.csv")
reg = pd.read_csv(AUDIT / "ABLATION_COMPARISON_REGISTRY.csv").iloc[:8]
directions = reg[["contrast_id", "reference_model", "comparison_model"]].copy()
directions.columns = ["MC", "A", "B"]
directions[["A", "B"]] = directions[["A", "B"]].replace(MODEL.display_name.to_dict())
av = ab.pivot(index="contrast", columns="predictor", values=["mean_delta_r2", "improved_targets"])
directions["Ridge mean ΔR²"] = av["mean_delta_r2"]["ridge"].to_numpy()
directions["Ridge improvements"] = av["improved_targets"]["ridge"].astype(int).to_numpy()
directions["k-NN mean ΔR²"] = av["mean_delta_r2"]["cosine_knn"].to_numpy()
directions["k-NN improvements"] = av["improved_targets"]["cosine_knn"].astype(int).to_numpy()
best = pd.read_csv(A / "tables/Table_8_best_models.csv")
best.target_id = best.target_id.map(dict(zip(TARGETS, LABELS)))
best.columns = ["Target", "Probe", "Best model", "Best R²", "FM R²", "FM rank", "Δbest−FM"]
fmcv = pd.read_csv(A / "tables/Table_11_FM_cv.csv").drop(columns="delta_rmse")
fmcv.target_id = fmcv.target_id.map(dict(zip(TARGETS, LABELS)))
fmcv.columns = ["Target", "Probe", "Random R²", "Spatial R²", "Random−Spatial"]
rqrows = [
    (
        "RQ1: Predictive utility",
        "FM has positive spatial R² for all eleven targets with both probes and exceeds both minimal references.",
        "Coverage-conditioned within-Seoul prediction; no state-of-the-art claim.",
    ),
    (
        "RQ2: Configuration",
        "FM leads 7 of 22 target–probe comparisons; semantic/environmental VMs and RM lead others. Context effects depend on modalities and probe.",
        "Independent single training runs; architecture packages are not causal effects.",
    ),
    (
        "RQ3: Scene similarity",
        "FM cosine k-NN exceeds Ridge for 7 of 11 targets; selected analogues are predominantly more than 2 km away.",
        "Similarity is useful for some targets, not universally meaningful for every geographic property.",
    ),
    (
        "RQ4: Spatial separation",
        "FM mean R² falls by 0.162 (Ridge) and 0.387 (k-NN) from Random to Spatial CV.",
        "Changes combine separation, shared support and training-size differences; no unseen-city transfer test.",
    ),
]
save(
    pd.DataFrame(rqrows, columns=["Research question", "Finding", "Boundary"]),
    "Table_12_research_questions",
)
body = r"""
# 1. Introduction

Spatial data science increasingly depends on converting heterogeneous geographic observations into representations that can be reused across analytical tasks. A geographic environment may be described simultaneously by building footprints and functions, road geometry and hierarchy, points of interest (POIs), land cover and terrain. These observations differ in spatial support, data type and semantic meaning. Representation learning offers a way to encode such variation in numerical form without requiring a separate manual descriptor set for every application [@Bengio_et.al_2013; @Mai_et.al_2024; @Liu_et.al_2025]. The resulting vectors are potentially useful because they can bring several aspects of an environment into a shared space, but that potential must be assessed against the intended task.

Learning spatial scene similarity and learning representations suitable for prediction are related but distinct objectives. Retrieval can identify environments that resemble a query in composition or spatial organization even when their populations, economic activities or land values differ. Conversely, a representation that predicts one variable well need not provide a comprehensive measure of geographic resemblance. This distinction matters for the underlying dissertation, which develops an inductive spatial scene encoder and evaluates the organization and geographic interpretation of scene similarity. Its original research questions concern representation, independently occurring scene similarity and observable geographic correspondence. The four supplementary questions in this report address predictive reuse and do not replace those questions.

Independent external targets provide a complementary test. Population and housing describe residential conditions; establishments and workers describe economic activity; living population captures time-varying presence; official land value reflects regulated valuation; and satellite land surface temperature (LST) describes an environmental condition. None of these target datasets was an explicit input or supervised label in the selected scene encoders. Their relationship with the learned embeddings therefore tests whether information preserved for contrastive scene representation is also associated with independently observed phenomena. Independence here means independence from the encoder's direct input variables, not statistical independence among the eleven targets.

Evaluation must account for geographic dependence. Nearby observations can share environmental characteristics, overlapping windows and even the original grid cells or parcels used to construct their targets. Random splitting can consequently evaluate a comparatively local interpolation setting. Structured cross-validation literature motivates matching separation to the intended prediction setting [@Roberts_et.al_2017; @Valavi_et.al_2019]. In this study, spatial separation is operationalized through blocks, a polygon-distance buffer and target-support exclusions. These controls prevent specified training–test sharing; they do not make the full collection of geographic observations independent.

This report evaluates ten already trained configurations under one frozen protocol. Ridge regression tests information accessible through a regularized linear relationship, whereas cosine k-nearest-neighbor (k-NN) regression uses the learned scene similarity itself. All models share target values, eligible scene IDs, folds and metrics within each target. The contributions are a coverage-aware assessment of predictive utility, a paired architectural comparison, and an examination of geographic analogy under spatially separated target prediction. The work is a preliminary supplementary evaluation for dissertation defense, not an automatic extension of the dissertation's official experiment scope.

# 2. Background and research questions

## 2.1. Spatial representation learning and downstream utility

A useful representation can make subsequent prediction easier, but usefulness depends on both the information retained and the predictor used to access it. Self-supervised methods such as SimCLR and MoCo demonstrate how contrastive objectives can be evaluated through frozen representations and downstream tasks [@Chen_et.al_2020; @He_et.al_2020]. Their relevance here is methodological: learning a representation and assessing its subsequent utility are separate operations. Their visual benchmark results are not performance baselines for Seoul's socioeconomic variables.

Geographic representation learning spans different objects and spatial units. Location encoders represent positions, including spherical rather than planar geometry in Sphere2Vec [@Mai_et.al_2022; @Mai_et.al_2023a]. Urban2Vec combines street-view imagery and POIs for neighborhood representation, while HGI and CGAP organize regional information through graph-based mechanisms [@Wang_et.al_2020; @Huang_et.al_2023; @Xu_Zhou_2024]. CaLLiPer aligns location and POI textual information through multimodal contrastive learning [@Wang_et.al_2025a]. These approaches establish the broader interest in reusable urban representations, but differ in input information, spatial support and downstream tasks. No published R² from those studies is used as a directly comparable benchmark here.

The spatial scene is a different analytical object: a bounded geographic environment defined by entities, their spatial relationships and complementary environmental observations. SpatialScene2Vec explicitly develops self-supervised representation learning for scene similarity [@Guo_et.al_2024]. The present encoders extend this scene-oriented perspective through entity information, relation-aware contextualization and scene-level raster representations. The current evaluation asks what these already learned representations permit downstream predictors to recover; it does not redesign them for the targets.

## 2.2. Scene similarity as a basis for prediction

Geographic analogy transfers information from environments considered comparable to a query. In cosine k-NN regression, that idea becomes a testable prediction rule: the observed targets of similar retained training scenes determine a query prediction. Successful predictions support the usefulness of the particular similarity relationships for the target under evaluation. Failed predictions can arise when apparent similarity omits a relevant geographic distinction, when target observations are noisy, or when suitable analogues are absent. Similarity-based prediction therefore tests a practical consequence of retrieval without treating retrieval as an externally validated geographic truth.

Ridge and k-NN impose different inductive biases. Ridge learns a global supervised linear relationship after feature standardization; k-NN preserves the encoder's cosine geometry and uses local neighborhoods in representation space. Neither predictor measures all information potentially available in an embedding. Comparing them is useful precisely because coordinates that support a linear readout need not induce the best target-specific neighborhoods, and a useful neighborhood structure need not follow a globally linear response.

## 2.3. Research questions

**RQ1—Downstream predictive utility:** To what extent do frozen spatial scene representations retain information useful for predicting independently observed socioeconomic and environmental characteristics?

**RQ2—Representation configuration:** How do differences in geographic, semantic and environmental information, contextualization and multimodal fusion affect predictive utility?

**RQ3—Similarity-based prediction:** To what extent can learned scene similarity be directly exploited for geographic analogy-based prediction?

**RQ4—Spatial generalization:** How does performance change between spatially separated and randomly partitioned target observations?

# 3. Methodology

## 3.1. Spatial scene representations

Each spatial scene is a 500 m × 500 m observation window. The underlying framework encodes buildings, roads and POIs through relative position, intrinsic geometry, semantic attributes and entity-level environmental background. Relation-aware contextualization exchanges information through spatial relations among entities. Scene-level land-cover and DEM representations provide complementary raster information, and vector–raster fusion combines the two scene branches. Training uses self-supervised contrastive learning on scene observations and their augmented views rather than the downstream targets examined here. Detailed encoder equations remain those of the dissertation's methodology chapter; this report introduces no encoder architecture.

The Full Model is abbreviated **FM**, not “Foundation Model.” The selected encoders produce 256-dimensional scene embeddings. The reused artifacts are online-encoder outputs before the contrastive projection head, obtained from original unaugmented, unmasked scenes and then L2-normalized. They are not EMA-encoder outputs or contrastive-head vectors. The Phase 1 provenance audit verified checkpoint identities, scene IDs and retrieval-artifact consistency.

## 3.2. Frozen representation evaluation

Let $S_i$ denote scene $i$, and let $m$ index the representation configuration. The fixed embedding and target-specific predictor are

$$\mathbf z_i^{(m)}=f_{\theta_m^*}(S_i)\in\mathbb R^{256},\qquad \|\mathbf z_i^{(m)}\|_2\simeq1.$$

$$\widehat y_i^{(m,t)}=g_{\phi_{m,t}}(\mathbf z_i^{(m)}).$$

Encoder parameters $\theta_m^*$ remain fixed. Each target–representation combination receives an independently selected downstream predictor under the same tuning protocol. Coordinates and handcrafted descriptors are not concatenated to the embeddings. Existing geographic descriptors appear only in post hoc coverage and interpretation diagnostics. Figure 1 summarizes the separation between representation, target aggregation and supervised evaluation.

{{FIG1}}

## 3.3. Ridge regression and response transformations

Ridge regression evaluates information accessible to a regularized linear probe. Within each training split, embedding dimensions are standardized using that split's mean and population standard deviation. A zero standard deviation is safely replaced by one. Validation and test features are transformed using their corresponding training statistics, never statistics from the full population. For transformed responses $u_i$, the objective is

$$\min_{\beta_0,\boldsymbol\beta}\sum_{i\in\mathcal T}\left(u_i-\beta_0-\widetilde{\mathbf z}_i^\top\boldsymbol\beta\right)^2+\alpha\|\boldsymbol\beta\|_2^2.$$

The intercept is unpenalized. The objective uses the sum of squared errors, not its sample-size-normalized mean; the reported alpha grid is therefore tied to this convention. Regularization reduces instability when correlated embedding dimensions explain a limited training population. Its value is selected separately for every target, representation and outer fold.

Count and living-population targets use $u=\log(1+y)$; land value uses $u=\log y$ and requires positive observations; LST uses the identity transformation. Predictions are returned to original units through the direct inverse. This is not equivalent to fitting the original-scale conditional mean:

$$\exp\!\left(\mathbb E[\log(1+Y)\mid Z]\right)-1\ne\mathbb E[Y\mid Z].$$

No smearing correction or nonnegative clipping was applied. Nonfinite predictions would fail validation; none were accepted. The observed upper-tail residual patterns are examined rather than treating inverse-transformation bias as an assumed complete explanation.

## 3.4. Similarity-based prediction using cosine k-NN

For the existing normalized embeddings, scene similarity is the dot product,

$$s_{ij}^{(m)}=\cos(\mathbf z_i^{(m)},\mathbf z_j^{(m)})=(\mathbf z_i^{(m)})^\top\mathbf z_j^{(m)}.$$

For query $i$, the neighbor set $\mathcal N_k(i)$ consists of the top-k similarities among the split's eligible, retained training scenes. The transformed-target prediction is

$$\widehat u_i=\frac{\sum_{j\in\mathcal N_k(i)}w_{ij}u_j}{\sum_{j\in\mathcal N_k(i)}w_{ij}},\qquad w_{ij}=1\ \text{or}\ \exp\left(\frac{s_{ij}-s_{\max}}{\tau}\right).$$

Subtracting the maximum selected similarity stabilizes exponential weights without changing their normalized values. Prediction averages transformed responses, then applies the inverse transformation; it is not the arithmetic mean of original target values. Dimension-wise standardization, metric learning and projection are absent from this predictor so that the dissertation's cosine geometry is retained.

Neighbors are recomputed for each allowed candidate set. Existing Top-10 retrieval results are not substituted for fold-specific neighbors. Test scenes, validation scenes in the corresponding inner split, buffer-excluded scenes and source-support-excluded scenes cannot act as training analogues. Exact similarity ties use ascending canonical scene ID. Duplicate embeddings are retained, and tie frequencies are reported descriptively.

## 3.5. Buffered nested spatial cross-validation

The primary design uses 4 km spatial blocks and five outer folds. A target's eligible scenes inherit the fixed master outer assignment. For each outer test fold, the training population excludes windows that overlap or lie within the required buffer, and scenes that share contributing original target support. For retained training window $W_i$ and test window $W_j$,

$$\operatorname{area}(W_i\cap W_j)=0,\qquad d(W_i,W_j)\ge500\ \mathrm m,\qquad A_t(i)\cap A_t(j)=\varnothing.$$

Here $A_t(i)$ denotes contributing source identifiers for target $t$. The buffer is a **window-to-window polygon distance**, not a center distance. Exclusions remove training candidates, not test observations. Original 100 m SGIS cells and valid land-value parcel IDs are checked directly. Living-population and ECOSTRESS checks use a conservative base-cell spatial superset: no common 250 m grid cell or native raster pixel implies no shared contributing grid-hour or acquisition-specific pixel. Entire acquisitions are not treated as one shared support unit. This conservative implementation may exclude more training observations than an exact time-specific incidence test.

Five inner folds are constructed from the retained outer-training population, using its spatial blocks and the same buffer/support controls. Inner validation predictions select hyperparameters; outer test labels do not participate. All representations and both predictors share these target-specific splits. The minimum sample gates are 500 outer training, 100 outer test, 250 inner training and 50 inner validation scenes. All eleven targets passed without changing the prescribed design. Figure 3 distinguishes the actual partitions from the conceptual separation rule.

Random five-fold nested CV uses the same eligible target populations and tuning grids but no spatial buffer. It is a supplementary diagnostic, not the primary evaluation. Spatial blocking changes both geographic separation and training population size; the difference from Random CV cannot be assigned uniquely to autocorrelation or shared-support leakage [@Roberts_et.al_2017].

## 3.6. Evaluation metrics and references

Every eligible scene receives one outer out-of-fold (OOF) prediction per experiment. Primary metrics use original units:

$$R^2_{\mathrm{OOF}}=1-\frac{\sum_i(y_i-\widehat y_i)^2}{\sum_i(y_i-\overline y)^2},\qquad \mathrm{RMSE}=\sqrt{\frac1n\sum_i(y_i-\widehat y_i)^2},\qquad \mathrm{MAE}=\frac1n\sum_i|y_i-\widehat y_i|.$$

Pooled R² is recomputed from all OOF predictions, not averaged from fold-wise R² and not obtained by squaring a correlation. Negative values are retained. Fold-wise and transformed-scale metrics supplement these primary summaries.

The first reference predicts the original-scale mean of the retained outer-training targets. Relative skill is

$$\mathrm{Skill}_{\mathrm{mean}}=1-\frac{\mathrm{SSE}_{\mathrm{model}}}{\mathrm{SSE}_{\mathrm{training\ mean}}}.$$

Its denominator differs from that of pooled R² because each test fold receives its training fold's mean. The second reference uses only scene-center x/y coordinates in EPSG:5186 with the same response transformations, training-only standardization, Ridge grid and nested CV. It represents a limited linear geographic trend, not a substitute for kriging or flexible spatial interpolation. No coordinates enter a representation-model predictor.

# 4. Experimental design

## 4.1. Study area and existing scenes

The study uses the dissertation's 9,000 evaluation scenes in Seoul, South Korea. Their off-grid centers and 500 m square observation windows are unchanged; no new scenes or embeddings were generated. Spatial processing uses EPSG:5186. Windows can extend beyond the administrative boundary and overlap other evaluation windows. The dissertation's separate 1,000-scene validation set served encoder selection and is not substituted for these evaluation scenes.

The encoders were already pretrained on Seoul's unlabeled geographic observations. Consequently, downstream spatial folds hold out target observations from supervised fitting, not previously unseen encoder-pretraining geography. The evaluation concerns within-city, spatially held-out target prediction and some forms of geographic analogy. It does not measure cross-city transfer.

## 4.2. Representation configurations

Table 1 follows the dissertation's current ten-model order. Full contextualization applies relation-aware processing after fusion of all active entity modalities. Partial contextualization first contextualizes semantic/environmental embeddings, then combines them with geographic modalities; it therefore also changes fusion placement. VM-semantic is not a pure semantic encoder, because it retains entity-level environmental background. Likewise, absence of a scene-level raster branch in VM-all does not imply absence of land-cover or DEM information.

**Table 1. Representation configurations.** Position denotes relative position; geometry denotes intrinsic geometry. All scene raster branches use land cover and DEM. Full/partial context refer to the active modalities and placement described above.

{{TABLE1}}

## 4.3. Downstream targets and aggregation

Table 2 describes five data families of substantive outcomes drawn from four source systems. Reference periods differ, and the eleven variables are not statistically independent. In particular, household/population measures and living-population categories share underlying observations. All models within a target use the same aggregated values.

**Table 2. Downstream datasets, support, units and eligible populations.** SGIS observations are privacy-protected released counts; fractional aggregated counts result from areal interpolation. Living-population units are mean hourly persons, not annual sums.

{{TABLE2}}

For extensive grid variables, area-fraction interpolation gives

$$y_i=\sum_j\frac{\operatorname{area}(W_i\cap G_j)}{\operatorname{area}(G_j)}y_j.$$

This assumes uniform distribution within each original cell. Omitted, suppressed and otherwise unavailable cells are not imputed as zero; explicitly released zeros remain observations. Observed partial totals are not inflated to represent the full window.

For intensive observations, the generic rule is

$$y_i=\frac{\sum_j\operatorname{area}(W_i\cap G_j)y_j}{\sum_j\operatorname{area}(W_i\cap G_j)},$$

with sums restricted to valid support and source-specific overlap handling. Land value uses positive KRW/m² observations. The denominator is valid-price support, while coverage compares valid support with the union of cadastral support in the window. Missing-price parcels are distinguished from locations outside supplied parcels. Scenes with unresolved overlapping parcel support exceeding 0.1 m² are excluded; no arbitrary parcel-price priority resolves ambiguity. Invalid geometries were repaired without changing source files.

Living population first aggregates 250 m hourly grid counts spatially, including the prescribed summation of administrative components. It then averages valid scene-hour counts within four annual categories. Daytime includes hourly labels 09:00 through 18:00; nighttime includes the remaining hours. The production calendar treats public holidays as weekend days. Expected category hours are 2,440 weekday daytime, 3,416 weekday nighttime, 1,210 weekend daytime and 1,694 weekend nighttime. Missing observations are not zeros. Eligibility requires at least 90% valid spatial support for each included hour and at least 90% of expected category hours.

ECOSTRESS uses 79 matched acquisitions in 2025. Native 70 m pixel support is retained, with mandatory QA bits 00, cloud mask zero, finite values within the stored contract's valid range and proper NoData handling. An acquisition contributes where at least 50% of a scene's native-CRS area is valid. The target averages accepted acquisition means and requires at least twelve acquisitions spanning all four quarters. This is a mean of available satellite observation times, not a continuously observed annual mean surface temperature. Variable observation time and cloud-related availability remain possible sources of spatial sampling differences; the current descriptive analysis does not estimate a diurnal correction.

## 4.4. Target coverage and selection

Eligibility is a substantive condition on the population to which each result applies. SGIS coverage is evaluated against the supplied grid-lattice support with a conservative 90% observed-area criterion, without inferring a habitable-domain mask from omitted records. Thus, omission and suppression can reduce the eligible population even when a scene lies inside Seoul. Table 3 and Figure 2 retain all 9,000 scene–target combinations rather than silently removing missing rows.

**Table 3. Coverage and eligibility.** Coverage medians are fractions of the source-specific eligible domain; they are not directly interchangeable between grid, parcel and raster targets. For LST the valid acquisition criterion, rather than a universal 90% area requirement, applies.

{{TABLE3}}

{{FIG2}}

The eligible share ranges from 19.4% for housing units to 100% for LST. Selection is geographically structured in the observed data. Using existing descriptors solely as diagnostics, total-population-eligible scenes have median building coverage 0.353 versus 0.097 among ineligible scenes, and median POI density 4,916 versus 836 per km². Workers-eligible scenes similarly have median building coverage 0.341 versus 0.078. These differences directly demonstrate a different observed composition of the eligible population. They do not identify whether suppression, domain coverage or another source-specific process is the sole cause. Prediction metrics therefore cannot be extrapolated unqualified to all 9,000 scenes or all Seoul environments.

## 4.5. Cross-validation and tuning configuration

Table 4 records the shared experimental protocol. It was fixed before inspecting downstream model performance. Different targets retain different numbers of scenes, but each target's models share exactly the same observations and CV roles. Retained outer-training sizes range from 920 to 6,550 under Spatial CV and 1,384 to 7,200 under Random CV; target-specific distributions are supplied in the appendix. All audited inner and outer spatial splits have zero prohibited window overlaps, zero insufficient-gap pairs and zero shared support identifiers. Random splits exhibit overlap and shared support, as documented in the same audit.

**Table 4. Cross-validation and prediction configuration.** Exact tuning ties use the listed deterministic preference; cosine ties use canonical scene IDs.

{{TABLE4}}

{{FIG3}}

# 5. Results

## 5.1. Overall predictive performance and references (RQ1)

Tables 5 and 6 provide all Spatial CV R² values in the same model and target order; Figure 4 presents their shared-scale heatmaps. Across 220 representation–target–predictor combinations, 17 have negative Spatial CV R². FM has positive R² for all eleven targets with each predictor, but is not universally best. It ranks first for four Ridge targets and three k-NN targets, and falls outside the top three for population/households with Ridge and households with k-NN. The presence of a positive FM result must therefore be distinguished from superiority over alternative representations.

**Table 5. Primary Spatial CV: Ridge original-scale pooled OOF R².** Bold denotes the highest observed value in each column. Pop. = total population; WD/WE = weekday/weekend; each column uses the population in Table 2.

{{TABLE5}}

**Table 6. Primary Spatial CV: cosine k-NN original-scale pooled OOF R².** Formatting and populations match Table 5.

{{TABLE6}}

{{FIG4}}

Both FM predictors outperform the training-mean and coordinate-only references for every target (Table 7; Figure 5). The mean reference has negative pooled R² throughout, reflecting differences between training means and each held-out region's outcomes. Coordinate Ridge also has negative R² except for LST (0.065), and is particularly weak for land value (−0.301). These comparisons show that FM contains predictive structure beyond these minimal reference rules in the tested settings. They do not establish superiority over a nonlinear location model, spatial interpolation or a strong task-specific supervised model.

**Table 7. Spatial CV reference and FM comparison (pooled OOF R²).** Mean uses original-scale retained-training means; Coordinates uses transformed-response Ridge on x/y.

{{TABLE7}}

{{FIG5}}

FM's descriptive mean R² across eleven equally weighted targets is 0.345 for Ridge and 0.340 for k-NN. Corresponding mean skills relative to training-fold means are 0.363 and 0.358. These distinct quantities should not be conflated. Mean R² combines different variables and eligible populations; it is a descriptive summary of this target collection, not a new independent test metric. Table 9 retains rank-based and reference-relative summaries to make that weighting explicit.

## 5.2. Target-specific predictive utility (RQ1–RQ2)

**Residential and demographic characteristics.** FM Ridge is substantially stronger for housing units (0.480) than total population (0.178) or households (0.037). Semantic/environmental VMs lead all three residential targets: VM-semantic-context reaches 0.299 for population and 0.521 for housing with Ridge, while VM-semantic reaches 0.153 for households. Under k-NN, VM-semantic leads population (0.241) and households (0.175), and VM-semantic-context leads housing (0.395). These results are compatible with functional and environmental attributes supporting residential distinctions, but they do not isolate building semantics from other entity information. Suppression, restricted eligible populations, response distributions and inverse transformation also differ across these outcomes. The weak household result cannot be assigned entirely to a failure of representation learning.

**Economic activity.** FM leads establishment prediction with both Ridge (0.512) and k-NN (0.459). For workers, FM Ridge reaches 0.630, slightly below FM-context(1/2) at 0.646; VM-semantic has the best k-NN value, 0.525, compared with FM's 0.516. The geographic-only configuration is much weaker, but its contextualized counterpart improves markedly. These comparisons indicate that the geographic form of individual entities alone is insufficient for much of the observed variation in economic activity, whereas semantic/environmental information and some relational configurations retain more useful associations.

**Human activity.** FM's strongest living-population result is weekday daytime: 0.466 with Ridge and 0.367 with k-NN, both best in their comparison. Its nighttime and weekend results are lower. Ridge leaders differ: VM-semantic for weekday nighttime, VM-semantic-context for weekend daytime, and FM for weekend nighttime. Raster-only k-NN leads weekday nighttime (0.296) and weekend nighttime (0.321). Static scene characteristics therefore relate to dynamic presence, but the useful configuration changes with the time category. Differences in coverage, response variability and movement processes remain alternative contributors to the observed ordering.

**Economic value.** FM leads official land value with both predictors, but k-NN is clearly stronger (0.394 versus 0.270). Learned similarity may identify urban environments with comparable valuation characteristics even when their response relationship is not well approximated by a global linear readout. This is an association, not a valuation mechanism. Regional price effects, parcel exclusions, heavy tails and log-response inversion can all affect the result; the very weak coordinate Ridge reference does not rule out nonlinear absolute-location effects.

**Environmental conditions.** RM leads LST with Ridge (0.515 versus FM's 0.469). Its k-NN result is also highest, but only narrowly: 0.50336 versus 0.50252 for FM, a difference of 0.00084. This small gap is not evidence of statistically established superiority. The environmental specialization of RM is consistent with the relevance of land-cover and terrain information to surface temperature, while adding entity information need not improve this particular target. The target remains the mean of sampled acquisition conditions, not continuous annual climate.

**Table 8. Best-performing representation and FM rank by target and predictor.** “Best” refers to observed performance among these ten fixed configurations, not a significance test.

{{TABLE8}}

## 5.3. Descriptive model rankings

FM has the highest mean R² under both probes, but VM-semantic is close (0.335 Ridge; 0.333 k-NN). FM and FM-context(1/2) share a Ridge mean rank of 2.818, despite different strengths across targets. FM's k-NN mean rank is 2.091, compared with 2.636 for VM-semantic. The lowest mean values belong to VM-geographic (0.026 Ridge; 0.035 k-NN), whereas adding geographic contextualization raises them to 0.098 and 0.056. Figure 12 shows how these overall summaries conceal differences among target families.

**Table 9. Equally weighted descriptive summaries across eleven targets.** Rank 1 is best. Differences are mean R² differences from FM under the same probe, the original-scale mean reference, and coordinate Ridge. These are neither pooled multi-target metrics nor independent replicates.

{{TABLE9}}

## 5.4. Architectural contrasts (RQ2)

Table 10 uses the dissertation's actual model A → B directions. ΔR² = R²_B − R²_A, whereas negative ΔRMSE or ΔMAE indicates improvement; full error differences are available in the derived tables. All contrasts are paired on the same target population and outer tests.

**Contextualization (MC1–MC3).** Adding contextualization to VM-all improves Ridge in ten of eleven targets, with mean ΔR² +0.025, but improves k-NN in only four and lowers its mean by 0.013. Thus the same architectural addition can make a target more accessible to a supervised linear probe while making the unchanged cosine neighborhoods less useful. For geographic-only representations, MC2 improves Ridge by +0.072 on average. Establishment R² rises from −0.05617 to 0.26950, workers from 0.00468 to 0.29472, and weekday daytime from 0.02883 to 0.25021. These observations are consistent with spatial organization adding information beyond individual entity geometry and relative position. They do not prove that a specific relation type causes the improvement. MC2 still lowers Ridge performance for four targets.

For semantic/environmental representations, contextualization is less consistently useful. MC3 improves Ridge for five targets and k-NN for two, with mean changes −0.019 and −0.038. Information mixing, redundancy or a mismatch between contrastive neighborhoods and target structure are possible interpretations. Oversmoothing was not measured and is not presented as an established explanation.

**Placement and fusion (MC4–MC5).** Partial contextualization reduces VM-all-context's mean R² by 0.018 with Ridge and 0.023 with k-NN. In the full architecture, its mean Ridge change is small (−0.002), but changes range from −0.158 to +0.111 across targets; the k-NN mean change is −0.043. Consequently, nearly identical average Ridge performance does not imply interchangeable representations. These contrasts alter the order of contextualization and fusion, not one isolated computational operation.

**Additional geographic information (MC6).** Adding relative position and intrinsic geometry after semantic/environmental contextualization lowers mean R² by 0.016 with Ridge and 0.021 with k-NN. Five Ridge and four k-NN targets improve, so additional information is neither uniformly beneficial nor uniformly harmful. Its accessibility depends on the learned integration and predictor.

**Scene-level raster integration (MC7–MC8).** MC7 improves nine targets under each probe, with mean gains +0.043 and +0.023. MC8 improves nine Ridge targets and all eleven k-NN targets, with mean gains +0.027 and +0.044. The k-NN gains in MC8 range from +0.0109 to +0.0732. These results support complementarity between scene-level raster representations and contextualized entity representations for this collection of tasks. They concern raster-branch plus vector–raster fusion additions, not independent causal effects of land cover or DEM. VM-all already contains entity-level environmental background.

**Table 10. Architectural contrasts and average Spatial CV effects.** Improvement counts are out of eleven targets. Full target-specific ΔR² values appear in Figure 6 and the companion CSV; negative error differences denote improvement.

{{TABLE10}}

{{FIG6}}

## 5.5. Ridge versus similarity-based prediction (RQ3)

FM k-NN exceeds FM Ridge for seven targets, including population, households, nighttime activity, weekend daytime activity, land value and LST. Ridge is stronger for housing, establishments, workers and weekday daytime. FM's nearly equal mean R² across probes therefore conceals substantial task-specific differences. Housing favors Ridge by about 0.160, workers by 0.115 and weekday daytime by 0.099, whereas land value favors k-NN by 0.125. Figures 5 and 8 show both the comparative performance and the resulting prediction distributions.

High performance under both probes for economic activity supports both linear accessibility and usable similarity neighborhoods. Stronger k-NN land-value performance suggests useful local relationships in representation space that the linear probe accesses less effectively. Weak performance under both probes for households constrains the demonstrated predictive utility, without establishing that no household-related information exists in the embedding. These are conclusions about the two evaluated readout mechanisms, not exhaustive information tests.

FM's selected spatial k values range from 5 to 100, with median 50 over the 55 outer target–fold combinations. Exponential weighting is selected in 54 combinations and uniform weighting in one; the selected exponential temperatures span 0.025–0.5 with median 0.1. Ridge alpha ranges from 0.0001 to 10,000 with median 10. The broad tuning variation is evidence against forcing one regularization or neighbor configuration on all targets. It is not a post hoc justification for changing the predeclared grids.

{{FIG8}}

Upper-tail underprediction is common. Among FM scenes in each target's highest observed decile, the underprediction fraction ranges from 78.1% to 99.5% for Ridge and 86.0% to 100% for k-NN. For households these fractions are 99.5% and 100%. The pattern is compatible with regression shrinkage, limited extreme analogues and transformed-response estimation, but these mechanisms were not separately identified. Even identity-transformed LST shows upper-tail underprediction, so log inversion cannot explain the entire pattern.

## 5.6. Random versus Spatial CV (RQ4)

FM mean R² decreases by 0.162 for Ridge and 0.387 for k-NN when moving from Random to Spatial CV; the median decreases are 0.137 and 0.387. For cosine k-NN, total population falls from 0.69976 to 0.22829, households from 0.66535 to 0.09498, workers from 0.83593 to 0.51555, land value from 0.78131 to 0.39417, and LST from 0.79535 to 0.50252. Table 11 retains the full target-specific differences rather than reporting only a favorable subset.

The greater k-NN reduction is consistent with its sensitivity to neighborhood availability when nearby and shared-support candidates are removed. It does not establish that the original cosine geometry merely encodes geographic proximity. Both candidate geography and available training size change. Across target folds, mean retained training size falls from approximately 2,695 in Random CV to 2,205 in Spatial CV. The spatial splits have no prohibited support sharing, while random splits contain both window overlap and shared source support. These are different prediction settings, not a controlled experiment isolating one dependence effect.

**Table 11. FM Random versus Spatial CV.** Identical eligible target populations are evaluated in both schemes; retained training observations differ.

{{TABLE11}}

{{FIG7}}

## 5.7. Geographic analogy and prediction errors

FM's mean selected-neighbor distance varies by target from 10.95 to 13.50 km, and the mean per-query proportion of neighbors at least 2 km away ranges from 97.85% to 98.94%. Thus, the evaluated predictions frequently rely on geographically distant analogues. The 2 km measure is a descriptive comparison with the dissertation's Non-local retrieval setting; the downstream experiment did not enforce a 2 km center-distance candidate restriction. Its actual primary exclusion is the 500 m window gap plus support controls.

Greater geographic distance is not uniformly associated with larger error. For workers, the query-level Spearman correlation between mean neighbor distance and absolute error is −0.194, compared with −0.191 for mean cosine similarity and +0.552 for neighbor target dispersion. For land value, the corresponding dispersion–error association is +0.618. These descriptive associations suggest that target heterogeneity within otherwise similar neighborhoods matters, but they are influenced by response scale and query characteristics and are not causal effects.

Figure 9 balances successful and unsuccessful cases using rules fixed for this descriptive analysis: the lowest-error query among the top distance quartile for workers, the lowest-error query among the bottom distance quartile for households, and the highest-error queries among the top similarity or dispersion quartiles for land value and LST. Ties use scene ID. “Nearby” is relative to this spatially separated candidate distribution. These are intentionally illustrative conditional extremes, not representative estimates or evidence selected to establish universal FM superiority. The appendix records every selected query and neighbor.

{{FIG9}}

FM residual Moran's I ranges from 0.417 to 0.724 across the eleven targets and two probes using the existing symmetric binary eight-nearest-neighbor graph. Spatial controls therefore do not eliminate residual spatial structure. Figure 10 shows systematic error patterns at scene centers, and the residual semivariograms remain available in the appendix. Because evaluation windows overlap, these values are exploratory diagnostics without IID significance tests.

{{FIG10}}

## 5.8. Relationship to scene retrieval and representation limitations

The model-level comparison distinguishes validation retrieval of an augmented scene's source identity from geographic resemblance among distinct scenes. Checkpoint hashes match the current model registry before joining these results. Across ten configurations, the Spearman association between validation retrieval loss and mean Spatial CV R² is −0.200 for Ridge and −0.030 for k-NN. Effective rank is also not positively ordered with predictive performance (Spearman −0.345 and −0.309). Neither diagnostic is a reliable standalone downstream ranking criterion in this model set.

Geographic-characteristic alignment shows a different association. Averaging the dissertation's 22 descriptor-specific median Non-local Top-10/Random ratios Q yields Pearson correlations of −0.965 with mean Ridge R² and −0.958 with mean k-NN R²; lower Q represents closer resemblance. Spearman correlations are −0.842 and −0.891. Excluding the two geographic-only configurations in a descriptive sensitivity check leaves Pearson correlations −0.880 and −0.863 across the remaining eight models. The pattern is therefore not attributable solely to those two low-performing configurations, but remains a small, related set of models rather than an independently sampled population. Q also summarizes characteristics drawn from encoder inputs, not independent socioeconomic ground truth. Figure 11 presents these associations without a significance claim.

{{FIG11}}

Existing-space similarity is additionally summarized using centered linear CKA and paired prediction agreement in the derived tables. These are post hoc comparisons of fixed embeddings and predictions, not new training or ranking procedures. They describe how configuration choices alter the representation and readout spaces; they do not establish a unique geographic similarity standard.

Exact duplicate embeddings reveal a concrete ambiguity. Existing Inspector inventories identify 373 scenes with zero buildings, roads and POIs. Each VM configuration maps these scenes to a common vector. The same 373 scenes produce 356 distinct vectors in FM, FM-context(1/2) and RM, leaving 20 scenes in three duplicate groups. VM-semantic and VM-semantic-context have additional nonempty duplicate scenes (171 and 165 respectively). Empty-vector evidence explains the large shared VM group, but does not establish the full cause of the additional semantic duplicates. Raster information distinguishes many empty-vector scenes, although this is not proof that it resolves all target ambiguity.

Target heterogeneity within duplicate groups is important: a deterministic embedding-only predictor cannot distinguish two identical input embeddings **under the same fitted predictor**. OOF predictions may nevertheless differ when the scenes belong to different folds with different trained predictors. Duplicate-scene error comparisons are therefore reported descriptively, without treating variation across OOF fits as evidence that a representation distinguishes identical vectors. Duplicate scenes remain in primary evaluation.

{{FIG12}}

# 6. Discussion

## 6.1. Predictive reuse beyond scene retrieval

RQ1 receives a qualified affirmative answer. Frozen scene embeddings support measurable predictive utility for independently observed outcomes under a spatially separated supervised protocol. The strongest FM results concern workers, establishments, weekday daytime presence and LST, whereas households remain difficult. Exceeding minimal references for every target gives a useful lower benchmark, but the comparison does not establish a universally transferable representation or state-of-the-art prediction. The empirical claim is narrower: the unchanged encoders preserve associations accessible to two simple downstream rules within the studied eligible populations.

This result complements rather than replaces similarity assessment. A predictor can exploit target-specific directions that are not dominant in cosine retrieval, while a similarity neighborhood may preserve geographic characteristics unrelated to a particular response. RQ3 shows that the learned similarity has practical predictive relevance, especially for land value and several activity categories, without making all retrieved relationships equally meaningful. The distinction between representation content, similarity geometry and readout mechanism is necessary to explain why Ridge and k-NN rank configurations differently.

## 6.2. Geographic, semantic and environmental information

The relative weakness of geographic-only representations suggests that morphological resemblance does not by itself determine many socioeconomic outcomes. Environments can share building geometry and relative arrangement while differing in function, intensity of use or population. Semantic attributes and entity-level environmental background can help distinguish such environments, which is consistent with the strong VM-semantic results. However, the comparison changes several modalities together and cannot rank “semantics” as a universally more important geographic property. The specific building, road and POI attributes, environmental context and learned integration all contribute to the configuration.

The best representation also depends on the observation being predicted. RM's strong LST performance and competitive nighttime k-NN results indicate that environmental structure can be sufficient for some associations. FM's higher cross-target average and broader top-three coverage indicate comparatively balanced utility across this target collection. These statements are compatible: adding information broadens potential usefulness but does not ensure that one embedding allocation or similarity geometry is optimal for every task.

## 6.3. Contextualization as a conditional mechanism

RQ2 does not support a blanket recommendation to add contextualization. Its effects depend on the active modalities and predictor. The substantial MC2 gains for economic activity and weekday daytime presence are consistent with the importance of spatial organization when entity information is limited to position and geometry. The contrasting MC1 Ridge gains and k-NN losses suggest that contextualization can change how information is arranged, not simply increase or decrease its total utility.

The less favorable semantic/environmental results admit several hypotheses: existing attributes may already encode correlated context; relational mixing may emphasize characteristics useful for contrastive identity but less useful for the target; or entity-specific distinctions may become harder for a particular probe to recover. These explanations remain hypotheses because no direct information-flow, oversmoothing or multi-seed mechanism experiment was conducted. Independently trained parameters, seeds and selected epochs further constrain causal attribution.

## 6.4. Complementarity of vector and raster representations

MC7 and MC8 provide the clearest positive package-level evidence for adding scene raster information. In particular, all eleven MC8 k-NN comparisons improve, indicating more target-useful cosine neighborhoods after scene-level raster integration in the fully contextualized architecture. The distinction between entity-level environmental background and scene-level raster observations is essential: the latter can cover places where no vector entities exist and retain distributed environmental structure beyond sampled entity supports. The duplicate-scene diagnostic directly demonstrates one such representational difference.

Nevertheless, FM does not dominate RM for LST, nor semantic VMs for residential targets. Fusion creates a representation of several geographic dimensions under one contrastive objective; it does not allocate information separately for each downstream task. The observed complementarity is consequently evidence about the tested configurations and targets, not proof that indiscriminate modality addition always improves representation quality or that LC and DEM have separately identified effects.

## 6.5. Spatial dependence and the meaning of generalization

RQ4 emphasizes that a favorable Random CV result is conditional on a less separated prediction setting. Static environments can retain spatial structure even without absolute coordinates as predictor inputs. Nearby windows also share observations through their supports. Removing those candidates and buffering the test region changes the task and often reduces performance, particularly for a neighbor-based predictor. This reduction should be interpreted as a limit on the demonstrated prediction setting rather than simply a defect in the encoder.

The current test is more demanding than unbuffered local interpolation but remains within a city already observed by the unsupervised encoders. It is not encoder transfer to a geographically unseen pretraining region, and it does not establish cross-city generalization. The positive residual Moran's I values also show that blocking and support exclusion do not eliminate all dependence. Predictive uncertainty and regional failure analysis would require additional designs beyond the present descriptive comparisons.

## 6.6. Implications for spatial scene similarity

The downstream results support the dissertation's problem-driven perspective: scene similarity is shaped by the information preserved in a representation and the purpose for which that representation is used. Configuration-dependent target rankings, conditional contextualization gains and disagreement between linear and similarity-based probes all provide empirical examples. The strong association with geographic-characteristic resemblance further connects retrieval interpretation with predictive reuse, while weak associations with validation identity retrieval warn against treating one pretraining diagnostic as a universal utility score.

These findings do not completely establish a theoretical account of geographic similarity. The targets represent a limited range of correlated Seoul phenomena, and the evaluated architectures share a research lineage. A defensible conclusion is that geographic similarity has several empirically consequential dimensions in these representations. Choosing a scene encoder therefore requires specifying which characteristics and downstream uses matter, rather than assuming a single invariant ordering of geographic resemblance.

## 6.7. Limitations and future research

**Coverage and privacy.** SGIS eligibility covers approximately 19–29% of the scene pool, living-population eligibility approximately 34–43%, and land value 35%. The observed descriptor differences between eligible and ineligible populations restrict the scope of every metric. Privacy-protected releases, suppressed observations and omitted cells are distinct from true zero. More complete validation sources could clarify performance outside the retained urban environments; thresholds were not relaxed after observing results.

**Spatial support and aggregation.** Areal interpolation assumes within-cell uniform counts. Window placement and size can alter the mixture of observations, creating spatial-support mismatch and modifiable areal unit concerns. Parcel overlap exclusions avoid arbitrary valuation but further restrict coverage. LST averages valid acquisition means with heterogeneous timing and cloud availability. These limitations are properties of the target construction and are not removed by a strong prediction result.

**Temporal mismatch.** Downstream sources refer to 2024–2026. Encoder inputs include buildings dated 9 May 2026, roads 12 June 2026, POIs 25 May 2026 and land cover 13 November 2025; the cited 23 September 2014 SRTM date is a release date, not a universal terrain observation date. The evaluation is cross-sectional association across heterogeneous observation periods, not temporal forecasting or temporal generalization.

**Response and predictor choice.** Log-response inversion does not estimate the original-scale conditional mean directly. Upper-tail underprediction is observed, but no alternative transform, smearing correction or clipping was introduced after seeing the results. Ridge and cosine k-NN are deliberately limited probes. Original-scale regression, nonlinear kernels, boosted trees, shallow heads and task-specific fine-tuning are possible future tests, not results of this report.

**Training and statistical uncertainty.** Each representation configuration comes from a selected training run rather than replicated encoder seeds. Model-specific parameter counts and selected epochs differ. Small R² gaps, including the RM–FM LST k-NN difference, are not established superiority. Fold-wise metrics expose variability but do not substitute for repeated representation training. No naive individual-scene bootstrap or IID significance test is used, because evaluation windows and residuals remain dependent.

**External validity and baselines.** No new city, stronger location/interpolation baseline, handcrafted prediction model or external representation architecture was fitted. The comparison therefore cannot establish state-of-the-art performance, encoder transferability or comprehensive source-removal effects. Broader external evaluation would need independent cities and periods, stronger task-specific comparators and explicit uncertainty designs. These are future research directions; the frozen experiment was not modified during report preparation.

# 7. Conclusion

Frozen spatial scene representations contain predictive information useful beyond the retrieval task for which their similarity geometry was evaluated. Under buffered Spatial CV, FM reaches R² 0.630 for workers and 0.512 for establishments with Ridge, and 0.503 for LST and 0.394 for land value with cosine k-NN. It exceeds the two minimal references for every target, yet leads only seven of the twenty-two target–probe comparisons. RQ1 therefore supports predictive reuse within the eligible study populations, while RQ2 establishes target-dependent configuration differences rather than universal FM superiority.

Contextualization is conditionally useful: its largest economic-activity improvements occur in geographic-only representations, whereas semantic/environmental configurations show less consistent gains. Scene-level raster integration improves all eleven MC8 k-NN comparisons, and raster information distinguishes many otherwise identical empty-vector scenes. RQ3 supports the practical use of learned scene similarity for geographic analogy, while its successes and failures show that similarity is not an unrestricted substitute for target knowledge. RQ4 reveals substantial sensitivity to spatial separation, especially for k-NN. Restricted coverage, cross-sectional timing, overlapping observations and within-Seoul pretraining remain central limits. The findings motivate purpose-specific representation evaluation, not a claim of general-purpose or cross-city predictive competence.

**Table 12. Research questions and empirical answers.**

{{TABLE12}}

# References

::: {#refs}
:::

# Appendix A. Full errors, fold results and tuning

Tables A1–A4 give Spatial CV RMSE and MAE in original target units. Raw values across columns should not be compared as a common scale. Full original/transformed metrics, fold-wise metrics and all selected alpha/k/weight/temperature combinations accompany this report as CSV tables. Target-specific fold counts and random overlap/support diagnostics remain separate from performance tables.

{{APPENDIX_ERRORS}}

# Appendix B. Descriptive coverage, duplicate and analogy diagnostics

{{SUPPLEMENTARY_FIGURES}}

The existing-descriptor eligibility summaries compare observed populations without adding descriptors to the predictors. Duplicate groups are matched by canonical scene ID; their target variance and conditional prediction errors remain descriptive. The same-window/target observations are shared across representations, so a difference in model performance is not a difference in target aggregation.

{{ANALOGY_TABLE}}

# Appendix C. Provenance, numerical validation and claim boundaries

This manuscript was created from the completed Phase 1 and Phase 2 artifacts. The dissertation authority is reduced commit `886bc412db8f4046bcc3e4b912e4e4d6f3e7144c`; implementation provenance is `94081aac4af8c3542cef9675dadc331fe77645d4` plus the recorded working-tree runtime/report implementations. Historical ablation execution snapshots preserve model training provenance independently of current HEAD. No model fitting, new inference, target reconstruction, CV change or dissertation editing was performed for this report.

The independent numerical audit recalculated 3,388 metric values over 484 experiment/reference combinations and 1,630,772 OOF rows. The largest absolute discrepancy from recorded metrics was 4.66 × 10⁻¹⁰, attributable to floating-point recomputation/CSV precision and within the declared tolerance. Scene populations, unique OOF keys, saved fold IDs and residual identities were verified. Figures and tables derive from these reconciled metrics. A separate claim matrix distinguishes direct observations, descriptive associations and explicitly unverified interpretations.

The bibliography is drawn from the current dissertation records. The Roberts and Valavi references were additionally checked against publisher pages. The CaLLiPer reference uses the actual `Wang_et.al_2025a` record; `Wang_et.al_2025` is a different building-pattern paper and is not substituted. Local artifact paths and hashes are listed in the companion manifests rather than used as the main scientific narrative.

{{ARTIFACT_LINKS}}
"""
# Raw string keeps LaTeX intact; reduce deliberately escaped backslashes once.
body = body.replace("\\\\", "\\")
replacements = {f"FIG{i}": pic(i) for i in range(1, 13)}
replacements.update(
    TABLE1=table(config),
    TABLE2=tabfile("Table_2_datasets"),
    TABLE3=tabfile(
        "Table_3_coverage",
        [
            "target",
            "eligible",
            "proportion",
            "coverage_median",
            "eligible_coverage_median",
            "temporal_coverage_median",
        ],
        {
            "target": "Target",
            "eligible": "n",
            "proportion": "Share",
            "coverage_median": "Median spatial coverage",
            "eligible_coverage_median": "Eligible median",
            "temporal_coverage_median": "Median temporal coverage",
        },
    ),
    TABLE4=tabfile("Table_4_protocol"),
    TABLE5=heat_table(5),
    TABLE6=heat_table(6),
    TABLE7=table(ref),
    TABLE8=table(best),
    TABLE9=table(over),
    TABLE10=table(directions),
    TABLE11=table(fmcv),
    TABLE12=tabfile("Table_12_research_questions"),
)
errs = []
for i, (p, metric) in enumerate(
    [("ridge", "rmse"), ("cosine_knn", "rmse"), ("ridge", "mae"), ("cosine_knn", "mae")], 1
):
    d = pd.read_csv(A / "tables" / f"APPENDIX_{p}_{metric}.csv")
    d.columns = ["Model"] + SHORT
    errs.append(f"**Table A{i}. {p} — {metric.upper()}, Spatial CV.**\n\n" + table(d, 2))
replacements["APPENDIX_ERRORS"] = "\n\n".join(errs)
replacements["SUPPLEMENTARY_FIGURES"] = "\n\n".join(
    f"![Figure S{q['number']}. {q['caption']}]({q['png']})" for q in FIG if q["supplementary"]
)
cases = pd.read_csv(A / "tables/ANALOGY_CASE_SELECTION.csv")
replacements["ANALOGY_TABLE"] = (
    "**Table B1. Selected analogy cases.** Scene IDs and all selected neighbors are retained in `SELECTED_ANALOGY_CASES.parquet`.\n\n"
    + table(
        cases[
            [
                "case_type",
                "target_id",
                "scene_id",
                "observed",
                "predicted",
                "residual",
                "k",
                "mean_distance",
            ]
        ]
    )
)
replacements["ARTIFACT_LINKS"] = "\n\n".join(
    f"- [{name}]({path})"
    for name, path in [
        ("Verified metrics", A / "tables/VERIFIED_POOLED_METRICS.csv"),
        ("Full table directory", A / "tables"),
        ("Metric reconciliation", A / "validation/METRIC_RECONCILIATION.csv"),
        ("Scientific claim audit", A / "validation/SCIENTIFIC_CLAIM_AUDIT.csv"),
        ("Report validation", A / "validation/REPORT_VALIDATION.json"),
        ("OOF predictions", root() / "phase2c/predictions/OOF_PREDICTIONS.parquet"),
        ("Input hash manifest", A / "manifest/INPUT_HASHES.json"),
    ]
)
for key, value in replacements.items():
    body = body.replace("{{" + key + "}}", value)
assert "{{" not in body
front = f'''---
title: "{TITLE}"
subtitle: "Supplementary research report for dissertation defense"
author: ""
date: "{NOW:%d %B %Y}"
lang: en-US
---

# Abstract {{.unnumbered}}

{abstract}

**Keywords:** spatial scene representation; self-supervised contrastive learning; geographic analogy; frozen embeddings; spatial cross-validation; downstream prediction.

'''
source = A / "manuscript/report_source.md"
source.write_text(front + body)
write_json(
    A / "manifest/MANUSCRIPT_PATHS.json",
    dict(
        prefix=PREFIX,
        academic_report=str(REPO / "reports" / f"{PREFIX}_downstream_prediction_academic_report.md"),
        korean_summary=str(REPO / "reports" / f"{PREFIX}_downstream_prediction_korean_summary.md"),
        defense_brief=str(REPO / "reports" / f"{PREFIX}_downstream_prediction_defense_brief.md"),
        abstract_words=len(abstract.split()),
        source=str(source),
    ),
)
print("MANUSCRIPT WRITTEN", len(body.split()), "words including tables")
