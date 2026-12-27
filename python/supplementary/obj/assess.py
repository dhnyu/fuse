import json
import os
import time
import warnings
from multiprocessing import get_context
from pathlib import Path

import numpy as np
import pandas as pd
import score
import selection
import torch
from compare import coords
from run_obj import U, X, jobs
from scipy.spatial.distance import cdist

Y = Path(os.environ["Y"])
cp = ["init", "best", "geometry", "semantic", "final"]


def epochs(d):
    m = json.load(open(d / "done"))
    return [0, m["best"], m["geometry"], m["semantic"], 200]


def ready():
    todo = [X / "runs" / f"{k}-{s}" for k, s in jobs]
    while todo:
        for d in todo.copy():
            if (d / "done").exists():
                yield d
                todo.remove(d)
        if todo:
            time.sleep(3)


def prepare():
    score.arr = score.load()
    score.levels = []
    t = np.load(U / "evaluation_origgrid.npy")[:, 0]
    for a, b in [(0, 34), (37, 44), (47, 64)]:
        x = t[:, a:b]
        n = x.sum((1, 2), keepdims=True)
        x = x / np.where(n > 0, n, np.nan)
        score.levels.append(
            [
                np.sqrt(q.reshape(9000, -1))
                for q in [
                    x.sum(-1),
                    x.reshape(9000, b - a, 2, 2, 2, 2).sum((3, 5)),
                    x,
                    x.sum(1),
                ]
            ]
        )
    score.cache = np.memmap(
        X / "spatial.bin", mode="r+", dtype="f", shape=(9000, 9000, len(score.names))
    )
    score.done = np.zeros((9000, 9000), bool)
    score.done.ravel()[np.load(X / "seen.npy")] = True
    score.U = X
    score.pool = get_context("fork").Pool(12)


if __name__ == "__main__":
    warnings.filterwarnings("ignore", message="Mean of empty slice")
    (X / "selected").mkdir(exist_ok=True)
    (X / "pairs").mkdir(exist_ok=True)
    prepare()
    torch.set_num_threads(6)
    selection.near = torch.tensor(cdist(coords, coords) < 2000)
    selection.cpnames = cp
    selection.epochs = epochs
    selection.selected = X / "selected"
    for d in ready():
        if (d / "measures.csv").exists():
            continue
        selection.process(d)
        score.epoch(d)
        rows = []
        for c in cp:
            k = d.name + "_" + c
            rows.extend(score.selected(k, np.load(X / "selected" / (k + "_rank.npy"))))
        score.output(rows, d / "measures.csv")
        np.save(X / "seen.npy", np.flatnonzero(score.done).astype("i"))
    pd.concat([pd.read_csv(d / "measures.csv") for d in ready()]).to_csv(
        Y / "retrieval.csv", index=False
    )
    score.pool.close()
