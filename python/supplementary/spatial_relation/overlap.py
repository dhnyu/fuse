"""Directed G0 receiver-neighbor source-pair reuse across splits."""

import numpy as np
import pandas as pd
from data import frame, ip, kinds, load, raw, w
from data import root as ae
from graph import root


def batches(split):
    for p in sorted(
        (
            ip
            / (
                "orig"
                if split == "training"
                else ("val" if split == "validation" else "eval")
            )
        ).glob("*.pt")
    ):
        data = load(p)
        for x, _ in (
            [data]
            if split == "evaluation"
            else (data[:1] if split == "validation" else data)
        ):
            yield x


def source_keys(split):
    result = []
    for j, k in enumerate(kinds):
        t = raw(split, k)
        assert t["local"].max() < 10000
        if split == "evaluation":
            src = np.load(w / f"meta/{k}_source.npy")
            ids = np.load(w / f"meta/{k}.npy", mmap_mode="r")["source"]
            values = vocab[k].get_indexer(src)[ids]
        else:
            source = pd.read_parquet(
                ae / f"{split}_{k}.parquet"
            ).source_entity_id.to_numpy("S")
            if split == "training":
                vocab[k] = pd.Index(pd.unique(source))
            values = vocab[k].get_indexer(source)
        result.append(
            pd.Series(
                np.where(values < 0, -1, values + j * 3000000),
                index=t["scene"].numpy().astype(np.int64) * 10000 + t["local"].numpy(),
            )
        )
    return pd.concat(result)


vocab = {}
train = None
records = []
for split in ["training", "validation", "evaluation"]:
    keys = source_keys(split)
    assert keys.index.is_unique
    ids = pd.Index(frame(split).scene_id)
    fragments = []
    total = matches = observations = 0
    for x in batches(split):
        scenes = ids.get_indexer(x["scene_ids"])
        rows = (
            scenes[x["entity_scene_index"].numpy()] * 10000
            + x["entities"]["local_entity_id"].numpy()
        )
        nodes = keys.loc[rows].values
        a, b = nodes[x["edges"]["edge_index"].numpy()]
        pair = a * 10000000 + b
        total += len(pair)
        observations += len(nodes)
        if split == "training":
            fragments.append(pair)
        else:
            ix = np.searchsorted(train, pair)
            matches += ((a >= 0) & (b >= 0) & (train[ix] == pair)).sum()
    assert observations == len(keys)
    if split == "training":
        train = np.r_[np.unique(np.concatenate(fragments)), np.iinfo(np.int64).max]
        assert total == 27313714
        matches = total
    records.append(
        {
            "split": split,
            "observations": observations,
            "known": (keys >= 0).sum(),
            "edges": total,
            "shared": matches,
            "ratio": matches / total,
        }
    )
    print(records[-1])
pd.DataFrame(records).to_csv(root / "overlap.csv", index=False)
