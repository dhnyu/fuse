import multiprocessing as mp
import os
import pickle

import numpy as np
import pandas as pd
import spatial as sp
from bank import O


def row(i):
    return sp.measure(arr, np.full(1000, i), np.arange(1000))


sp.raw = pickle.load(open(O / "validation.wkb", "rb"))
sp.xy = pd.read_csv(O / "validation.csv")[["center_x", "center_y"]].values
with mp.get_context("fork").Pool(12) as p:
    rows = p.map(sp.one, range(1000))
arr = [np.stack(x) for x in list(zip(*rows))[:7]]
with mp.get_context("fork").Pool(12) as p:
    np.save(os.environ["X"] + "/geo.npy", np.stack(p.map(row, range(1000))))
