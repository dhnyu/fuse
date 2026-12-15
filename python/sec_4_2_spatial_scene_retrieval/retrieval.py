"""§4.2. The published embeddings are already unit normalized."""

import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml
from scipy.spatial.distance import cdist


def ranks(x, xy, ids, top_k, nonlocal_m, examples=()):
    # Lexical scene order breaks equal cosine scores deterministically.
    if not ids.is_unique or not ids.is_monotonic_increasing:
        raise ValueError("Expected unique sorted scene IDs")
    if not np.allclose(np.linalg.norm(x, axis=1), 1, atol=1e-5):
        raise ValueError("Expected unit embeddings")
    for start in range(0, len(x), 128):
        q = np.arange(start, min(start + 128, len(x)))
        score = x[q] @ x.T
        distance = cdist(xy[q], xy)
        score[np.arange(len(q)), q] = -np.inf
        order = np.argsort(-score, kind="stable")
        for mode in ("standard", "nonlocal"):
            if mode == "nonlocal":
                eligible = np.take_along_axis(distance, order, axis=1) >= nonlocal_m
                counts = eligible.sum(axis=1)
                if (counts < top_k).any():
                    raise ValueError("Not enough non-local candidates")
                chosen = eligible & (eligible.cumsum(axis=1) <= top_k)
                indices = order[chosen].reshape(len(q), top_k)
            else:
                indices = order[:, :top_k]
            row = np.repeat(np.arange(len(q)), top_k)
            col = indices.ravel()
            rank = np.tile(np.arange(1, top_k + 1), len(q))
            if mode == "nonlocal":
                for i in np.flatnonzero(ids[q].isin(examples)):
                    pos = (counts[i] * np.array([5, 50, 95]) + 99) // 100
                    row = np.r_[row, [i] * 3]
                    col = np.r_[col, order[i, eligible[i]][pos - 1]]
                    rank = np.r_[rank, pos]
            yield pd.DataFrame(
                dict(
                    mode=mode,
                    query=ids[q[row]],
                    candidate=ids[col],
                    rank=rank,
                    cosine=score[row, col],
                    distance=distance[row, col],
                )
            )


def retrieve(cfg, out):
    root = Path(cfg["study_root"])
    csv = root / "scene_ids.csv"
    scenes = pd.read_csv(csv, index_col="scene_id")
    xy = scenes[["center_x", "center_y"]].to_numpy()
    tables = []
    for model in cfg["models"]:
        path = root / model / "embeddings.npy"
        meta = json.loads(path.with_suffix(".json").read_text())
        for f, key in [(path, "sha256"), (csv, "scene_ids_sha256")]:
            if hashlib.sha256(f.read_bytes()).hexdigest() != meta[key]:
                raise ValueError(f"Damaged or mismatched {f}")
        x = np.load(path)
        if x.shape != (len(scenes), 256):
            raise ValueError(model)
        cases = cfg["examples"] if model == "FM" else []
        frame = pd.concat(ranks(x, xy, scenes.index, **cfg["retrieval"], examples=cases))
        tables.append(frame.assign(model=model))
    pd.concat(tables, ignore_index=True).to_parquet(out)


if __name__ == "__main__":
    retrieve(yaml.safe_load(Path(sys.argv[1]).read_text()), sys.argv[2])
