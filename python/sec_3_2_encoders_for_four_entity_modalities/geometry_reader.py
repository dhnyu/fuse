"""S10 common pre-MLP Fourier features (dissertation eq:mag-phase).

Calls the unchanged accepted GPU function on one original scene at a time.
No checkpoint, learned projection, relation layer, training or S11 lifecycle.
"""

from pathlib import Path
import hashlib
import torch

from sec_3_5_contrastive_learning_of_the_scene_encoder.cache_io import require, digest, file_hash, load
from sec_3_5_contrastive_learning_of_the_scene_encoder.data import GEOMETRY_LAYOUT_VERSION

SCHEMA = "s10-fourier-v1"
ROOT = Path(__file__).resolve().parents[1]


def tensor_hash(value):
    return hashlib.sha256(value.detach().cpu().contiguous().numpy().tobytes()).hexdigest()


def source_record(sample, file_record, original, configuration, implementation):
    require(
        sample["split"] == "evaluation" and sample["view_id"] == "original" and sample["profile"] is None,
        "GEOMETRY_ORIGINAL_ONLY",
    )
    require(
        sample["geometry"]["part_coordinates_xy_m"].dtype == torch.float32
        and sample["geometry"]["ring_coordinates_xy_m"].dtype == torch.float32,
        "GEOMETRY_INPUT_DTYPE",
    )
    order = torch.stack((sample["entities"]["local_entity_id"], sample["entities"]["entity_type"]), dim=1)
    width = int(configuration["radial_frequencies"]) * int(configuration["angular_orientations"])
    identity = {
        "schema": SCHEMA,
        "scene_id": sample["scene_id"],
        "original_manifest_id": original["artifact_id"],
        "original_payload_sha256": file_record["sha256"],
        "preprocessing_id": original["body"]["preprocessing_id"],
        "preprocessing_sha256": original["body"]["preprocessing_sha256"],
        "categories_sha256": original["body"]["categories_sha256"],
        "geometry_configuration_sha256": digest(configuration),
        "implementation_sha256": implementation["sha256"],
        "runtime_id": original["body"]["runtime_id"],
        "generation_id": original["body"]["generation_id"],
        "geometry_layout_version": GEOMETRY_LAYOUT_VERSION,
        "entity_order_sha256": tensor_hash(order),
        "dtype": "torch.float32",
        "shapes": [[len(order), width], [len(order), 2 * width]],
    }
    return {**identity, "cache_key": digest(identity)}


def validate_features(values, record):
    require(isinstance(values, (tuple, list)) and len(values) == 2, "GEOMETRY_TENSORS")
    for value, shape in zip(values, record["shapes"], strict=True):
        require(
            isinstance(value, torch.Tensor)
            and value.device.type == "cpu"
            and value.dtype == torch.float32
            and list(value.shape) == shape
            and bool(torch.isfinite(value).all()),
            "GEOMETRY_TENSOR_CONTRACT",
        )
    return tuple(values)


class GeometryReader:
    """Verify the whole immutable cache; retain at most one shard during inference."""

    def __init__(self, path, original, configuration, cfg):
        self.path = Path(path)
        self.manifest = load(path, "geometry_features")
        body = self.manifest["body"]
        require(
            body["schema"] == SCHEMA and body["original_manifest_id"] == original["artifact_id"],
            "GEOMETRY_ORIGINAL_BINDING",
        )
        for key in (
            "generation_id",
            "runtime_id",
            "scope",
            "model_manifest_id",
            "query_manifest_id",
            "gallery_manifest_id",
            "preprocessing_id",
            "preprocessing_sha256",
            "categories_sha256",
        ):
            require(body[key] == original["body"][key], "GEOMETRY_SOURCE_BINDING:" + key)

        require(
            body["creation"]["device"] == cfg["device"]
            and body["creation"]["seed"] == cfg["inference_seed"]
            and body["creation"]["dtype"] == body["creation"]["default_dtype"] == "torch.float32"
            and body["creation"]["batch_size"] == cfg["batch_size"] == 1
            and body["creation"]["deterministic_algorithms"] is True
            and body["creation"]["tf32"] is False,
            "GEOMETRY_RUNTIME",
        )
        require(
            body["storage"] == {"format": "torch-shards", "scenes_per_shard": 100},
            "GEOMETRY_STORAGE_CONTRACT",
        )
        ids = [r["scene_id"] for r in original["body"]["samples"]]
        require(
            ids == sorted(set(ids)) and body["scene_ids"] == ids and body["scene_count"] == len(ids),
            "GEOMETRY_SCENE_ORDER",
        )
        keys = [g["configuration_sha256"] for g in body["groups"]]
        require(keys == sorted(set(keys)), "GEOMETRY_GROUP_ORDER")
        key = digest(configuration)
        require(key in keys, "GEOMETRY_CONFIG")
        group = body["groups"][keys.index(key)]
        require(
            group["configuration"] == configuration and [r["scene_id"] for r in group["entries"]] == ids,
            "GEOMETRY_MISSING_SCENE",
        )
        self.entries = {r["scene_id"]: r for r in group["entries"]}
        self.files = {r["path"]: r for r in self.manifest["files"]}
        require(len(self.files) == len(self.manifest["files"]), "GEOMETRY_DUPLICATE_FILE")
        for i, entry in enumerate(group["entries"]):
            require(
                entry["path"] == f"{key}/{i // 100:06d}.pt"
                and entry["position"] == i % 100
                and entry["path"] in self.files,
                "GEOMETRY_SHARD_INDEX",
            )
        self.original, self.configuration = original, configuration
        self.original_files = {r["path"]: r for r in original["files"]}
        self.original_rows = {r["scene_id"]: r for r in original["body"]["samples"]}
        self.shard_path, self.shard = None, None

    def get(self, sample):
        sid = sample["scene_id"]
        require(sid in self.entries, "GEOMETRY_MISSING_SCENE")
        entry = self.entries[sid]
        expected = source_record(
            sample,
            self.original_files[self.original_rows[sid]["path"]],
            self.original,
            self.configuration,
            self.manifest["body"]["implementation"],
        )
        require(entry["record"] == expected, "GEOMETRY_ENTITY_SOURCE_BINDING")
        if self.shard_path != entry["path"]:
            path = self.path.parent / entry["path"]
            require(file_hash(path) == self.files[entry["path"]]["sha256"], "GEOMETRY_PAYLOAD")
            self.shard = torch.load(path, map_location="cpu", weights_only=False)
            require(isinstance(self.shard, list) and 1 <= len(self.shard) <= 100, "GEOMETRY_SHARD")
            self.shard_path = entry["path"]
        require(entry["position"] < len(self.shard), "GEOMETRY_MISSING_FEATURE")
        value = self.shard[entry["position"]]
        require(value["record"] == expected, "GEOMETRY_PAYLOAD_BINDING")
        values = validate_features(value["features"], expected)
        require([tensor_hash(x) for x in values] == entry["tensor_sha256"], "GEOMETRY_FEATURE_HASH")
        return values
