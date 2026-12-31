import numpy as np
import pandas as pd
import torch
from data import kinds, move, raw, root, take, w
from encoder import load_entity_encoder
from objective import config as cfg

splits = ["training", "validation", "evaluation"]
legacy = ["E0", "E1", "E2-15", "E2-60"]
modern = ["E3", "E4", "E5"]
stages = ["position", "geometry", "semantic", "environment", "fused"]


def metadata(split, k):
    if split == "evaluation":
        return np.load(w / f"meta/{k}.npy", mmap_mode="r")
    return pd.read_parquet(root / f"{split}_{k}.parquet").to_records(index=False)


def indices(split, k):
    return np.load(root / f"{split}_{k}_panel.npz")


def sample():
    rng = np.random.default_rng(cfg["probe_seed"])
    for split in splits:
        for k in kinds:
            meta = metadata(split, k)
            ids = meta["source"] if split == "evaluation" else pd.factorize(meta["source_entity_id"])[0]
            order = rng.permutation(len(ids))
            u = order[np.unique(ids[order], return_index=True)[1]]
            rng.shuffle(u)
            ix = u[: cfg["probe_train" if split == "training" else "probe_" + split]]
            start = len(ix)
            if split == "evaluation":
                # Include the entire novel-source subset, one observation per source.
                extra = u[np.load(root / f"{split}_{k}_new.npy")[u]]
                ix = np.unique(np.r_[u[: cfg["gallery"]], extra], return_index=True)[1]
                ix = np.r_[u[: cfg["gallery"]], extra][np.sort(ix)]
            assert len(np.unique(ids[ix])) == len(ix)
            print(split, k, len(ix))
            np.savez(root / f"{split}_{k}_panel.npz", ix=ix, n=start)


def path(model, split, k):
    return root / f"{model}_{split}_{k}.pt"


def features(net, k, a):
    return {key: v for key, v in net.encode_type(k, a).items() if key != "geometry" or k != "P"}


@torch.inference_mode()
def modern_features(model):
    v = model[:2]
    net = load_entity_encoder(root / v / ("e0.pt" if "-" in model else "encoder.pt"))
    for split in splits:
        for k in kinds:
            a = move(take(raw(split, k), indices(split, k)["ix"]), "cpu")
            torch.save(features(net, k, a), path(model, split, k))


if __name__ == "__main__":
    import sys

    if len(sys.argv) == 1:
        sample()
    for v in sys.argv[1:]:
        modern_features(v + "-0")
        modern_features(v)
