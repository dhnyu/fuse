import os
import pickle

import numpy as np
import pandas as pd
import pyogrio as io
import pyproj
import shapely as sh
from bank import A, O, splits

reg = sh.from_wkb(pickle.load(open(A / "buffer400.pkl", "rb")))[0]
sh.prepare(reg)
c = np.vstack(
    [pd.read_csv(O / (k + ".csv"))[["center_x", "center_y"]].values for k in splits]
)
# worst-case inverse footprint support: square expanded along the axes, circular bound at corners
b = sh.box(*(c - 402).T, *(c + 402).T)
q = c[~sh.covers(reg, b)]
u = sh.union_all(
    sh.intersection(
        sh.buffer(sh.points(q), 444, quad_segs=32), sh.box(*(q - 402).T, *(q + 402).T)
    )
)
x = sh.difference(u, reg)
print(len(q), x.area, x.bounds, flush=True)
from orig import U, codes, fields

for j, (k, layer, key) in enumerate(
    zip(
        "BRP",
        ["buildings", "links", "points"],
        ["building_feature_id", "LINK_ID", "NF_ID"],
    )
):
    frames = []
    for extra in (False, True):
        mask = x.buffer(5) if extra else None

        def tr(a, b):
            return pyproj.Transformer.from_crs(a, b, always_xy=True).transform

        if extra and j == 2:
            mask = sh.transform(mask, tr(5186, 5179), interleaved=False)
        path = (
            os.environ["D"]
            + ("/main_data/korea_" if extra else "/study_data/seoul_")
            + k
            + ".gpkg"
        )
        cols = [key] + (fields[j] if j == 2 else fields[j][:2])
        meta, _, w, values = io.raw.read(path, layer=layer, columns=cols, mask=mask)
        frame = pd.DataFrame(dict(zip(meta["fields"], values)))
        expected = pickle.load(
            open(A / (k + ("extra" if extra else "") + ".pkl"), "rb")
        )
        if extra:
            g = sh.from_wkb(w)
            if j == 2:
                g = sh.transform(g, tr(5179, 5186), interleaved=False)
            keep = ~sh.intersects(reg, g)
            frame = frame[keep].copy()
            w = sh.to_wkb(g[keep])
        assert np.array_equal(w, expected)
        code = codes(frame, j)
        if j == 2:
            other = frame["CLASS_L3"]
        else:
            from orig import v

            field = fields[j][1]
            other = frame[field].map(v[field]["mapping"])
        frames.append(
            pd.DataFrame(
                dict(id=frame[key], code=code, extra=other.fillna(-1).astype(int))
            )
        )
    df = pd.concat(frames, ignore_index=True)
    print(k, len(df), df.id.duplicated().sum(), df.code.value_counts().head())
    if not (U / (k + ".pkl")).exists():
        df[["id", "code"]].to_pickle(U / (k + ".pkl"))
    assert df[["id", "code"]].equals(pd.read_pickle(U / (k + ".pkl")))
    df.to_pickle(U / (k + "_extended.pkl"))
