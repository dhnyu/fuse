"""Long-form retrieval index with stable scene IDs, both search regimes."""

import os
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

out = Path(os.environ["OUT"])
root = out / "main"
ids = pa.array(pd.read_csv(out / "gallery.csv").scene_id)
query = np.tile(np.repeat(np.arange(9000, dtype="i"), 10), 2)


def lookup(i):
    return pa.DictionaryArray.from_arrays(i, ids)


for model, last in [("FM0", 200), ("FM1", 119)]:
    dest = root / "rankings" / model
    dest.mkdir(exist_ok=True, parents=True)
    for e in range(last + 1):
        path = dest / f"{e:03}.parquet"
        src = root / model / f"r{e}.npz"
        if not src.exists():
            break
        if not path.exists():
            with np.load(src) as r:
                rows = pa.table(
                    dict(
                        model=np.full(len(query), model),
                        epoch=np.full(len(query), e, dtype="i2"),
                        mode=np.repeat(["standard", "nonlocal"], 90000),
                        query_id=lookup(query),
                        rank=np.tile(np.arange(1, 11, dtype="i1"), 18000),
                        candidate_id=lookup(r["id"].ravel().astype("i")),
                        cosine=r["score"].ravel(),
                        distance_m=r["distance"].ravel(),
                    )
                )
                tmp = path.with_suffix(".tmp")
                pq.write_table(rows, tmp, compression="zstd")
                tmp.replace(path)
        assert pq.ParquetFile(path).metadata.num_rows == 180000
    print(model, len(list(dest.glob("*.parquet"))))
