"""Phase 2C frozen Ridge and exact cosine k-NN; user §§23–30.
Ridge minimizes unnormalized SSE+alpha||beta||² with unpenalized intercept.
"""

from supplementary.downstream_common import *
from scipy.linalg import eigh
from scipy.stats import spearmanr, pearsonr
from concurrent.futures import ProcessPoolExecutor
import time, traceback

ALPHAS = 10.0 ** np.arange(-6, 7)
KGRID = [1, 3, 5, 10, 20, 30, 50, 100]
TAUS = [0.025, 0.05, 0.1, 0.2, 0.5]
KCONFIG = [
    dict(k=k, weighting=w, tau=t)
    for w in ["uniform", "exponential"]
    for k in sorted(KGRID, reverse=True)
    for t in ([None] if w == "uniform" else sorted(TAUS, reverse=True))
]


def ridge_path(x, u, q, alphas=ALPHAS):
    mean = x.mean(0)
    sd = x.std(0, ddof=0)
    zero = sd == 0
    sd[zero] = 1
    z = (x - mean) / sd
    v = (q - mean) / sd
    mu = u.mean()
    eig, V = eigh(z.T @ z, check_finite=False)
    eig = np.maximum(eig, 0)
    rhs = V.T @ (z.T @ (u - mu))
    pred = (v @ V) @ (rhs[:, None] / (eig[:, None] + np.asarray(alphas)[None, :])) + mu
    return pred, int(zero.sum())


def nearest(sim, queries, train, limit=101):
    train = np.sort(np.asarray(train, dtype=int))
    k = min(limit, len(train))
    scores = sim[np.ix_(queries, train)]
    top = np.argpartition(-scores, k - 1, axis=1)[:, :k]
    val = np.take_along_axis(scores, top, axis=1)
    cut = val.min(axis=1)
    # Repair cutoff ties before ordering; candidate order is canonical scene_id.
    ambiguous = (scores == cut[:, None]).sum(axis=1) > (val == cut[:, None]).sum(axis=1)
    for i in np.flatnonzero(ambiguous):
        above = np.flatnonzero(scores[i] > cut[i])
        eq = np.flatnonzero(scores[i] == cut[i])
        top[i] = np.r_[above, eq[: k - len(above)]]
    val = np.take_along_axis(scores, top, axis=1)
    order = np.lexsort((top, -val), axis=1)
    top = np.take_along_axis(top, order, axis=1)
    val = np.take_along_axis(val, order, axis=1)
    return train[top], val


def knn_predict(neighbors, scores, u, c):
    k = c["k"]
    y = u[neighbors[:, :k]]
    v = scores[:, :k]
    w = np.ones_like(v) if c["weighting"] == "uniform" else np.exp((v - v[:, :1]) / c["tau"])
    w /= w.sum(axis=1, keepdims=True)
    return np.sum(w * y, axis=1), w


def metrics(y, p):
    finite = np.isfinite(p) & np.isfinite(y)
    if not finite.all():
        return dict(
            r2=np.nan,
            rmse=np.nan,
            mae=np.nan,
            pearson=np.nan,
            spearman=np.nan,
            nonfinite_predictions=int((~finite).sum()),
            metric_issue="nonfinite_prediction",
        )
    residual = y - p
    sse = float(residual @ residual)
    sst = float(np.sum((y - y.mean()) ** 2))
    var = np.var(y) > 0 and np.var(p) > 0
    return dict(
        r2=1 - sse / sst if sst > 0 else np.nan,
        rmse=float(np.sqrt(np.mean(residual**2))),
        mae=float(np.mean(abs(residual))),
        pearson=float(pearsonr(y, p).statistic) if var and len(y) > 1 else np.nan,
        spearman=float(spearmanr(y, p).statistic) if var and len(y) > 1 else np.nan,
        nonfinite_predictions=0,
        metric_issue="" if sst > 0 else "constant_observed_target",
    )


def selected_error(y, p):
    return float(np.sum((y - p) ** 2)) if np.isfinite(p).all() else float("inf")


def cosine_cache(model_id, x, embedding_hash):
    r = root()
    folder = r / "resources/cosine_cache"
    folder.mkdir(exist_ok=True)
    path = folder / f"{model_id}.npy"
    meta = folder / f"{model_id}.json"
    if meta.exists():
        m = json.load(open(meta))
        assert m["embedding_hash"] == embedding_hash and m["shape"] == list((len(x), len(x)))
    else:
        assert not path.exists(), "Uncommitted cache requires investigation"
        temp = path.with_suffix(".staging.npy")
        np.save(temp, x @ x.T, allow_pickle=False)
        temp.replace(path)
        write_json(
            meta,
            dict(
                embedding_hash=embedding_hash,
                shape=[len(x), len(x)],
                dtype="float64",
                sha256=sha(path),
                numpy_version=np.__version__,
                blas_threads=1,
            ),
        )
    return np.load(path, mmap_mode="r", allow_pickle=False)


