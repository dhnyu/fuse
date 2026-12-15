import json
from pathlib import Path
import torch
import yaml
from sec_3_5_contrastive_learning_of_the_scene_encoder.files import sha


def compare(a, b):
    """Exact decoded recursive tensor regression; no floating tolerance."""
    if isinstance(a, torch.Tensor):
        if a.dtype != b.dtype or not torch.equal(a, b):
            raise ValueError("Prepared tensor mismatch")
    elif isinstance(a, dict):
        if set(a) != set(b):
            raise ValueError("Prepared schema mismatch")
        for k in a:
            compare(a[k], b[k])
    elif isinstance(a, (list, tuple)):
        if len(a) != len(b):
            raise ValueError("Prepared length mismatch")
        for x, y in zip(a, b):
            compare(x, y)
    elif a != b:
        raise ValueError("Prepared value mismatch: " + str(a)[:80])


class FreshPreparedData:
    physical_training_role = "training"

    def __init__(self, manifest):
        self.manifest = str(manifest)
        j = json.loads(Path(manifest).read_text())

        self.result = j
        self.index = {}
        for e in self.result["entries"]:
            if sha(e["path"]) != e["sha256"]:
                raise ValueError("Prepared payload checksum mismatch")
            key = (e["role"], e["scene_id"], e["view"])
            if key in self.index:
                raise ValueError("Duplicate prepared identity")
            self.index[key] = e
        self.training_scenes = self.result["training_ids"]
        self.validation_scenes = self.result["validation_ids"]
        self.views = {
            s: tuple(
                sorted(
                    e["view"]
                    for e in self.result["entries"]
                    if e["role"] == "training" and e["scene_id"] == s
                )
            )
            for s in self.training_scenes
        }
        if len(self.training_scenes) < 32 or any(len(v) < 2 for v in self.views.values()):
            raise ValueError("Insufficient distinct training scenes/views")
        self.accesses = []

    def sample(self, role, scene, view):
        row = self.index[(role, scene, view)]
        if sha(row["path"]) != row["sha256"]:
            raise ValueError("Prepared payload checksum mismatch at consumption")
        sample = torch.load(row["path"], map_location="cpu", weights_only=False)
        expected_split = (
            "training"
            if role.startswith("training")
            else "evaluation"
            if role == "evaluation_original"
            else "validation"
        )
        if (
            sample["scene_id"] != scene
            or sample["view_id"] != row["view_id"]
            or sample["split"] != expected_split
        ):
            raise ValueError("Prepared sample identity mismatch")
        self.accesses.append(
            dict(role=role, scene_id=scene, view=view, view_id=row["view_id"], sha256=row["sha256"])
        )
        return sample
