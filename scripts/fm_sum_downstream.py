"""Reuse frozen 20261130 Phase 2C nested CV and FM out-of-fold predictions."""

from supplementary.fm_sum import ROOT, REF, sha, read
import supplementary.downstream_prediction as dp
import pandas as pd, numpy as np

source = dp.root()
out = ROOT / "downstream"
out.mkdir(exist_ok=True)
assert dp.scene().scene_id.tolist() == read(ROOT / "retrieval/scene_ids.json")
fm = dp.models().query("model_id=='FM'").copy()
assert fm.embedding_sha256.iloc[0] == sha(REF / "FM/embeddings.npy")
for sub in ["phase2a", "phase2b", "contracts"]:
    if not (out / sub).exists():
        (out / sub).symlink_to(source / sub, target_is_directory=True)
(out / "manifest").mkdir(exist_ok=True)
(out / "resources").mkdir(exist_ok=True)
b = pd.read_parquet(source / "manifest/model_binding.parquet").query("model_id=='FM'").copy()
assert np.array_equal(b.set_index("scene_id").loc[dp.scene().scene_id].embedding_row_index, np.arange(9000))
b["model_id"] = "FM-Sum"
b[["model_id", "scene_id", "embedding_row_index"]].to_parquet(
    out / "manifest/model_binding.parquet", index=False
)
path = ROOT / "embeddings/FM-Sum/embeddings.npy"
fm = fm.assign(model_id="FM-Sum", embedding_path=str(path), embedding_sha256=sha(path))
dp.root = lambda: out
dp.models = lambda: fm
receipts = dp.experiment_model("FM-Sum")
frames = []
from pathlib import Path

for p in receipts:
    folder = Path(p).parent
    a = pd.read_parquet(folder / "predictions.parquet")
    b = pd.read_parquet(
        source / "checkpoints" / folder.name.replace("__FM-Sum__", "__FM__") / "predictions.parquet"
    )
    for k in ["scene_id", "observed", "outer_fold", "predictor"]:
        assert np.array_equal(a[k], b[k])
    frames.extend([a, b])
df = pd.concat(frames)
rows = []
for keys, g in df.groupby(["model_id", "target_id", "cv_scheme", "predictor"]):
    rows.append(
        dict(
            zip(["model", "target", "scheme", "predictor"], keys),
            n=len(g),
            **dp.metrics(g.observed.to_numpy(), g.predicted.to_numpy()),
        )
    )
pd.DataFrame(rows).to_csv(out / "comparison.csv", index=False)
