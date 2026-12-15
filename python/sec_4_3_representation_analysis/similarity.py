"""§4.3.2, §4.4.2. Population expectation on each eligible candidate set."""

import sys
import json
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.spatial.distance import cdist


from scipy.sparse import csr_matrix
from numba import njit, prange
import math


@njit(parallel=False)
def js_block(data, indices, indptr, start, stop):
    """Exact sparse merge of valid probability vectors; base2 sqrtJS, no absent-type fill."""
    m = len(indptr) - 1
    out = np.empty((stop - start, m), np.float64)
    negative = np.zeros(stop - start, np.int64)
    for a in prange(start, stop):
        for b in range(m):
            p = indptr[a]
            q = indptr[b]
            endp = indptr[a + 1]
            endq = indptr[b + 1]
            v = 0.0
            while p < endp or q < endq:
                if q >= endq or (p < endp and indices[p] < indices[q]):
                    v += 0.5 * data[p]
                    p += 1
                elif p >= endp or indices[q] < indices[p]:
                    v += 0.5 * data[q]
                    q += 1
                else:
                    x = data[p]
                    y = data[q]
                    t = x + y
                    v += 0.5 * (x * math.log(2 * x / t) + y * math.log(2 * y / t)) / math.log(2.0)
                    p += 1
                    q += 1
            if v < 0:
                if v < -1e-12:
                    out[a - start, b] = np.nan
                else:
                    negative[a - start] += 1
                    out[a - start, b] = 0.0
            else:
                out[a - start, b] = math.sqrt(v)
    return out, negative


def js_sensitivity(values, xy, groups, threshold):
    # Only valid composition rows enter either pool. Map local rows back to gallery IDs.
    ids = np.flatnonzero(np.isfinite(values).all(axis=1))
    valid = values[ids]
    csr = csr_matrix(valid / valid.sum(axis=1, keepdims=True))
    lookup = np.full(len(xy), -1)
    lookup[ids] = np.arange(len(ids))
    for start in range(0, len(ids), 128):
        stop = min(start + 128, len(ids))
        distances, _ = js_block(csr.data, csr.indices, csr.indptr, start, stop)
        q = ids[start:stop]
        far = cdist(xy[q], xy[ids]) >= threshold
        for mode in ("standard", "nonlocal"):
            ix = lookup[groups["FM", mode][q]]
            top = np.take_along_axis(distances, ix, axis=1).mean(axis=1)
            mask = far if mode == "nonlocal" else q[:, None] != ids[None, :]
            den = distances.sum(axis=1, where=mask) / mask.sum(axis=1)
            yield (
                mode,
                q,
                np.divide(
                    top, den, out=np.full(len(q), np.nan), where=(den > 0) & (ix >= 0).all(axis=1)
                ),
            )


def expected_difference(values, xy, threshold):
    # Undefined descriptors stay missing for both query and gallery.
    for start in range(0, len(xy), 128):
        q = np.arange(start, min(start + 128, len(xy)))
        diff = cdist(values[q], values)
        diff[np.arange(len(q)), q] = np.nan
        far = cdist(xy[q], xy) >= threshold
        means = []
        for mask in (np.isfinite(diff), np.isfinite(diff) & far):
            n = mask.sum(axis=1)
            total = diff.sum(axis=1, where=mask)
            means.append(np.divide(total, n, out=np.full(len(q), np.nan), where=n > 0))
        yield np.column_stack(means)


def similarity(cfg, rankings, output):
    root = Path(cfg["descriptor_root"])
    scenes = pd.read_csv(Path(cfg["study_root"]) / "scene_ids.csv", index_col="scene_id")
    ids = scenes.index
    xy = scenes[["center_x", "center_y"]].to_numpy()
    desc = pd.read_parquet(root / "descriptors.parquet").set_index("scene_id").loc[ids]
    dictionary = json.loads((root / "dictionary.json").read_text())
    k = cfg["retrieval"]["top_k"]
    frame = pd.read_parquet(rankings, filters=[("rank", "<=", k)])
    groups = {}
    for (model, mode), g in frame.groupby(["model", "mode"]):
        if mode == "standard" and model != "FM":
            continue
        candidates = g.pivot(index="query", columns="rank", values="candidate").loc[ids]
        ix = ids.get_indexer(candidates.to_numpy().ravel()).reshape(len(ids), k)
        if (ix < 0).any():
            raise ValueError("Unknown candidate")
        groups[model, mode] = ix
    rows = []
    for spec in dictionary:
        key = spec["id"]
        dim = 1 if spec["kind"] == "scalar" else len(spec["category_keys"])
        values = np.full((len(ids), dim), np.nan)
        for i, value in enumerate(desc[key]):
            if value is not None:
                values[i] = value
        js = {m: np.full(len(ids), np.nan) for m in ("standard", "nonlocal")}
        if dim > 1:
            for mode, q, result in js_sensitivity(
                values, xy, groups, cfg["retrieval"]["nonlocal_m"]
            ):
                js[mode][q] = result
        baseline = np.vstack(list(expected_difference(values, xy, cfg["retrieval"]["nonlocal_m"])))
        for (model, mode), ix in groups.items():
            den = baseline[:, int(mode == "nonlocal")]
            diff = np.linalg.norm(values[:, None] - values[ix], axis=2)
            n = np.isfinite(diff).sum(axis=1)
            q = np.divide(
                np.nansum(diff, axis=1),
                n * den,
                out=np.full(len(ids), np.nan),
                where=(n > 0) & (den > 0),
            )
            rows.append(
                pd.DataFrame(
                    dict(
                        query=ids,
                        model=model,
                        mode=mode,
                        descriptor=key,
                        js_Q=js[mode] if model == "FM" else np.nan,
                        valid=n,
                        random_mean=den,
                        Q=np.where(n == k, q, np.nan),
                        partial_Q=np.where(n >= 5, q, np.nan),
                    )
                )
            )
    pd.concat(rows, ignore_index=True).to_parquet(output)


if __name__ == "__main__":
    similarity(yaml.safe_load(Path(sys.argv[1]).read_text()), *sys.argv[2:])
