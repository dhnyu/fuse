"""Phase 2B shared CV. User §§14–22; no prediction/selection information used."""

from supplementary.downstream_common import *
from scipy import sparse
from scipy.spatial import cKDTree
from shapely.geometry import box


def support_matrix(target, ss):
    r = root()
    base = r / "phase2a/source_support"
    if target in TARGETS[:5]:
        g = pd.read_parquet(base / f"{target}.parquet")
        g = g[g.valid_support]
    elif target in TARGETS[5:9]:
        g = pd.read_parquet(base / "living_population.parquet")
    elif target == "official_land_value":
        g = pd.concat(
            [
                pd.read_parquet(p, columns=["scene_id", "source_id", "valid_support"])
                for p in sorted((base / "land_chunks").glob("*.parquet"))
            ]
        )
        g = g[g.valid_support]
    else:
        g = pd.read_parquet(base / "lst_pixels.parquet")
    # Grid/pixel spatial superset is deliberately conservative for temporal sources:
    # disjoint base cells prove disjoint acquisition-pixel and grid-hour IDs.
    codes, unique = pd.factorize(g.source_id.astype(str), sort=True)
    rows = (
        ss.scene_id.get_indexer(g.scene_id)
        if isinstance(ss.scene_id, pd.Index)
        else pd.Index(ss.scene_id).get_indexer(g.scene_id)
    )
    assert (rows >= 0).all()
    m = sparse.coo_matrix(
        (np.ones(len(g), dtype=np.int8), (rows, codes)), shape=(len(ss), len(unique))
    ).tocsr()
    m.data[:] = 1
    return m


def geometry_graph(ss):
    xy = ss[["center_x", "center_y"]].to_numpy()
    pairs = cKDTree(xy).query_pairs(1000, p=np.inf, output_type="ndarray")
    d = abs(xy[pairs[:, 0]] - xy[pairs[:, 1]])
    gap = np.maximum(d - 500, 0)
    dist = np.linalg.norm(gap, axis=1)
    near = pairs[dist < 500]
    over = pairs[(d[:, 0] < 500) & (d[:, 1] < 500)]

    def mat(p):
        return sparse.coo_matrix(
            (np.ones(2 * len(p), np.int8), (np.r_[p[:, 0], p[:, 1]], np.r_[p[:, 1], p[:, 0]])),
            shape=(len(ss), len(ss)),
        ).tocsr()

    return mat(near), mat(over)


def excluded_split(candidates, test, geo, support, spatial=True):
    candidates = np.asarray(candidates, dtype=int)
    test = np.asarray(test, dtype=int)
    buf = np.asarray(geo[:, test].sum(axis=1)).ravel() > 0
    cols = np.unique(support[test].indices)
    shared = np.asarray(support[:, cols].sum(axis=1)).ravel() > 0
    train = candidates[~buf[candidates] & ~shared[candidates]] if spatial else candidates
    return (
        train,
        candidates[buf[candidates]],
        candidates[~buf[candidates] & shared[candidates]],
        int(shared[candidates].sum()),
        len(np.intersect1d(support[train].indices, support[test].indices)),
    )


