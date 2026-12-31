"""Validate all exported rows and keys, including the independent probe and search sets."""

import hashlib
import json
from pathlib import Path

import ablation5_runtime as rt
import numpy as np
import pandas as pd
import torch
from data import frame, kinds, load, parts, raw, root
from encoder import load_entity_encoder
from objective import config
from panel import indices, metadata, modern, path, splits
from probe import models
from reference import batches, network
from replay import replay

_, _, record = rt.parameters("FM")
selected = load(Path(record["payload"]))["online_model"]
assert all(torch.equal(t, selected[key]) for key, t in network("E1").state_dict().items())
for v in modern:
    base = root / v
    for epoch in range(config["epochs"] + 1):
        bundle = load(base / f"e{epoch}.pt")
        assert bundle["config"] == config and bundle["epoch"] == epoch and bundle["variant"] == v
        for group in ["encoder", "decoder"]:
            assert all(torch.isfinite(t).all() for t in bundle[group].values())
    a = pd.read_csv(base / "native.csv")
    assert (
        len(a) == 36
        and np.isfinite(a[["dist", "x", "y", "median", "p95", "lc", "support"]]).all().all()
    )
for k in kinds:
    probe = pd.read_csv(root / f"probe_{k}.csv")
    ret = pd.read_csv(root / f"retrieval_{k}.csv")
    for table in (probe, ret):
        assert not table.duplicated(["stage", "group", "model"]).any()
        assert set(table[table.stage == "fused"].model) == set(models)
        assert len(table[table.stage == "context"]) == 8
        assert len(table[table.stage == "geometry"]) == (0 if k == "P" else 22)
    queries = pd.read_parquet(root / f"queries_{k}.parquet")
    assert (queries.groupby(["group", "model", "stage"]).size() == config["queries"]).all()
# The existing evaluation inspector stores separate arrays. Verify all inputs in FM row order.
inputs = {k: raw("evaluation", k) for k in kinds}
start = {k: 0 for k in kinds}
ids = []
for x, g in batches("evaluation"):
    ids.extend(x["scene_ids"])
    for k in kinds:
        b = parts(x, g, k)
        j = start[k]
        for name, t in b.items():
            assert torch.equal(t, inputs[k][name][j : j + len(t)].to(t.dtype)), (name, k, j)
        start[k] += len(b["xy"])
assert ids == frame("evaluation").scene_id.tolist()
assert all(start[k] == len(inputs[k]["local"]) for k in kinds)
print("Evaluation inputs identical", start)
results = []
for v in modern:
    checkpoint = root / v / "encoder.pt"
    net = load_entity_encoder(checkpoint)
    for split in splits:
        seen = {k: 0 for k in kinds}
        hashes = {k: hashlib.sha256() for k in kinds}
        for batch in replay(checkpoint, split):
            k = batch["kind"]
            h = batch["h"]
            assert len(h) == len(batch["scene_id"]) == len(batch["entity_id"]) and h.shape[1] == 128
            assert torch.isfinite(h).all() and not h.requires_grad
            hashes[k].update(h.numpy().tobytes())
            seen[k] += len(h)
        for k in kinds:
            assert seen[k] == len(metadata(split, k))
            idx = indices(split, k)["ix"]
            assert len(load(path(v, split, k))["fused"]) == len(idx)
            results.append(
                {"model": v, "split": split, "kind": k, "n": seen[k], "sha256": hashes[k].hexdigest()}
            )
        print(v, split, seen)
(root / "replay.json").write_text(json.dumps(results, indent=2))
print("PASS")
