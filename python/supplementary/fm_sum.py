"""Thesis §3.4 type-specific aggregation and §3.5 final FM settings."""

from pathlib import Path
import json, hashlib, os, numpy as np

SPEC = json.loads(Path("config/fm_sum.json").read_text())
ROOT = Path(SPEC["root"])
REF = ROOT.parents[2] / "ablation10_20261119"
OWS = ROOT.parents[1] / "fm_ows/v1"
POST = ROOT.parent.parent
IP = POST / "information_similarity_preservation/v1"
RANDOM = POST / "random_encoder_inspection/v1"


def read(p):
    return json.loads(Path(p).read_text())


def clean(x):
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, np.ndarray)):
        return [clean(v) for v in x]
    if isinstance(x, np.generic):
        return clean(x.item())
    if isinstance(x, float) and not np.isfinite(x):
        return None
    return x


def write(p, x):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".stage")
    tmp.write_text(json.dumps(clean(x), ensure_ascii=False, allow_nan=False, indent=2))
    tmp.replace(p)


def sha(p):
    with open(p, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def values():
    from sec_3_5_contrastive_learning_of_the_scene_encoder.optimization import load_values
    from sec_3_5_contrastive_learning_of_the_scene_encoder.schedule import (
        materialize_hyperparameter_configuration,
    )
    import yaml

    v = load_values("FM")
    selected = read("/mnt/hdd002/dhnyu/fusedata/experiments/ablation10_20261119/FM/selected.json")
    row = selected["source_record"]["scientific_configuration"]["content"]
    r = materialize_hyperparameter_configuration(
        row,
        yaml.safe_load(Path("config/training.yml").read_text()),
        yaml.safe_load(Path("config/model_inputs.yml").read_text()),
    )
    v["config"] = r["training"]
    v["model_config"] = r["model"]
    assert v["config"]["training"]["root_seed"] == selected["seed"]
    return v, selected


def summed(self, values, types, scenes, count):
    # Packed entities only. As in FM, missing groups return an exact zero vector.
    result = values.new_zeros((count, 3, self.dimension))
    for scene in range(count):
        for kind in range(3):
            rows = ((scenes == scene) & (types == kind)).nonzero().flatten()
            if rows.numel():
                result[scene, kind] = values[rows].sum(0)
    return result


def convert(m):
    # Construct the whole seeded FM before dropping scorer, preserving the RNG stream.
    from types import MethodType

    del m.pool
    m._pool = MethodType(summed, m)
    return m