def cv_target(t, ss, master, geo, overlap, table):
    r = root()
    ids = pd.Index(ss.scene_id)
    blocks = master.block_id
    outerrows = []
    innerrows = []
    exrows = []
    audit = []
    counts = []
    distrows = []
    verdicts = []
    df = table[table.target_id == t].set_index("scene_id").reindex(ids)
    elig = np.flatnonzero(df.eligible.to_numpy())
    ys = df.value.to_numpy()
    support = support_matrix(t, ss)
    splits = {"target_id": t, "scene_ids_hash": sha(r / "manifest/scenes.csv"), "schemes": {}}
    target_ok = True
    issues = []
    for scheme in ["spatial", "random"]:
        of = (
            master.spatial_fold_candidate.to_numpy()
            if scheme == "spatial"
            else master.random_fold_diagnostic.to_numpy()
        )
        splits["schemes"][scheme] = []
        for f in range(5):
            test = elig[of[elig] == f]
            candidate = elig[of[elig] != f]
            tr, buf, src, nshared, sharedret = excluded_split(
                candidate, test, geo, support, scheme == "spatial"
            )
            badarea = int(overlap[tr][:, test].sum())
            badgap = int(geo[tr][:, test].sum())
            ok = (
                len(tr) >= 500
                and len(test) >= 100
                and np.var(ys[tr]) > 0
                and (scheme == "random" or (sharedret == 0 and badarea == 0 and badgap == 0))
            )
            if not ok:
                target_ok = False
                issues.append(f"{scheme} outer{f}: train={len(tr)},test={len(test)}")
            entry = {
                "outer_fold": f,
                "train_scene_ids": ss.scene_id.iloc[tr].tolist(),
                "test_scene_ids": ss.scene_id.iloc[test].tolist(),
                "inner": [],
                "buffer_excluded": len(buf) if scheme == "spatial" else 0,
                "source_excluded": len(src) if scheme == "spatial" else 0,
            }
            rng = np.random.default_rng(20261130 + f)
            if scheme == "spatial":
                b = np.unique(blocks.iloc[tr])
                perm = rng.permutation(len(b))
                mapping = {b[k]: j % 5 for j, k in enumerate(perm)}
                inf = np.array([mapping[x] for x in blocks.iloc[tr]])
            else:
                perm = rng.permutation(len(tr))
                inf = np.empty(len(tr), int)
                inf[perm] = np.arange(len(tr)) % 5
            for inner in range(5):
                val = tr[inf == inner]
                ic = tr[inf != inner]
                itr, ib, isrc, _, ishared = excluded_split(ic, val, geo, support, scheme == "spatial")
                ivar = float(np.var(ys[itr])) if len(itr) else 0
                iok = (
                    len(itr) >= 250
                    and len(val) >= 50
                    and ivar > 0
                    and (scheme == "random" or (ishared == 0 and int(geo[itr][:, val].sum()) == 0))
                )
                if not iok:
                    target_ok = False
                    issues.append(f"{scheme} outer{f} inner{inner}: train={len(itr)},validation={len(val)}")
                entry["inner"].append(
                    dict(
                        inner_fold=inner,
                        train_scene_ids=ss.scene_id.iloc[itr].tolist(),
                        validation_scene_ids=ss.scene_id.iloc[val].tolist(),
                    )
                )
                for role, ix in [("train", itr), ("validation", val)]:
                    innerrows.append(
                        pd.DataFrame(
                            dict(
                                target_id=t,
                                cv_scheme=scheme,
                                outer_fold=f,
                                inner_fold=inner,
                                role=role,
                                scene_id=ss.scene_id.iloc[ix].to_numpy(),
                            )
                        )
                    )
                counts.append(
                    dict(
                        target_id=t,
                        cv_scheme=scheme,
                        outer_fold=f,
                        inner_fold=inner,
                        training_count=len(itr),
                        validation_count=len(val),
                        accepted=iok,
                    )
                )
                audit.append(
                    dict(
                        target_id=t,
                        cv_scheme=scheme,
                        outer_fold=f,
                        inner_fold=inner,
                        positive_area_overlap_pairs=int(overlap[itr][:, val].sum()),
                        window_gap_violation_pairs=int(geo[itr][:, val].sum()),
                        shared_source_support=ishared,
                        temporal_support_policy="conservative_base_cell_superset"
                        if t in TARGETS[5:9] or t == "ecostress_lst"
                        else "valid_observed_source_ids",
                    )
                )
            for role, ix in [("train", tr), ("test", test)]:
                outerrows.append(
                    pd.DataFrame(
                        dict(
                            target_id=t,
                            cv_scheme=scheme,
                            outer_fold=f,
                            role=role,
                            scene_id=ss.scene_id.iloc[ix].to_numpy(),
                        )
                    )
                )
            if scheme == "spatial":
                for reason, ix in [("window_buffer", buf), ("shared_source_support", src)]:
                    exrows.append(
                        pd.DataFrame(
                            dict(
                                target_id=t,
                                outer_fold=f,
                                reason=reason,
                                scene_id=ss.scene_id.iloc[ix].to_numpy(),
                            )
                        )
                    )
            counts.append(
                dict(
                    target_id=t,
                    cv_scheme=scheme,
                    outer_fold=f,
                    inner_fold=-1,
                    training_count=len(tr),
                    validation_count=len(test),
                    accepted=ok,
                )
            )
            audit.append(
                dict(
                    target_id=t,
                    cv_scheme=scheme,
                    outer_fold=f,
                    inner_fold=-1,
                    positive_area_overlap_pairs=badarea,
                    window_gap_violation_pairs=badgap,
                    shared_source_support=sharedret,
                    temporal_support_policy="conservative_base_cell_superset"
                    if t in TARGETS[5:9] or t == "ecostress_lst"
                    else "valid_observed_source_ids",
                )
            )
            distrows.append(
                dict(
                    target_id=t,
                    cv_scheme=scheme,
                    outer_fold=f,
                    train_count=len(tr),
                    test_count=len(test),
                    test_min=float(np.min(ys[test])) if len(test) else None,
                    test_max=float(np.max(ys[test])) if len(test) else None,
                    test_mean=float(np.mean(ys[test])) if len(test) else None,
                    train_variance=float(np.var(ys[tr])) if len(tr) else None,
                )
            )
            splits["schemes"][scheme].append(entry)
    splits["accepted"] = target_ok
    splits["issues"] = issues
    None  # Parent publishes after worker completion
    verdicts.append(
        dict(
            target_id=t,
            eligible_scene_count=len(elig),
            status="PASS" if target_ok else "BLOCKED",
            issues="; ".join(issues),
            fallback="none; no performance-informed redesign",
        )
    )
    print(t, len(elig), verdicts[-1]["status"], flush=True)
    return dict(
        target=t,
        splits=splits,
        outerrows=outerrows,
        innerrows=innerrows,
        exrows=exrows,
        audit=audit,
        counts=counts,
        distrows=distrows,
        verdicts=verdicts,
    )


