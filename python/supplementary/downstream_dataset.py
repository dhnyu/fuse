"""Raw provenance and Phase 2A acceptance. No model fitting."""

from supplementary.downstream_common import *
import time


def source_manifest():
    r = root()
    rows = []
    base = DATA / "downstream_data"
    start = time.time()
    for family in ["grid_statistics", "livingpopulation", "official_landvalue", "ECOSTRESS"]:
        for p in sorted((base / family).rglob("*")):
            if p.is_file():
                rows.append(
                    dict(
                        source_family=family,
                        path=str(p),
                        bytes=p.stat().st_size,
                        mtime_ns=p.stat().st_mtime_ns,
                        sha256=sha(p),
                    )
                )
    pd.DataFrame(rows).to_csv(r / "manifest/SOURCE_MANIFEST.csv", index=False)
    return receipt(
        "source_manifest",
        [r / "manifest/SOURCE_MANIFEST.csv"],
        dict(
            elapsed_seconds=time.time() - start,
            source_bytes=sum(x["bytes"] for x in rows),
            encoder_input_overlap=False,
            independence_evidence="encoder contracts contain B/R/P/LC/DEM only; external SGIS/living/official-land-value/ECOSTRESS target sources not used in selected encoder input configurations",
        ),
    )


def dataset_acceptance():
    r = root()
    ss = scene()
    contracts = yaml.safe_load((r / "contracts/TARGET_CONTRACTS.yaml").read_text())["contracts"]
    h = pd.read_csv(r / "contracts/TARGET_CONTRACT_HASHES.csv").set_index("target_id").source_contract_hash
    families = ["sgis", "living_population", "official_land_value", "ecostress_lst"]
    raw = pd.concat(
        [pd.read_parquet(r / f"phase2a/targets/{f}.parquet") for f in families], ignore_index=True
    )
    assert not raw.duplicated(["scene_id", "target_id"]).any()
    assert set(raw.target_id) == set(TARGETS)
    full = (
        pd.MultiIndex.from_product([ss.scene_id, TARGETS], names=["scene_id", "target_id"])
        .to_frame(index=False)
        .merge(raw, on=["scene_id", "target_id"], how="left", validate="one_to_one")
    )
    full["eligible"] = full.eligible.fillna(False).astype(bool)
    full["missing_reason"] = full.missing_reason.fillna("outside_source_domain")
    full.loc[full.eligible, "missing_reason"] = ""
    cmap = {c["target_id"]: c for c in contracts}
    for field in ["unit", "reference_period"]:
        full[field] = full.target_id.map({k: v[field] for k, v in cmap.items()})
    full["source_contract_hash"] = full.target_id.map(h)
    assert (
        len(full) == 99000
        and full[full.eligible].value.notna().all()
        and np.isfinite(full.loc[full.eligible, "value"]).all()
    )
    assert (full.loc[full.eligible & full.target_id.eq("official_land_value"), "value"] > 0).all()
    assert (
        full.loc[full.eligible & ~full.target_id.isin(["official_land_value", "ecostress_lst"]), "value"]
        >= 0
    ).all()
    assert (full.loc[~full.eligible, "missing_reason"].str.len() > 0).all()
    summary = []
    for t, d in full.groupby("target_id", sort=False):
        e = d[d.eligible]
        assert len(e) == e.scene_id.nunique()
        if len(e):
            assert np.isfinite(transform(e.value, t)).all()
        summary.append(
            dict(
                target_id=t,
                scenes=len(d),
                eligible_scenes=len(e),
                ineligible_scenes=len(d) - len(e),
                min_value=e.value.min() if len(e) else np.nan,
                max_value=e.value.max() if len(e) else np.nan,
                status="PASS WITH DOCUMENTED LIMITATIONS" if len(e) > 0 else "BLOCKED",
                limitations="areal interpolation; privacy-protected release; >=90% observed lattice support"
                if t in TARGETS[:5]
                else ">=90% scene-hour spatial and >=90% period temporal coverage; mixed study years"
                if t in TARGETS[5:9]
                else "ambiguous parcel overlap >0.1m2 scenes excluded; >=90% valid union-price support"
                if t == "official_land_value"
                else "mean of sampled acquisition times; >=50% area, >=12 acquisitions, all quarters",
            )
        )
    parquet(r / "phase2a/targets/scene_target.parquet", full)
    parquet(
        r / "phase2a/targets/target_population.parquet",
        full.loc[full.eligible, ["scene_id", "target_id", "value", "source_contract_hash"]],
    )
    pd.DataFrame(summary).to_csv(r / "phase2a/qc/TARGET_ACCEPTANCE.csv", index=False)
    pd.DataFrame(summary).to_csv(r / "phase2a/coverage/TARGET_ELIGIBILITY_SUMMARY.csv", index=False)
    full.groupby(["target_id", "missing_reason"], dropna=False).size().rename(
        "scene_count"
    ).reset_index().to_csv(r / "phase2a/coverage/TARGET_MISSINGNESS_SUMMARY.csv", index=False)
    full.groupby("target_id")[
        ["spatial_coverage_full_window", "spatial_coverage_eligible_domain", "temporal_coverage"]
    ].agg(["min", "median", "max"]).to_csv(r / "phase2a/coverage/TARGET_COVERAGE_SUMMARY.csv")
    # Independent SGIS vector oracle against existing source weights and observations.
    oracle = []
    for t in TARGETS[:5]:
        g = pd.read_parquet(r / f"phase2a/source_support/{t}.parquet")
        g["term"] = g.value * g.overlap_area / g.source_area
        v = g.groupby("scene_id").term.sum(min_count=1)
        q = full[full.target_id == t].set_index("scene_id").value
        common = q.index.intersection(v.index)
        delta = (q.loc[common] - v.loc[common]).abs().max()
        assert delta < 1e-6
        oracle.append(dict(target_id=t, max_absolute_error=delta))
    pd.DataFrame(oracle).to_csv(r / "phase2a/qc/INDEPENDENT_AGGREGATION_ORACLE.csv", index=False)
    # Timestamp uniqueness, quarters, and full daily materialization.
    days = list((r / "phase2a/coverage/living_days").glob("*.parquet"))
    assert len(days) == 365
    acqs = list((r / "phase2a/coverage/lst_acquisitions").glob("*.parquet"))
    assert len(acqs) == 79
    expected = pd.read_csv(r / "phase2a/qc/living_expected_hours.csv")
    assert dict(zip(expected.target_id, expected.N)) == dict(
        weekday_daytime=2440, weekday_nighttime=3416, weekend_daytime=1210, weekend_nighttime=1694
    )
    files = [
        r / "phase2a/targets/scene_target.parquet",
        r / "phase2a/targets/target_population.parquet",
        r / "phase2a/qc/TARGET_ACCEPTANCE.csv",
        r / "contracts/TARGET_CONTRACTS.yaml",
        r / "manifest/SOURCE_MANIFEST.csv",
    ]
    result = receipt(
        "phase2a",
        files,
        dict(
            rows=99000,
            targets=11,
            accepted_targets=[q["target_id"] for q in summary if q["status"] != "BLOCKED"],
            daily_files=365,
            lst_acquisitions=79,
        ),
    )
    write_json(r / "phase2a/DATASET_MANIFEST.json", json.load(open(result)))
    print(
        pd.DataFrame(summary)[["target_id", "eligible_scenes", "status"]].to_string(index=False), flush=True
    )
    return result
