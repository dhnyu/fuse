"""Current formal-training configuration materialization and scheduling."""

from __future__ import annotations

import copy
import hashlib
from typing import Any

import torch

from sec_3_5_contrastive_learning_of_the_scene_encoder.settings import canonical_json_bytes
from sec_3_5_contrastive_learning_of_the_scene_encoder.centers import physical_profile_id


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def configuration_seed(root_seed: int, configuration_id: str) -> int:
    payload = {
        "namespace": f"training/{configuration_id}",
        "root_seed": int(root_seed),
        "schema_version": "2.0.0",
    }
    return int.from_bytes(hashlib.sha256(canonical_json_bytes(payload)).digest()[:8], "big") % (2**31)


def _current_scientific_row(row: dict[str, Any]) -> dict[str, Any]:
    required = (
        "configuration_id",
        "d",
        "d_c",
        "K_aug",
        "augmentation_intensity",
        "ema_momentum",
        "peak_learning_rate",
    )
    missing = [key for key in required if key not in row]
    if missing:
        raise ValueError(f"current training row is incomplete: {', '.join(missing)}")
    if row["d"] != row["d_c"] or int(row["d"]) not in (64, 128, 256):
        raise ValueError("current training dimension contract mismatch")
    if int(row["K_aug"]) not in (4, 8, 16):
        raise ValueError("current augmentation-bank size mismatch")
    if float(row["augmentation_intensity"]) not in (0.5, 1.0, 2.0):
        raise ValueError("current augmentation intensity mismatch")
    if float(row["ema_momentum"]) not in (0.990, 0.999):
        raise ValueError("current EMA momentum mismatch")
    if float(row["peak_learning_rate"]) not in (1e-3, 2e-3, 3e-3, 5e-3):
        raise ValueError("current peak learning-rate mismatch")
    return {key: row[key] for key in required if key != "configuration_id"}


def materialize_hyperparameter_configuration(
    row: dict[str, Any], base_training: dict[str, Any], base_model: dict[str, Any]
) -> dict[str, Any]:
    """Materialize one current 11-row OFAT configuration without starting a run."""
    scientific = _current_scientific_row(row)
    training = copy.deepcopy(base_training)
    model = copy.deepcopy(base_model)
    dimension = int(scientific["d"])
    model["model"].update(
        {"d": dimension, "d_c": dimension, "head_dimension": dimension // 4, "ffn_dimension": 2 * dimension}
    )
    profile = physical_profile_id(scientific["augmentation_intensity"])
    training["training"].update(
        {
            "profile_id": profile,
            "logical_k": int(scientific["K_aug"]),
            "root_seed": configuration_seed(
                int(base_training["training"]["root_seed"]), row["configuration_id"]
            ),
        }
    )
    training["optimizer"]["peak_learning_rate"] = float(scientific["peak_learning_rate"])
    training["ema"]["coefficient"] = float(scientific["ema_momentum"])
    training["queue"]["embedding_dimension"] = dimension
    prohibited = {"lambda_IP", "lambda_ip", "information_preservation_weight", "reconstruction_loss"}
    if prohibited & set(training.get("objective", {})):
        raise ValueError("current training configuration contains a removed objective")
    scientific_hash = digest(scientific)
    return {
        "configuration_id": row["configuration_id"],
        "scientific_hash": scientific_hash,
        "model_family": row.get("model_family", "FM"),
        "bank_binding": {"profile_id": profile, "effective_k": int(scientific["K_aug"])},
        "scientific": scientific,
        "training": training,
        "model": model,
        "formal_authorized": False,
        "evaluation_ancestry": False,
    }


def training_learning_rate(
    update: int, peak: float, maximum_epochs: int = 200, steps_per_epoch: int = 76, warmup_epochs: int = 10
) -> float:
    maximum = maximum_epochs * steps_per_epoch
    warmup = warmup_epochs * steps_per_epoch
    if update < 1 or update > maximum:
        raise ValueError("optimizer update outside schedule")
    if update <= warmup:
        return peak * update / warmup
    import math

    return 0.5 * peak * (1.0 + math.cos(math.pi * (update - warmup) / (maximum - warmup)))


class ExactScheduler:
    def __init__(
        self,
        optimizer: torch.optim.Optimizer,
        peak: float,
        completed_updates: int = 0,
        *,
        steps_per_epoch: int = 76,
        maximum_epochs: int = 200,
        warmup_epochs: int = 10,
    ) -> None:
        self.optimizer, self.peak, self.completed_updates = optimizer, float(peak), int(completed_updates)
        if min(steps_per_epoch, maximum_epochs, warmup_epochs) < 1:
            raise ValueError("Invalid schedule dimensions")
        self.schedule = dict(
            steps_per_epoch=steps_per_epoch, maximum_epochs=maximum_epochs, warmup_epochs=warmup_epochs
        )

    def set_for_next_update(self) -> float:
        value = training_learning_rate(self.completed_updates + 1, self.peak, **self.schedule)
        for group in self.optimizer.param_groups:
            group["lr"] = value
        return value

    def advance(self) -> None:
        self.completed_updates += 1

    def state_dict(self) -> dict[str, Any]:
        return {"completed_updates": self.completed_updates, "peak": self.peak, "schedule": self.schedule}

    def load_state_dict(self, state: dict[str, Any]) -> None:
        if "schedule" in state and state["schedule"] != self.schedule:
            raise ValueError("scheduler dimensions mismatch")
        if float(state["peak"]) != self.peak:
            raise ValueError("scheduler peak mismatch")
        self.completed_updates = int(state["completed_updates"])