def build_cv():
    r = root()
    ss = scene()
    n = len(ss)
    geo, overlap = geometry_graph(ss)
    master = pd.read_csv(AUDIT / "pilot/candidate_shared_folds.csv")
    master = ss.merge(master, on=["scene_id", "center_x", "center_y"], validate="one_to_one")
    assert len(master) == n
    blocks = master.spatial_block_x.astype(str) + ":" + master.spatial_block_y.astype(str)
    master["block_id"] = blocks
    parquet(
        r / "phase2b/folds/MASTER_SCENE_BLOCKS.parquet",
        master[
            [
                "scene_id",
                "block_id",
                "spatial_fold_candidate",
                "random_fold_diagnostic",
                "center_x",
                "center_y",
            ]
        ],
    )
    table = pd.read_parquet(r / "phase2a/targets/scene_target.parquet")
    accept = pd.read_csv(r / "phase2a/qc/TARGET_ACCEPTANCE.csv")
    ids = pd.Index(ss.scene_id)
    outerrows = []
    innerrows = []
    exrows = []
    audit = []
    counts = []
    distrows = []
    verdicts = []
    from concurrent.futures import ProcessPoolExecutor

    with ProcessPoolExecutor(max_workers=min(int(config().get("cv_workers", 1)), len(TARGETS))) as pool:
        jobs = [pool.submit(cv_target, t, ss, master, geo, overlap, table) for t in TARGETS]
        for job in jobs:
            v = job.result()
            write_json(r / f"phase2b/folds/{v['target']}.json", v["splits"])
            outerrows.extend(v["outerrows"])
            innerrows.extend(v["innerrows"])
            exrows.extend(v["exrows"])
            audit.extend(v["audit"])
            counts.extend(v["counts"])
            distrows.extend(v["distrows"])
            verdicts.extend(v["verdicts"])
    for scheme in ["spatial", "random"]:
        outer = pd.concat(outerrows, ignore_index=True)
        inner = pd.concat(innerrows, ignore_index=True)
        parquet(r / f"phase2b/folds/OUTER_{scheme.upper()}_FOLDS.parquet", outer[outer.cv_scheme == scheme])
        parquet(r / f"phase2b/folds/INNER_{scheme.upper()}_FOLDS.parquet", inner[inner.cv_scheme == scheme])
        tests = outer[(outer.cv_scheme == scheme) & (outer.role == "test")]
        assert not tests.duplicated(["target_id", "scene_id"]).any()
    parquet(
        r / "phase2b/exclusions/TARGET_SPECIFIC_TRAINING_EXCLUSIONS.parquet",
        pd.concat(exrows, ignore_index=True),
    )
    for name, rows in [
        ("SPATIAL_CV_ACCEPTANCE", verdicts),
        ("SOURCE_SUPPORT_LEAKAGE_AUDIT", audit),
        ("FOLD_SAMPLE_SIZE_SUMMARY", counts),
        ("FOLD_TARGET_DISTRIBUTION_SUMMARY", distrows),
    ]:
        pd.DataFrame(rows).to_csv(r / f"phase2b/qc/{name}.csv", index=False)
    assert sum(v["status"] == "PASS" for v in verdicts) > 0, "No target has valid spatial CV"
    (r / "phase2b/CV_CONFIGURATION.yaml").write_text(
        yaml.safe_dump(json.load(open(r / "contracts/PREDICTION_CONTRACT.json")), sort_keys=False)
    )
    files = (
        list((r / "phase2b/folds").glob("*"))
        + list((r / "phase2b/qc").glob("*.csv"))
        + [r / "phase2b/CV_CONFIGURATION.yaml"]
    )
    result = receipt(
        "phase2b", files, dict(accepted_targets=[v["target_id"] for v in verdicts if v["status"] == "PASS"])
    )
    write_json(r / "phase2b/CV_MANIFEST.json", json.load(open(result)))
    return result
