"""§3.5 verify reference initialization, step identities and selected state."""

import sys

sys.path.insert(0, "python")
from supplementary.fm_sum import *
import torch, pandas as pd
from sec_3_5_contrastive_learning_of_the_scene_encoder.contrastive import (
    training_batch_digest,
    state_content_digest,
)
from sec_3_5_contrastive_learning_of_the_scene_encoder.distributed import selected_pair
from sec_3_5_contrastive_learning_of_the_scene_encoder.sampler import logical_groups, rotating_padding_state

v, ref = values()
cp = torch.load(ref["checkpoint"], map_location="cpu", weights_only=False)
fresh = OWS / "model_runs/FM"
cmp = torch.load(fresh / "epoch_060.pt", map_location="cpu", weights_only=False)
assert state_content_digest(cp["online_model"]) == state_content_digest(cmp["online_model"])
D = ROOT / "diagnostics"
D.mkdir(exist_ok=True)
t = pd.DataFrame(cp["training_trace"])
t.to_csv(D / "historical_training.csv", index=False)
pd.DataFrame(cp["validation_trace"]).to_csv(D / "historical_validation.csv", index=False)
seed = v["config"]["training"]["root_seed"]
digests = []
for epoch in range(1, 61):
    for a in logical_groups(rotating_padding_state(v["data"].training_scenes, seed, epoch - 1), 32):
        digests.append(
            training_batch_digest(a, [selected_pair(s, v["data"].views[s], v["config"], epoch) for s in a])
        )
assert t.batch_identity_digest.tolist() == digests
tr = pd.read_json(fresh / "training.jsonl", lines=True).iloc[: len(t)]
assert np.allclose(tr.gradient_norm, t.gradient_norm, rtol=1e-6)
write(
    D / "reference.json",
    dict(
        reference=ref,
        verified_steps=len(t),
        online_model=state_content_digest(cp["online_model"]),
        equivalent_training_trace=str(fresh / "training.jsonl"),
        bank="main_1.0x",
        prepared=str(
            __import__(
                "sec_3_5_contrastive_learning_of_the_scene_encoder.optimization", fromlist=["*"]
            ).config()["prepared_cache"]
        ),
        init=read(fresh / "result.json")["initial_hash"],
    ),
)
