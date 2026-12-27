import time

import numpy as np
import pandas as pd
from assess import Y
from relations import fixed, geo, valid
from run_obj import X, models, seeds

ix = np.load(X / "queries.npy")
w = geo[ix].mean(2)
use = valid[ix] & np.isfinite(w)
high = (w >= np.nanquantile(np.where(use, w, np.nan), 0.95, axis=1)[:, None]) & use
rows = []
samples = []
for s in seeds:
    dirs = {m: X / "runs" / f"{m}-{s}" for m in models if m != "O6"}
    while not all((d / "done").exists() for d in dirs.values()):
        time.sleep(2)
    init = np.load(dirs["O1"] / "t0.npy")[:, 0]
    initial = init[ix] @ init.T
    for e in [0, 1, 5, 10, 20, 50, 100, 150, 200]:
        for m, d in dirs.items():
            tt, ss, t, p, y, g = fixed(d, e, ix)
            z = np.load(d / f"t{e}.npy")[:, 0]
            current = z[ix] @ z.T
            if m == "O1":
                top = high & (g >= np.quantile(g, 0.95, axis=1)[:, None])
                select = np.argwhere(top)
            for group, ok in [
                ("high", high),
                ("rest", use & ~high),
                ("highStrongO1", top),
            ]:
                rows.append(
                    [
                        s,
                        e,
                        m,
                        group,
                        ok.sum(),
                        *[
                            a[ok].mean()
                            for a in [initial, current, w, t, p, y, g, g < 0, abs(g)]
                        ],
                        g[ok].sum() / len(ix),
                    ]
                )
            for r, j in select[:20]:
                samples.append(
                    [
                        s,
                        e,
                        m,
                        ix[r],
                        j,
                        *geo[ix[r], j],
                        initial[r, j],
                        current[r, j],
                        tt[r, j],
                        ss[r, j],
                        t[r, j],
                        p[r, j],
                        y[r, j],
                        g[r, j],
                    ]
                )
pd.DataFrame(
    rows,
    columns="seed epoch model subset n init now independent t p y grad pull absgrad total".split(),
).to_csv(Y / "pressure.csv", index=False)
pd.DataFrame(
    samples,
    columns="seed epoch model query ref G J init now teacher_s student_s t p y grad".split(),
).to_csv(Y / "examples.csv", index=False)
