"""Cross-check final graph code on every scene. Inspect G4 neighbors omitted under G7."""

from multiprocessing import Pool

import numpy as np
import pandas as pd
from graph import Scene, root, settings


def audit(num):
    s = Scene(num)
    s.verify()
    values = []
    for j, setting in enumerate(settings):
        a = s.graph(*setting)
        assert a.diagonal().sum() == 0 and a.has_canonical_format
        vals = {"scene": num, "graph": j, "edges": a.nnz}
        if j in [4, 5]:
            b = s.graph(*settings[j + 3])
            v = s.select(*setting)
            x, y = s.i[v], s.j[v]
            if len(x):
                missing = np.asarray(b[x, y]).ravel() == 0
                vals.update(
                    missing=int(missing.sum()),
                    tied=int(np.sum(missing & (s.d[v] == 0))),
                    within5=int(np.sum(missing & (s.d[v] <= 5))),
                )
                for k, t in enumerate("BPR"):
                    vals[t] = int(np.sum(missing & (s.t[y] == k)))
        values.append(vals)
    return values


if __name__ == "__main__":
    with Pool(26) as pool:
        tab = pd.DataFrame([v for rows in pool.imap(audit, range(2421)) for v in rows])
    g = pd.read_csv(root / "graphs.csv")
    assert np.array_equal(tab.edges, g.edges)
    for j in [4, 5]:
        assert np.array_equal(
            tab[tab.graph == j].missing.fillna(0), g[g.graph == j + 3].lost_global
        )
    tab.to_csv(root / "verify.csv", index=False)
    print(tab.groupby("graph").sum())
