"""Measure row materialization separately from the shared 150 m candidate bank."""

import gc
import resource
import time
from multiprocessing import Pool

import numpy as np
import pandas as pd
from graph import Scene, root, settings


def profile(job):
    num, j = job
    start = time.perf_counter()
    s = Scene(num)
    prepared = time.perf_counter() - start
    mask = s.select(*settings[j])
    assert len(mask) == len(s.d)
    del mask
    gc.collect()
    times = []
    for _ in range(5):
        start = time.perf_counter()
        a = s.graph(*settings[j])
        times.append((time.perf_counter() - start) * 1000)
    return {
        "scene": num,
        "graph": j,
        "n": s.n,
        "edges": a.nnz,
        "seconds": prepared,
        "ms": np.median(times),
        "peakMiB": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        "csrBytes": a.indptr.nbytes + a.indices.nbytes + a.data.nbytes,
    }


if __name__ == "__main__":
    examples = [1, 1127, 1803, 2292]
    with Pool(9, maxtasksperchild=1) as pool:
        out = pool.map(profile, [(n, j) for n in examples for j in range(9)], 1)
    pd.DataFrame(out).to_csv(root / "benchmark.csv", index=False)
