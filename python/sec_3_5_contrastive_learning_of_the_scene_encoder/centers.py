"""§4.1. Join scene centers to batches for distance-based negative filtering."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Mapping

import pyarrow.parquet as pq
import torch

from sec_3_5_contrastive_learning_of_the_scene_encoder.serialization import sha256_file


PROFILE_BY_INTENSITY = {
    0.5: "weak_0.5x",
    1.0: "main_1.0x",
    2.0: "strong_2.0x",
}


class TrainingRuntimeInputError(RuntimeError):
    """A current accepted input cannot satisfy the formal runtime contract."""


def physical_profile_id(intensity: Any) -> str:
    """Resolve a logical S08 intensity to its immutable P4 physical profile."""
    if isinstance(intensity, bool):
        raise TrainingRuntimeInputError("S09_AUGMENTATION_INTENSITY_UNSUPPORTED")
    try:
        return PROFILE_BY_INTENSITY[float(intensity)]
    except (KeyError, TypeError, ValueError) as error:
        raise TrainingRuntimeInputError("S09_AUGMENTATION_INTENSITY_UNSUPPORTED") from error


class SceneCenterIndex:
    def __init__(self, centers, cache_id):
        self.centers = centers
        self.cache_id = cache_id

    @classmethod
    def published(cls, config, cache_id):
        path = Path(config["scene_index"])
        if sha256_file(path) != config["scene_index_sha256"]:
            raise ValueError("Scene index checksum mismatch")
        rows = pq.read_table(path, columns=["scene_id", "center_x", "center_y", "split", "epsg"]).to_pylist()
        centers = {r["scene_id"]: (r["center_x"], r["center_y"], r["split"]) for r in rows}
        if len(centers) != len(rows) or any(r["epsg"] != 5186 for r in rows):
            raise ValueError("Scene ID or CRS mismatch")
        return cls(centers, cache_id)

    def attach(self, sample: Mapping[str, Any], expected_split: str) -> dict[str, Any]:
        scene_id = sample.get("scene_id")
        if not isinstance(scene_id, str) or scene_id not in self.centers:
            raise TrainingRuntimeInputError("S09_SCENE_CENTER_MISSING")
        x, y, split = self.centers[scene_id]
        lineage = sample.get("lineage") or {}
        parent = lineage.get("parent") or {}
        if (
            split != expected_split
            or sample.get("split") != expected_split
            or parent.get("scene_id") != scene_id
            or parent.get("cache_id") != self.cache_id
        ):
            raise TrainingRuntimeInputError("S09_SCENE_CENTER_SAMPLE_LINEAGE_MISMATCH")
        result = dict(sample)
        result["scene_center_5186"] = torch.tensor((x, y), dtype=torch.float64)
        return result
