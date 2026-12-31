"""Representative records for private, local inspection. Do not export point names to Git."""

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyogrio
import shapely
from taxonomy import base, data, keys

chosen = {}
for split in ["evaluation", "validation", "training"]:
    u = pd.read_parquet(base / f"{split}_unique.parquet")
    for r in u.drop_duplicates("official_row").itertuples():
        chosen[r.source.decode()] = (split, r.first)
records = []
seen = set()
with pyogrio.open_arrow(
    data / "main_data/korea_P.gpkg",
    layer="points",
    columns=["POI_CL_DC", "NF_ID", "POI_NM", "source_region"],
    use_pyarrow=True,
) as (meta, reader):
    for t in reader:
        codes = t["POI_CL_DC"].to_pandas()
        idx = np.flatnonzero(
            (~codes.duplicated() & ~codes.isin(seen)).values
            | pc.is_in(t["NF_ID"], value_set=pa.array(list(chosen))).to_numpy(zero_copy_only=False)
        )
        seen.update(codes.unique())
        if not len(idx):
            continue
        sub = t.take(idx).to_pandas()
        points = shapely.from_wkb(sub[meta["geometry_name"] or "wkb_geometry"].values)
        sub["x"] = shapely.get_x(points)
        sub["y"] = shapely.get_y(points)
        sub["ix"] = keys.get_indexer(sub.POI_CL_DC)
        sub["split"] = [chosen.get(i, ("national", -1))[0] for i in sub.NF_ID]
        sub["obs"] = [chosen.get(i, ("national", -1))[1] for i in sub.NF_ID]
        records.append(sub[["ix", "NF_ID", "POI_NM", "source_region", "x", "y", "split", "obs"]])
result = pd.concat(records, ignore_index=True)
assert set(chosen) <= set(result.NF_ID)
result.to_csv(base / "examples.csv", index=False)
print(len(result), len(seen))
