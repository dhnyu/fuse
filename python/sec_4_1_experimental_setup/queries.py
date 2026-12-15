"""P5 deterministic fixed-query generation from immutable P3 originals."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any, Callable

import pyarrow as pa

import sec_3_5_contrastive_learning_of_the_scene_encoder.augmentation as p4
from sec_3_5_contrastive_learning_of_the_scene_encoder.augmentation_rng import counter_block

SCHEMA_VERSION = "1.0.0"
SUPPLEMENT_ID = "p5-fixed-query-v2"
PROFILE_ID = "main_1.0x"
NAMESPACES = {"validation": "validation-query", "evaluation": "evaluation-query"}
QUERY_INDICES = (0, 1)


def canonical_json(value: Any, *, newline: bool = True) -> bytes:
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return data + (b"\n" if newline else b"")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def stable_id(prefix: str, value: Any) -> str:
    return prefix + sha256_bytes(canonical_json(value))[:24]


def query_seed_payload(
    config: dict[str, Any], namespace: str, scene_id: str, query_index: int
) -> dict[str, Any]:
    if namespace not in NAMESPACES.values():
        raise ValueError("invalid fixed-query namespace")
    if query_index not in QUERY_INDICES:
        raise ValueError("query_index must be 0 or 1")
    return {
        "augmentation_contract_id": config["augmentation_contract_id"],
        "augmenter_implementation_sha256": config["p4_accepted_augmenter_sha256"],
        "namespace": namespace,
        "p3_cache_id": config["p3_cache_id"],
        "profile_id": PROFILE_ID,
        "query_index": query_index,
        "scene_id": scene_id,
        "schema_version": SCHEMA_VERSION,
    }


def query_seed_digest(payload: dict[str, Any]) -> bytes:
    return hashlib.sha256(canonical_json(payload, newline=False)).digest()


def operation_digest_provider(
    root_digest: bytes, expected_profile: str, expected_scene: str, expected_index: int
) -> Callable[..., bytes]:
    """Adapt the P5 root seed to the unchanged P4 counter-draw interface."""

    def provider(
        profile_id: str,
        scene_id: str,
        view: int,
        operation: str,
        entity_id: object | None = None,
        attempt: int | None = None,
    ) -> bytes:
        if (profile_id, scene_id, view) != (expected_profile, expected_scene, expected_index):
            raise ValueError("P5 augmenter seed context mismatch")
        context = {
            "attempt": "NONE" if attempt is None else int(attempt),
            "entity_id": "NONE" if entity_id is None else str(entity_id),
            "operation": str(operation),
        }
        return hashlib.sha256(root_digest + b"\x00" + canonical_json(context, newline=False)).digest()

    return provider


def p4_seed_regression_vector() -> dict[str, str]:
    """Pinned proof that importing the P5 adapter does not alter P4 seed bytes."""
    payload = p4.base_digest("main_1.0x", "scene-regression", 7, "geometry", "road-12", 3)
    return {
        "payload_sha256": payload.hex(),
        "uniform_block_sha256": counter_block(payload, "geometry_jitter_value", 4).hex(),
    }


def _replace_identity(row: dict[str, Any], query_id: str, query_index: int) -> dict[str, Any]:
    value = dict(row)
    value.pop("candidate_id", None)
    value.pop("master_view_id", None)
    value["query_id"] = query_id
    value["query_index"] = query_index
    return value


def _schema_with_query_identity(schema: pa.Schema) -> pa.Schema:
    fields = []
    for field in schema:
        if field.name == "candidate_id":
            fields.append(pa.field("query_id", pa.string()))
        elif field.name == "master_view_id":
            fields.append(pa.field("query_index", pa.int8()))
        else:
            fields.append(field)
    return pa.schema(fields)


QUERY_SCHEMA = pa.schema(
    [
        pa.field("query_id", pa.string()),
        pa.field("namespace", pa.string()),
        pa.field("split", pa.string()),
        pa.field("scene_id", pa.string()),
        pa.field("query_index", pa.int8()),
        pa.field("profile_id", pa.string()),
        pa.field("seed_payload_json", pa.string()),
        pa.field("seed_payload_sha256", pa.string()),
        pa.field("seed_digest", pa.string()),
        pa.field("augmentation_contract_id", pa.string()),
        pa.field("augmenter_implementation_sha256", pa.string()),
        pa.field("parent_cache_id", pa.string()),
        pa.field("parent_branch_id", pa.string()),
        pa.field("parent_tar_sha256", pa.string()),
        pa.field("positive_scene_id", pa.string()),
        pa.field("query_content_sha256", pa.string()),
    ]
    + [
        field
        for field in p4.PARQUET_SCHEMAS["candidates"]
        if field.name not in {"candidate_id", "scene_id", "profile_id", "master_view_id"}
    ]
)

P5_SCHEMAS = {
    "queries": QUERY_SCHEMA,
    **{
        name: _schema_with_query_identity(schema)
        for name, schema in p4.PARQUET_SCHEMAS.items()
        if name != "candidates"
    },
}


def _query_content_hash(tables: dict[str, list[dict[str, Any]]]) -> str:
    def normalized(value: Any) -> Any:
        if isinstance(value, bytes):
            return {"__bytes_sha256__": sha256_bytes(value), "size": len(value)}
        if isinstance(value, float) and not math.isfinite(value):
            return {"__float__": "nan" if math.isnan(value) else "inf" if value > 0 else "-inf"}
        if isinstance(value, dict):
            return {str(key): normalized(item) for key, item in value.items()}
        if isinstance(value, (list, tuple)):
            return [normalized(item) for item in value]
        return value

    logical = {
        name: sorted((normalized(row) for row in rows), key=lambda row: canonical_json(row, newline=False))
        for name, rows in sorted(tables.items())
    }
    return sha256_bytes(canonical_json(logical))


def augment_query(
    scene: dict[str, Any],
    profile: dict[str, Any],
    resources: dict[str, Any],
    config: dict[str, Any],
    namespace: str,
    split: str,
    query_index: int,
    parent_branch_id: str,
    parent_tar_sha256: str,
) -> dict[str, list[dict[str, Any]]]:
    seed_payload = query_seed_payload(config, namespace, scene["scene_id"], query_index)
    root_digest = query_seed_digest(seed_payload)
    provider = operation_digest_provider(root_digest, PROFILE_ID, scene["scene_id"], query_index)
    original_provider = p4.base_digest
    p4.base_digest = provider
    try:
        generated = p4.augment_scene(scene, profile, resources, query_index)
    finally:
        p4.base_digest = original_provider
    query_id = stable_id("fq_", {"supplement": SUPPLEMENT_ID, "seed": root_digest.hex()})
    converted: dict[str, list[dict[str, Any]]] = {}
    candidate = generated.pop("candidates")
    if len(candidate) != 1:
        raise ValueError("P4 augmenter did not return exactly one candidate")
    for name, rows in generated.items():
        converted[name] = [_replace_identity(row, query_id, query_index) for row in rows]
    content_hash = _query_content_hash(converted)
    candidate_row = candidate[0]
    query = {
        "query_id": query_id,
        "namespace": namespace,
        "split": split,
        "scene_id": scene["scene_id"],
        "query_index": query_index,
        "profile_id": PROFILE_ID,
        "seed_payload_json": canonical_json(seed_payload, newline=False).decode("utf-8"),
        "seed_payload_sha256": root_digest.hex(),
        "seed_digest": root_digest.hex(),
        "augmentation_contract_id": config["augmentation_contract_id"],
        "augmenter_implementation_sha256": config["p4_accepted_augmenter_sha256"],
        "parent_cache_id": config["p3_cache_id"],
        "parent_branch_id": parent_branch_id,
        "parent_tar_sha256": parent_tar_sha256,
        "positive_scene_id": scene["scene_id"],
        "query_content_sha256": content_hash,
        **{
            key: value
            for key, value in candidate_row.items()
            if key not in {"candidate_id", "scene_id", "profile_id", "master_view_id"}
        },
    }
    converted["queries"] = [query]
    return converted
