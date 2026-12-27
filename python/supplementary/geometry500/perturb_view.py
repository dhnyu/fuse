"""Export the exact controlled transformations for the inspector's sample."""

import pickle

import numpy as np
import pandas as pd
import shapely as sh
from compare import W, coords
from perturb import experiments

raw = pickle.load(open(W / "evaluation.wkb", "rb"))
rows = pd.read_csv(W / "sensitivity.csv")
samples = {}
for i in rows.row.unique():
    if i < 0:
        continue
    a = [sh.transform(sh.from_wkb(v), lambda x: x - coords[i]) for v in raw[i]]
    samples[i] = {}
    for label, g in experiments(a, np.random.default_rng(523 + int(i))):
        if label.startswith(("P3", "P4", "P5")) or label == "roadbase":
            samples[i][label] = [
                sh.to_wkb(sh.transform(v, lambda x: x + coords[i])) for v in g
            ]
pickle.dump(samples, open(W / "examples.pkl", "wb"), protocol=5)
