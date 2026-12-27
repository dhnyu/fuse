import multiprocessing as mp
import os
from pathlib import Path

import numpy as np
import pandas as pd
from sec_3_5_contrastive_learning_of_the_scene_encoder import optimization as rt
from sec_3_5_contrastive_learning_of_the_scene_encoder.files import effective
from source500 import W

scenes = pd.read_csv(W / "training.csv").scene_id.tolist()
ids = {s: i for i, s in enumerate(scenes)}
v = np.load(W / "view_ids.npy")
config = effective(Path(os.environ["D"]) / "experiments/ablation10_20261119", "FM")[
    "training"
]
assert config["training"]["root_seed"] == 152973715
seeds = [152973715, 101, 202]


def make(args):
    s, e = args
    config["training"]["root_seed"] = s
    batch = rt.logical_groups(rt.rotating_padding_state(scenes, s, e - 1))
    return [
        [(ids[k], *rt.selected_pair(k, tuple(range(1, 9)), config, e)) for k in group]
        for group in batch
    ]


if __name__ == "__main__":
    assert (np.diff(v, axis=1) > 0).all()
    with mp.get_context("fork").Pool(12) as pool:
        for s in seeds:
            np.save(
                W / f"order{s}.npy",
                np.array(pool.map(make, [(s, e) for e in range(1, 201)], 1)),
            )
            print(s)
