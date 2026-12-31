"""Directed relation mix and G0 exemplars, with true type-specific denominators."""

import pickle
from multiprocessing import Pool

import numpy as np
import pandas as pd
from graph import bits, root


def count(num):
    a, e, _ = pickle.loads((root / "input" / str(num)).read_bytes())
    x = e.source_local_entity_id.values
    y = e.destination_local_entity_id.values
    mask = e.relation_mask.to_numpy()
    state = np.searchsorted(list("BPR"), a.kind.values.astype(str))
    state[x[(mask & 4) != 0]] = 3
    combo = state[x] * 4 + state[y]
    return np.bincount(combo * 32 + mask, minlength=512).reshape(4, 4, 32)


if __name__ == "__main__":
    with Pool(10) as pool:
        table = sum(pool.map(count, range(2421)))
    assert table.sum() == 27313714
    result = []
    for (x, y), hist in np.ndenumerate(table.sum(2)):
        names = ["B", "P_out", "R", "P_in"]
        a = table[x, y]
        out = {
            "receiver": names[x],
            "neighbor": names[y],
            "count": hist,
            "ratio": hist / table.sum(),
            "multi": sum(v for k, v in enumerate(a) if k.bit_count() > 1),
        }
        for name, bit in bits.items():
            out[name] = a[(np.arange(32) & bit) != 0].sum()
        result.append(out)
    pd.DataFrame(result).to_csv(root / "directed.csv", index=False)
    pd.DataFrame({"mask": range(32), "n": table.sum((0, 1))}).to_csv(
        root / "masks.csv", index=False
    )