def experiment_model(model_id, pilot=False, fold_filter=None):
    r = root()
    ss = scene()
    assert ss.scene_id.tolist() == sorted(ss.scene_id.tolist())
    ids = pd.Index(ss.scene_id)
    xy = ss[["center_x", "center_y"]].to_numpy()
    registry = models()
    ref = model_id == "coordinate_reference"
    m = None if ref else registry.set_index("model_id").loc[model_id]
    if ref:
        x = xy.astype(float)
        embhash = digest(x.tolist())
        sim = None
    else:
        bind = pd.read_parquet(r / "manifest/model_binding.parquet")
        bind = bind[bind.model_id == model_id].set_index("scene_id").reindex(ids)
        x = np.load(m.embedding_path, allow_pickle=False)[bind.embedding_row_index.to_numpy()].astype(float)
        embhash = m.embedding_sha256
        sim = cosine_cache(model_id, x, embhash)  # Read-only shared file pages; one cache per model.
    table = pd.read_parquet(r / "phase2a/targets/scene_target.parquet")
    accepted = pd.read_csv(r / "phase2b/qc/SPATIAL_CV_ACCEPTANCE.csv")
    cvhash = sha(r / "phase2b/CV_MANIFEST.json")
    protocolhash = sha(r / "contracts/PREDICTION_CONTRACT.json")
    codehash = sha(__file__)
    targets = accepted.loc[accepted.status == "PASS", "target_id"].tolist()
    completed = []
    start = time.time()
    for t in targets:
        d = table[table.target_id == t].set_index("scene_id").reindex(ids)
        y = d.value.to_numpy()
        u = transform(y, t)
        contract = d.source_contract_hash.iloc[0]
        split = json.load(open(r / f"phase2b/folds/{t}.json"))
        for scheme, folds in split["schemes"].items():
            for fold in folds:
                if fold_filter is not None and fold["outer_fold"] != fold_filter:
                    continue
                f = fold["outer_fold"]
                key = f"{t}__{model_id}__{scheme}__{f}"
                directory = r / ("resources/fit_pilot" if pilot else "checkpoints") / key
                directory.mkdir(parents=True, exist_ok=True)
                identity = digest(
                    dict(
                        target=t,
                        model=model_id,
                        scheme=scheme,
                        fold=f,
                        cv=cvhash,
                        contract=contract,
                        embedding=embhash,
                        protocol=protocolhash,
                        code=codehash,
                    )
                )
                receiptpath = directory / "complete.json"
                if receiptpath.exists():
                    done = json.load(open(receiptpath))
                    assert done["identity"] == identity, (
                        "Changed scientific code/configuration cannot silently reuse a completed fit"
                    )
                    for p, h in done["files"].items():
                        assert sha(p) == h
                    completed.append(str(receiptpath))
                    continue
                tr = ids.get_indexer(fold["train_scene_ids"])
                te = ids.get_indexer(fold["test_scene_ids"])
                assert (tr >= 0).all() and (te >= 0).all() and not set(tr) & set(te)
                assert np.isfinite(y[tr]).all() and np.isfinite(y[te]).all()
                errors = np.zeros(len(ALPHAS))
                kerrors = np.zeros(len(KCONFIG))
                inner_n = 0
                zero_features = []
                tuning = []
                for it in fold["inner"]:
                    itr = ids.get_indexer(it["train_scene_ids"])
                    val = ids.get_indexer(it["validation_scene_ids"])
                    assert set(itr) <= set(tr) and set(val) <= set(tr) and not set(itr) & set(val)
                    p, z = ridge_path(x[itr], u[itr], x[val])
                    zero_features.append(z)
                    for j, alpha in enumerate(ALPHAS):
                        errors[j] += selected_error(y[val], inverse(p[:, j], t))
                    if not ref:
                        neigh, score = nearest(sim, val, itr)
                        for j, c in enumerate(KCONFIG):
                            kp, _ = knn_predict(neigh, score, u, c)
                            kerrors[j] += selected_error(y[val], inverse(kp, t))
                    inner_n += len(val)
                # Pooled errors; exact ties choose larger alpha. KCONFIG is tie-priority ordered.
                rmse = np.sqrt(errors / inner_n)
                best = np.flatnonzero(rmse == rmse.min())[-1]
                alpha = float(ALPHAS[best])
                assert np.isfinite(rmse[best])
                for j, a in enumerate(ALPHAS):
                    tuning.append(
                        dict(
                            predictor="coordinate_ridge" if ref else "ridge",
                            hyperparameter_id=f"alpha_{a:g}",
                            alpha=a,
                            inner_rmse=rmse[j],
                            selected=j == best,
                        )
                    )
                up, z = ridge_path(x[tr], u[tr], x[te], [alpha])
                up = up[:, 0]
                preds = [("coordinate_ridge" if ref else "ridge", up, f"alpha_{alpha:g}")]
                neighbor_diag = []
                if not ref:
                    krmse = np.sqrt(kerrors / inner_n)
                    kb = int(np.argmin(krmse))
                    kc = KCONFIG[kb]
                    assert np.isfinite(krmse[kb])
                    neigh, score = nearest(sim, te, tr)
                    kp, w = knn_predict(neigh, score, u, kc)
                    kid = f"k{kc['k']}_{kc['weighting']}_tau{kc['tau']}"
                    preds.append(("cosine_knn", kp, kid))
                    for j, c in enumerate(KCONFIG):
                        tuning.append(
                            dict(
                                predictor="cosine_knn",
                                hyperparameter_id=f"k{c['k']}_{c['weighting']}_tau{c['tau']}",
                                **c,
                                inner_rmse=krmse[j],
                                selected=j == kb,
                            )
                        )
                    k = kc["k"]
                    dist = np.linalg.norm(xy[te, None, :] - xy[neigh[:, :k]], axis=2)
                    ties = score[:, k - 1] == score[:, k] if score.shape[1] > k else np.zeros(len(te), bool)
                    neighbor_diag = pd.DataFrame(
                        dict(
                            scene_id=ids[te],
                            target_id=t,
                            model_id=model_id,
                            cv_scheme=scheme,
                            outer_fold=f,
                            k=k,
                            weighting=kc["weighting"],
                            tau=kc["tau"],
                            nearest_embedding_neighbor_distance=dist[:, 0],
                            mean_distance=dist.mean(1),
                            median_distance=np.median(dist, axis=1),
                            min_distance=dist.min(1),
                            max_distance=dist.max(1),
                            mean_cosine=score[:, :k].mean(1),
                            max_cosine=score[:, 0],
                            neighbor_target_sd=np.std(y[neigh[:, :k]], axis=1),
                            effective_neighbor_count=1 / (w * w).sum(1),
                            nonlocal_2km_fraction=(dist >= 2000).mean(1),
                            cutoff_tie=ties,
                            neighbor_scene_ids=[ids[v].tolist() for v in neigh[:, :k]],
                            neighbor_similarities=[v.tolist() for v in score[:, :k]],
                            neighbor_weights=[v.tolist() for v in w],
                            neighbor_observed=[v.tolist() for v in y[neigh[:, :k]]],
                        )
                    )
                if ref:
                    # Mean reference must be on ORIGINAL scale; transformed prediction is diagnostic only.
                    mean = float(y[tr].mean())
                    preds.append(
                        (
                            "training_mean",
                            np.full(len(te), transform(np.array([mean]), t)[0]),
                            "original_training_mean",
                        )
                    )
                rows = []
                sels = []
                for predictor, up, hid in preds:
                    yp = np.full(len(te), y[tr].mean()) if predictor == "training_mean" else inverse(up, t)
                    if not np.isfinite(yp).all():
                        raise FloatingPointError(f"Nonfinite outer predictions: {key} {predictor}")
                    rows.append(
                        pd.DataFrame(
                            dict(
                                scene_id=ids[te],
                                target_id=t,
                                model_id="training_mean" if predictor == "training_mean" else model_id,
                                predictor=predictor,
                                cv_scheme=scheme,
                                outer_fold=f,
                                observed=y[te],
                                predicted=yp,
                                residual=y[te] - yp,
                                observed_transformed=u[te],
                                predicted_transformed=up,
                                residual_transformed=u[te] - up,
                                selected_hyperparameter_id=hid,
                                training_sample_count=len(tr),
                                buffer_exclusion_count=fold["buffer_excluded"],
                                source_exclusion_count=fold["source_excluded"],
                                target_contract_hash=contract,
                                cv_manifest_hash=cvhash,
                                model_embedding_hash=embhash,
                            )
                        )
                    )
                    sels.append(
                        dict(
                            target_id=t,
                            model_id=model_id,
                            predictor=predictor,
                            cv_scheme=scheme,
                            outer_fold=f,
                            selected_hyperparameter_id=hid,
                            training_count=len(tr),
                            test_count=len(te),
                            zero_variance_features=z
                            if predictor in ["ridge", "coordinate_ridge"]
                            else None,
                            negative_prediction_count=int((yp < 0).sum()),
                            nonfinite_prediction_count=0,
                        )
                    )
                op = directory / "predictions.parquet"
                ip = directory / "inner_results.parquet"
                sp = directory / "selection.csv"
                parquet(op, pd.concat(rows))
                df = pd.DataFrame(tuning)
                for k, v in dict(target_id=t, model_id=model_id, cv_scheme=scheme, outer_fold=f).items():
                    df[k] = v
                parquet(ip, df)
                pd.DataFrame(sels).to_csv(sp, index=False)
                files = [op, ip, sp]
                if not ref:
                    npth = directory / "neighbors.parquet"
                    parquet(npth, neighbor_diag)
                    files.append(npth)
                write_json(
                    receiptpath,
                    dict(identity=identity, time=stamp(), files={str(p): sha(p) for p in files}),
                )
                completed.append(str(receiptpath))
                print("DONE", key, round(time.time() - start, 1), flush=True)
                if pilot:
                    return completed
    return completed


