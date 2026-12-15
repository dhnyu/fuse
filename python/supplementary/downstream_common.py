"""Supplementary Phase 2 protocol, authorized 2026-11-30.
Scene geometry: dissertation §4.1; model contrasts: §4.4, MC1–MC8.
Frozen probes and nested CV follow the user Phase 2 specification, not old P11.
"""

from pathlib import Path
import os, json, hashlib, datetime, subprocess
import numpy as np
import pandas as pd
import yaml

REPO = Path("/members/dhnyu/fuse")
DATA = Path("/mnt/hdd002/dhnyu/fusedata")
AUDIT = DATA / "analysis_data/downstream_prediction_audit/20261130_phase1"
TARGETS = [
    "total_population",
    "households",
    "housing_units",
    "establishments",
    "workers",
    "weekday_daytime",
    "weekday_nighttime",
    "weekend_daytime",
    "weekend_nighttime",
    "official_land_value",
    "ecostress_lst",
]
LABELS = [
    "Total population",
    "Households",
    "Housing units",
    "Establishments",
    "Workers",
    "Weekday daytime population",
    "Weekday nighttime population",
    "Weekend daytime population",
    "Weekend nighttime population",
    "Official land value",
    "Land surface temperature",
]


def config():
    return yaml.safe_load((REPO / "config/downstream_prediction.yml").read_text())


def root():
    return Path(config()["output_root"])


def stamp():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=9))).isoformat()


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(b)
    return h.hexdigest()


def digest(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, default=str).encode()).hexdigest()


def write_json(p, x):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".staging")
    tmp.write_text(json.dumps(x, indent=2, default=str, allow_nan=False) + "\n")
    tmp.replace(p)


def parquet(p, d):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".staging")
    d.to_parquet(tmp, index=False)
    tmp.replace(p)


def receipt(stage, files, extra=None):
    x = {
        "stage": stage,
        "time": stamp(),
        "files": [{"path": str(p), "sha256": sha(p), "bytes": Path(p).stat().st_size} for p in files],
        **(extra or {}),
    }
    p = root() / "manifest" / f"{stage}.json"
    write_json(p, x)
    return p


def scene():
    return pd.read_csv(root() / "manifest/scenes.csv")


def models():
    return pd.read_csv(root() / "manifest/models.csv")


def transform(y, t):
    return (
        np.asarray(y) if t == "ecostress_lst" else np.log(y) if t == "official_land_value" else np.log1p(y)
    )


def inverse(u, t):
    with np.errstate(over="ignore", invalid="ignore"):
        return (
            np.asarray(u)
            if t == "ecostress_lst"
            else np.exp(u)
            if t == "official_land_value"
            else np.expm1(u)
        )


