"""Spatial stress test: disjoint windows, disjoint source IDs, upstream E8 unchanged."""

import os
from pathlib import Path

import numpy as np
import pandas as pd
from inputs import array, bank, mask
from links import base, frame

obs = pd.read_parquet(Path(os.environ["REL"]) / "lookup.parquet")
cx = frame.center_x.values[:2421]
hold = cx <= np.quantile(cx, 0.1)
train = cx > cx[hold].max() + 600
groups = pd.MultiIndex.from_frame(obs[["kind", "source"]]).factorize()[0]
held = np.unique(groups[hold[obs.scene]])
train[np.unique(obs.scene[np.isin(groups, held)])] = False
assert not np.intersect1d(groups[train[obs.scene]], held).size
print("centers", cx[hold].max(), cx[train].min())
for split, which in [("west", hold), ("east", train)]:
    dest = bank(split)
    dest.mkdir(exist_ok=True)
    np.save(dest / "scenes", np.where(which)[0])
    ptr = array("training", "ptr")
    ids = np.where(which[obs.scene])[0]
    mp = np.full(len(obs), -1, "i4")
    mp[ids] = np.arange(len(ids))
    print(split, which.sum(), len(ids))
    np.save(dest / "ptr", np.r_[0, np.diff(ptr)[which].cumsum()])
    for k in ("h", "y", "t", "lane", "xy"):
        np.save(dest / k, array("training", k)[ids])
    for ep in range(61 if split == "east" else 1):
        np.save(dest / f"mask{ep}", np.packbits(mask("training", ep)[ids]))
    for j in (7, 0, 4, 8):
        e = array("training", f"{j}ptr")
        sel = np.repeat(which, np.diff(e))
        np.save(dest / f"{j}ptr", np.r_[0, np.diff(e)[which].cumsum()])
        for k in ["x", "y", "bit", "d"]:
            v = array("training", f"{j}{k}")[sel]
            if k in ["x", "y"]:
                v = mp[v]
                assert v.min() >= 0
            np.save(dest / f"{j}{k}", v)
(base / "block_ready").touch()
