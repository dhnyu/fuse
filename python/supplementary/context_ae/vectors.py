import os
from multiprocessing import get_context
from pathlib import Path

import extract
import pandas as pd

if __name__ == "__main__":
    root = Path(os.environ["CX"])
    for i in range(2421):
        src = Path(os.environ["REL"]) / "input" / str(i)
        if not (root / "input" / str(i)).exists():
            (root / "input" / str(i)).symlink_to(src)
    extract.root = root
    extract.sc = pd.concat(
        [
            extract.f[extract.f.part == k]
            for k in ["training", "validation", "evaluation"]
        ],
        ignore_index=True,
    )
    extract.sc.to_csv(root / "scenes.csv", index=False)
    assert extract.sc.scene_id.is_unique
    index = extract.index
    jobs = (
        index.merge(extract.sc)
        .sort_values("part", ascending=False)
        .drop_duplicates("branch_id")
    )
    with get_context("fork").Pool(16) as pool:
        pool.map(extract.extract, list(zip(jobs.branch_id, jobs.payload_filename)), 1)
