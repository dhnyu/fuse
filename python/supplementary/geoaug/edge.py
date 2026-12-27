from bank import A, O, splits
import os
import pickle
import pandas as pd
import numpy as np
import shapely as sh
import pyogrio as io
import pyproj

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
for k, layer_name in zip("BRP", ["buildings", "links", "points"]):

    def tr(a, b):
        return pyproj.Transformer.from_crs(a, b, always_xy=True).transform

    mask = x.buffer(5)
    if k == "P":
        mask = sh.transform(mask, tr(5186, 5179), interleaved=False)
    v = sh.from_wkb(
        io.raw.read(
            os.environ["D"] + "/main_data/korea_" + k + ".gpkg",
            layer=layer_name,
            columns=[],
            mask=mask,
        )[2]
    )
    if k == "P":
        v = sh.transform(v, tr(5179, 5186), interleaved=False)
    v = v[~sh.intersects(reg, v)]
    print(k, len(v), sh.is_valid(v).sum(), flush=True)
    pickle.dump(sh.to_wkb(v), open(A / (k + "extra.pkl"), "wb"))
