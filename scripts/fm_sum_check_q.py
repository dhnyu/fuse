"""Reconcile all complete FM query-descriptor rows to the accepted reference."""

from supplementary.fm_sum import *
import pandas as pd

D = ROOT / "diagnostics"


def extract(path):
    df = pd.read_parquet(path / "descriptor_Q_queries.parquet").query("model=='FM' and primary_complete")
    return df.set_index(["mode", "descriptor", "query_scene_id"]).Q.sort_index()


a, b = extract(RANDOM / "diagnostics"), extract(D)
assert a.index.equals(b.index)
np.testing.assert_allclose(a, b, rtol=1e-10, atol=1e-10)
write(D / "historical_Q_check.json", dict(complete=len(a), max_error=(a - b).abs().max()))
print(len(a), (a - b).abs().max())