def initialize():
    r = root()
    for d in [
        "manifest",
        "contracts",
        "phase2a/targets",
        "phase2a/source_support",
        "phase2a/coverage",
        "phase2a/qc",
        "phase2a/figures",
        "phase2b/folds",
        "phase2b/exclusions",
        "phase2b/leakage_audit",
        "phase2b/qc",
        "phase2b/figures",
        "phase2c/predictions",
        "phase2c/metrics",
        "phase2c/tuning",
        "phase2c/neighbors",
        "phase2c/ablation",
        "phase2c/residuals",
        "phase2c/figures",
        "phase2c/qc",
        "evidence",
        "logs",
        "checkpoints",
        "resources",
        "staging",
    ]:
        (r / d).mkdir(parents=True, exist_ok=True)
    states = {}
    for repo in [REPO, Path("/members/dhnyu/dhnyu-masters-dissertation")]:
        states[str(repo)] = {
            k: subprocess.check_output(["git", "-C", str(repo), *v], text=True)
            for k, v in {
                "head": ["rev-parse", "HEAD"],
                "branch": ["branch", "--show-current"],
                "status": ["status", "--porcelain=v1"],
                "diff": ["diff", "--stat"],
            }.items()
        }
    write_json(r / "evidence/repository_before.json", states)
    ms = pd.read_csv(AUDIT / "MODEL_REGISTRY.csv")
    ms = ms[ms.model_status == "FINAL"].copy()
    ss = pd.read_csv(AUDIT / "evidence/evaluation_scenes.csv")
    assert ss.scene_id.is_unique and len(ss) == 9000 and len(ms) == 10
    bindings = []
    for m in ms.itertuples():
        assert sha(m.embedding_path) == m.embedding_sha256 and sha(m.checkpoint_path) == m.checkpoint_sha256
        ids = pd.read_csv(m.scene_ids_path)
        x = np.load(m.embedding_path, allow_pickle=False)
        assert x.shape == (9000, 256) and ids.scene_id.is_unique
        assert np.isfinite(x).all() and np.max(abs(np.linalg.norm(x.astype(float), axis=1) - 1)) < 1e-6
        b = ids[["scene_id"]].copy()
        b["embedding_row_index"] = np.arange(len(b))
        b = ss[["scene_id"]].merge(b, on="scene_id", validate="one_to_one")
        assert len(b) == 9000
        for k, v in dict(
            model_id=m.model_id,
            display_name=m.display_name,
            checkpoint_hash=m.checkpoint_sha256,
            embedding_hash=m.embedding_sha256,
            dimension=256,
            normalization="existing_L2_online_pre_head",
        ).items():
            b[k] = v
        bindings.append(b)
    ms.to_csv(r / "manifest/models.csv", index=False)
    ss.to_csv(r / "manifest/scenes.csv", index=False)
    parquet(r / "manifest/model_binding.parquet", pd.concat(bindings))
    support = {
        t: ("SGIS" if i < 5 else "living_population" if i < 9 else "land_value" if i == 9 else "ECOSTRESS")
        for i, t in enumerate(TARGETS)
    }
    contracts = []
    for t, label in zip(TARGETS, LABELS):
        fam = support[t]
        grid = fam in ["SGIS", "living_population"]
        period = "2024" if fam == "SGIS" else "2026-01" if fam == "land_value" else "2025"
        c = dict(
            target_id=t,
            display_name=label,
            original_source=fam,
            reference_period=period,
            unit="Kelvin"
            if fam == "ECOSTRESS"
            else "KRW/m2"
            if fam == "land_value"
            else "mean hourly persons"
            if fam == "living_population"
            else "privacy-protected released count",
            source_root=str(
                DATA
                / "downstream_data"
                / dict(
                    SGIS="grid_statistics",
                    living_population="livingpopulation",
                    land_value="official_landvalue",
                    ECOSTRESS="ECOSTRESS",
                )[fam]
            ),
            original_crs="EPSG:5179" if grid else "EPSG:5186" if fam == "land_value" else "EPSG:32652",
            spatial_support="original grid cells"
            if grid
            else "original cadastral polygons"
            if fam == "land_value"
            else "original acquisition pixels",
            original_resolution_m=100
            if fam == "SGIS"
            else 250
            if fam == "living_population"
            else 70
            if fam == "ECOSTRESS"
            else None,
            source_identifier="SPO_NO_CD"
            if grid
            else "parcel A0 / 고유번호"
            if fam == "land_value"
            else "acquisition timestamp + cell index",
            variable_definition=label,
            spatial_aggregation="overlap/source_area weighted sum assuming within-cell uniform counts"
            if grid
            else "valid-support area-weighted mean",
            temporal_aggregation="mean valid scene-hours; 09..18 daytime; holidays treated as weekend"
            if fam == "living_population"
            else "equal mean of accepted acquisition means, not continuously observed annual mean"
            if fam == "ECOSTRESS"
            else "none",
            privacy_suppression_policy="unavailable; never zero or reconstructed",
            missing_value_policy="explicit missing with reason; no extrapolation or zero imputation",
            true_zero_policy="retain explicit nonnegative released zero; land price must be positive",
            coverage_denominator="full scene area within original geometry lattice; no inferred habitable-domain mask"
            if grid
            else "cadastral union support within scene"
            if fam == "land_value"
            else "scene area in native raster CRS",
            spatial_threshold=0.5 if fam == "ECOSTRESS" else 0.9,
            temporal_threshold=0.9 if fam == "living_population" else None,
            minimum_acquisitions=12 if fam == "ECOSTRESS" else None,
            all_quarters=fam == "ECOSTRESS",
            boundary_handling="no extrapolation; preserve full-window and source-domain coverage separately; outside supplied source coverage remains missing",
            source_overlap_handling="same-ID identical geometry deduplicated; conflicting IDs fail; distinct valid parcel overlaps >0.1m2 make affected scene ineligible"
            if fam == "land_value"
            else "same-ID identical grid geometry deduplicated; conflicting geometry rejected",
            eligibility="finite value and coverage gates; positive price; no unresolved parcel overlap",
            missing_reason_codes=[
                "outside_source_domain",
                "omitted_source_cell",
                "suppressed_or_nonnumeric",
                "negative_or_invalid",
                "insufficient_spatial_coverage",
                "insufficient_temporal_coverage",
                "insufficient_acquisitions",
                "missing_quarter",
                "ambiguous_parcel_overlap",
            ],
            transform="identity" if fam == "ECOSTRESS" else "log" if fam == "land_value" else "log1p",
            negative_prediction_policy="direct inverse only; count negatives/nonfinite; no clipping",
            source_provenance="Phase1 verified source codebooks/contracts, raw files rehashed in production; not encoder B/R/P/LC/DEM input",
            numerical_tolerance_m2=0.1,
        )
        if fam == "SGIS":
            c["variable_code"] = ["to_in_001", "to_ga_001", "to_ho_001", "to_fa_010", "to_em_020"][
                TARGETS.index(t)
            ]
        contracts.append(c)
    (r / "contracts/TARGET_CONTRACTS.yaml").write_text(
        yaml.safe_dump(
            {
                "version": 1,
                "frozen_at": stamp(),
                "authority": "user Phase 2 2026-11-30",
                "contracts": contracts,
            },
            sort_keys=False,
            allow_unicode=True,
        )
    )
    pd.DataFrame(
        [dict(target_id=c["target_id"], source_contract_hash=digest(c)) for c in contracts]
    ).to_csv(r / "contracts/TARGET_CONTRACT_HASHES.csv", index=False)
    write_json(
        r / "contracts/PREDICTION_CONTRACT.json",
        dict(
            alphas=[10.0**i for i in range(-6, 7)],
            knn_k=[1, 3, 5, 10, 20, 30, 50, 100],
            taus=[0.025, 0.05, 0.1, 0.2, 0.5],
            objective="pooled original-scale inner RMSE",
            ridge_tie="larger alpha",
            knn_tie="uniform then larger k then larger tau",
            cosine_tie="exact float64 similarity then ascending scene_id",
            spatial_block_m=4000,
            window_buffer_m=500,
            outer_folds=5,
            inner_folds=5,
            seed=20261130,
            min_outer_train=500,
            min_outer_test=100,
            min_inner_train=250,
            min_inner_validation=50,
            training_only_scaling=True,
            knn_scaling=False,
        ),
    )
    return receipt(
        "initialization",
        [
            r / "manifest/models.csv",
            r / "manifest/model_binding.parquet",
            r / "contracts/TARGET_CONTRACTS.yaml",
            r / "contracts/PREDICTION_CONTRACT.json",
        ],
    )
