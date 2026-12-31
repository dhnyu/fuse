"""Check agreement on valid labels vs full codebook, geometry and epoch masks."""

import numpy as np
import pandas as pd
from fixed import POIInputs
from inputs import array, mask
from links import base, offset
from reference import network

rows = []
for split in offset:
    m = mask(split)
    t = array(split, "t")
    idx = array(split, "P")
    y = array(split, "y")
    unk = sum(
        int(
            (
                POIInputs(5).batch(split, slice(j, j + 100000))["lookup"]
                == POIInputs(5).unk
            )
            .any(1)
            .sum()
        )
        for j in range(0, len(idx), 100000)
    )
    for i, k in enumerate("BRP"):
        use = t == i
        assert (use & m).sum() == round(0.2 * use.sum())
        row = {
            "split": split,
            "kind": k,
            "n": use.sum(),
            "masked": (use & m).sum(),
            "novel": (use & m & array(split, "new")).sum(),
            "unknownpath": unk if k == "P" else None,
        }
        rows.append(row)
    print(rows[-3:])
    for g in [0, 4, 7, 8]:
        a = array(split, str(g) + "x")
        b = array(split, str(g) + "y")
        p = array(split, "ptr")
        assert (a[:-1] <= a[1:]).all()
        for lo in range(0, len(a), 1000000):
            x = a[lo : lo + 1000000]
            z = b[lo : lo + 1000000]
            assert (x != z).all() and np.array_equal(
                p.searchsorted(x, "right"), p.searchsorted(z, "right")
            )
        print(split, g, len(a), np.bincount(a).max())
assert len({array("training", f"mask{e}").tobytes() for e in range(61)}) == 61
pd.DataFrame(rows).to_csv(base / "inputs.csv", index=False)
net = network("E0")
print(
    "FM layers",
    sum(p.numel() for p in net.relation_layers.parameters()),
    "relation vocab",
    sum(p.numel() for p in net.relation_embedding.parameters()),
)
