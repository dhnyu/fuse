"""Read original DBF attributes by record number. Check every retained national row."""

import io
import sys
import zipfile

import numpy as np
import pandas as pd
import pyogrio
from taxonomy import base, data, fields, keys, validate


def dbf(z):
    (file,) = [
        p for p in z.namelist() if p.split("/")[-1].startswith("TN_POI_") and p.lower().endswith(".dbf")
    ]
    with z.open(file) as f:
        h = f.read(32)
        n, offset, size = [int.from_bytes(h[i:j], "little") for i, j in [(4, 8), (8, 10), (10, 12)]]
        cols = [("flag", "S1")]
        for _ in range(offset // 32 - 1):
            b = f.read(32)
            cols.append((b[:11].strip(b"\0").decode(), f"S{b[16]}"))
        assert f.read(1) == b"\r" and np.dtype(cols).itemsize == size
        buf = np.frombuffer(f.read(n * size), dtype=cols)
        assert len(buf) == n and (buf["flag"] == b" ").all()
        ids = np.char.strip(buf["NF_ID"])
        labels = np.char.strip(buf["POI_CL_DC"]).astype("S100")
        codes = pd.Index(keys.to_numpy(dtype="S100")).get_indexer(labels)
        print(file, n, (codes < 0).sum())
        if (codes < 0).any():
            raise ValueError(np.unique(labels[codes < 0]))
        return ids, codes.astype("int16")


def read(test):
    with zipfile.ZipFile(base / "ngii_poi_shp(20260525).ZIP") as z:
        for name in z.namelist():
            if not name.endswith("_POI.zip"):
                continue
            with zipfile.ZipFile(io.BytesIO(z.read(name))) as region:
                ids, rows = dbf(region)
                if test:
                    return
                np.savez(base / (name.split("_")[0] + ".npz"), ids=ids, rows=rows)


def verify(test):
    regions = {p.stem: dict(np.load(p)) for p in base.glob("[A-Z]*.npz")}
    for r in regions.values():
        r["ids"] = np.char.strip(r["ids"])
    obs = {k: np.zeros(len(v["ids"]), bool) for k, v in regions.items()}
    count = np.zeros(len(keys), int)
    with pyogrio.open_arrow(
        data / "main_data/korea_P.gpkg",
        layer="points",
        read_geometry=False,
        columns=["NF_ID", "POI_CL_DC", "source_region", "source_record_index", "POI_NM", *fields],
        use_pyarrow=True,
        batch_size=131072,
    ) as (_, reader):
        for j, t in enumerate(reader):
            rows = validate(t)
            if test:
                return
            count += np.bincount(rows, minlength=len(keys))
            src = t["source_region"].to_numpy(zero_copy_only=False)
            ids = t["NF_ID"].to_numpy(zero_copy_only=False).astype("S17")
            idx = t["source_record_index"].to_numpy()
            for k in pd.unique(src):
                hit = src == k
                loc = idx[hit]
                assert not obs[k][loc].any() and len(np.unique(loc)) == len(loc)
                assert np.array_equal(ids[hit], regions[k]["ids"][loc])
                assert np.array_equal(rows[hit], regions[k]["rows"][loc])
                obs[k][loc] = True
            if j % 10 == 0:
                print("GPKG", j)
    raw = np.sum([np.bincount(r["rows"], minlength=len(keys)) for r in regions.values()], axis=0)
    print("total", raw.sum(), count.sum(), "excluded", raw.sum() - count.sum())
    assert len(regions) == 17 and count.sum() == 9801999
    pd.DataFrame({"raw": raw, "retained": count}).to_csv(base / "national.csv", index=False)
    for k, ok in obs.items():
        if not ok.all():
            print("excluded", k, regions[k]["ids"][~ok][:8])


if __name__ == "__main__":
    if "check" not in sys.argv:
        read("test" in sys.argv)
    verify("test" in sys.argv)
