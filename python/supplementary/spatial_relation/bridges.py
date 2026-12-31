"""Count paths lost when a type cannot relay information, keeping endpoints fixed."""

import pickle
from multiprocessing import Pool

import numpy as np
import pandas as pd
from graph import root
from scipy.sparse import csr_matrix


def effect(num):
    a, e, _ = pickle.loads((root / "input" / str(num)).read_bytes())
    n = len(a)
    adj = csr_matrix(
        (
            np.ones(len(e), bool),
            (e.source_local_entity_id, e.destination_local_entity_id),
        ),
        shape=(n, n),
    )
    out = []
    for key, block in [
        ("all", np.zeros(n, bool)),
        ("B", a.kind == "B"),
        ("R", a.kind == "R"),
        ("P", a.kind == "P"),
        ("long", a.observed_length_m >= 150),
        ("large", a.observed_area_m2 >= 1000),
    ]:
        allowed = adj.multiply(np.asarray(~block)[None, :]).tocsr()
        allowed.eliminate_zeros()
        reach = adj
        for _ in range(2):
            reach = adj.maximum(allowed @ reach)
        reach.setdiag(False)
        reach.eliminate_zeros()
        x, y = reach.nonzero()
        rep = a[["observed_center_x_5186", "observed_center_y_5186"]].values
        far = (np.linalg.norm(rep[x] - rep[y], axis=1) > 150).sum()
        out.append(
            {"scene": num, "block": key, "n": n, "reachable": len(x), "far": far}
        )
    return out


if __name__ == "__main__":
    with Pool(20) as p:
        tab = pd.DataFrame([a for rows in p.imap(effect, range(2421)) for a in rows])
    tab.to_csv(root / "bridges.csv", index=False)
    summary = tab.groupby("block").sum()
    assert abs(summary.loc["all", "reachable"] / 2390110 - 186.514882) < 1e-5
    print(summary)