def fit_all():
    r = root()
    start = time.time()
    workers = int(config()["prediction_workers"])
    names = models().model_id.tolist() + ["coordinate_reference"]
    fail = []
    done = []
    # First accepted target/fold is a bounded compute pilot, separate outputs.
    t = time.time()
    experiment_model("FM", True)
    pilot_seconds = time.time() - t
    write_json(
        r / "resources/prediction_pilot.json",
        dict(
            seconds=pilot_seconds,
            workers=1,
            blas_threads=1,
            max_cosine_matrix_bytes=9000 * 9000 * 8,
            scope="one accepted target, spatial outer fold, 5 inner folds, all Ridge and kNN candidates",
        ),
    )
    # Build each immutable cosine cache once, before concurrent readers start.
    ids = pd.Index(scene().scene_id)
    bindings = pd.read_parquet(r / "manifest/model_binding.parquet")
    for m in models().itertuples():
        b = bindings[bindings.model_id == m.model_id].set_index("scene_id").reindex(ids)
        x = np.load(m.embedding_path, allow_pickle=False)[b.embedding_row_index.to_numpy()].astype(float)
        cosine_cache(m.model_id, x, m.embedding_sha256)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(experiment_model, m, False, f): f"{m}/outer{f}" for m in names for f in range(5)
        }
        for future, m in futures.items():
            try:
                done.extend(future.result())
            except Exception as e:
                fail.append(dict(model_id=m, error=str(e), traceback=traceback.format_exc()))
                write_json(r / "phase2c/qc/fit_failures.json", fail)
    if fail:
        raise RuntimeError(
            "One or more model execution units failed; inspect fit_failures.json and resume valid units"
        )
    predictions = pd.concat(
        [pd.read_parquet(Path(p).parent / "predictions.parquet") for p in done], ignore_index=True
    )
    assert not predictions.duplicated(["scene_id", "target_id", "model_id", "predictor", "cv_scheme"]).any()
    accepted = pd.read_csv(r / "phase2b/qc/SPATIAL_CV_ACCEPTANCE.csv").set_index("target_id")
    for key, g in predictions.groupby(["target_id", "model_id", "predictor", "cv_scheme"]):
        assert len(g) == accepted.loc[key[0], "eligible_scene_count"]
    parquet(r / "phase2c/predictions/OOF_PREDICTIONS.parquet", predictions)
    parquet(
        r / "phase2c/tuning/INNER_CV_RESULTS.parquet",
        pd.concat(
            [pd.read_parquet(Path(p).parent / "inner_results.parquet") for p in done], ignore_index=True
        ),
    )
    pd.concat([pd.read_csv(Path(p).parent / "selection.csv") for p in done], ignore_index=True).to_csv(
        r / "phase2c/tuning/HYPERPARAMETER_SELECTION.csv", index=False
    )
    neighbors = [
        Path(p).parent / "neighbors.parquet"
        for p in done
        if (Path(p).parent / "neighbors.parquet").exists()
    ]
    parquet(
        r / "phase2c/neighbors/KNN_NEIGHBOR_DIAGNOSTICS.parquet",
        pd.concat([pd.read_parquet(p) for p in neighbors], ignore_index=True),
    )
    return receipt(
        "phase2c",
        [
            r / "phase2c/predictions/OOF_PREDICTIONS.parquet",
            r / "phase2c/tuning/HYPERPARAMETER_SELECTION.csv",
            r / "phase2c/tuning/INNER_CV_RESULTS.parquet",
            r / "phase2c/neighbors/KNN_NEIGHBOR_DIAGNOSTICS.parquet",
        ],
        dict(completed_fold_units=len(done), elapsed_seconds=time.time() - start),
    )
