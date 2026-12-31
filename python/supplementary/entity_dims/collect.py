import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from dimensions import out


def combine(key, n):
    files = sorted(out.glob(key + "_*.csv"))
    assert len(files) == n, (key, len(files))
    frame = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    frame.to_csv(out / (key + ".csv"), index=False)
    return frame


if __name__ == "__main__":
    for key, n in [
        ("probe", 66),
        ("alpha", 66),
        ("search", 220),
        ("native", 15),
        ("classes", 15),
        ("frequency", 15),
        ("strata", 15),
        ("category", 15),
    ]:
        combine(key, n)
    # Reconcile two independent passes (full CPU reconstruction and GPU class counts).
    groups = ["model", "kind", "state", "key"]
    by_class = (
        pd.read_csv(out / "category.csv")
        .groupby(groups)
        .agg(total=("n", "sum"), correct=("tp", "sum"), macro=("f1", "mean"))
    )
    overall = pd.read_csv(out / "classes.csv").query("split=='evaluation'").set_index(groups)
    check = overall.join(by_class, how="outer", validate="one_to_one")
    assert check.n.eq(check.total).all()
    np.testing.assert_allclose(check.acc, check.correct / check.total, atol=1e-7)
    np.testing.assert_allclose(check.f1, check.macro, atol=1e-7)
    with zipfile.ZipFile(out / "results.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.write(Path(__file__).with_name("config.json"), "config.json")
        z.write(Path(__file__).parents[1] / "entity_ae/config.json", "training.json")
        for p in [*out.glob("*.csv"), *out.glob("*/history.csv"), out / "selected.txt"]:
            if "_" not in p.name:
                z.write(p, p.relative_to(out))
