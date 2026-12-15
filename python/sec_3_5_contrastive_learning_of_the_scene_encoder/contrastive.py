"""Deterministic training primitives for the current reduced model."""

from __future__ import annotations

import hashlib
import math
from typing import Any, Sequence

import numpy as np
import torch
from torch import nn

from sec_3_5_contrastive_learning_of_the_scene_encoder.settings import canonical_json_bytes
from sec_3_5_contrastive_learning_of_the_scene_encoder.data import ragged_collate


def validate_current_batch_lookup(local_ids, global_ids, *, global_embedding_rows, queue, context=None):
    if global_ids.numel() != global_embedding_rows or not torch.all(
        (local_ids[:, None] == global_ids).sum(1) == 1
    ):
        raise ValueError("Each query must have exactly one positive in the gathered batch")
    if not len(queue["values"]) == len(queue["scene_ids"]) == len(queue["centers"]):
        raise ValueError("Negative queue and scene IDs differ")


SCHEMA_VERSION = "1.0.0"
SUPPLEMENT_NAME = "current-deterministic-training-v1"
MODALITIES = ("relative", "geometry", "semantic", "environmental")


def canonical_digest(value: Any) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def seed_payload(
    config: dict[str, Any],
    role: str,
    epoch: int = 0,
    global_rank: int = 0,
    worker_id: int = 0,
    operation: str = "default",
    **extra: Any,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "supplement_name": SUPPLEMENT_NAME,
        "root_run_seed": int(config["training"]["root_seed"]),
        "p6_aggregate_acceptance_id": config["parents"]["p6_aggregate_acceptance_id"],
        "scene_index_id": config["parents"]["scene_index_id"],
        "role": role,
        "epoch": int(epoch),
        "global_rank": int(global_rank),
        "worker_id": int(worker_id),
        "stochastic_operation": operation,
        **extra,
    }


def derive_seed(
    config: dict[str, Any],
    role: str,
    epoch: int = 0,
    global_rank: int = 0,
    worker_id: int = 0,
    operation: str = "default",
    **extra: Any,
) -> int:
    digest = hashlib.sha256(
        canonical_json_bytes(seed_payload(config, role, epoch, global_rank, worker_id, operation, **extra))
    ).digest()
    return int.from_bytes(digest[:8], "big", signed=False) & ((1 << 63) - 1)


def uniform01(config: dict[str, Any], role: str, **fields: Any) -> float:
    value = derive_seed(config, role, **fields)
    return (value >> 10) * (2.0**-53)


def scene_numeric_id(scene_id: str) -> int:
    return int.from_bytes(hashlib.sha256(scene_id.encode("utf-8")).digest()[:8], "big") & ((1 << 63) - 1)


def collate(samples: Sequence[dict[str, Any]], vocabulary: dict[str, Any]) -> dict[str, Any]:
    result = ragged_collate(samples)
    result["scene_center_5186"] = torch.stack([sample["scene_center_5186"] for sample in samples]).to(
        torch.float32
    )
    result["scene_numeric_ids"] = torch.tensor(
        [scene_numeric_id(value) for value in result["scene_ids"]], dtype=torch.int64
    )
    result["category_mask_indices"] = {key: int(value["mask"]) for key, value in vocabulary.items()}
    return result


def to_device(value: Any, device: torch.device, key: str = "") -> Any:
    if isinstance(value, torch.Tensor):
        if key in {"part_coordinates_xy_m_scientific", "ring_coordinates_xy_m_scientific"}:
            return value
        return value.to(device, non_blocking=False)
    if isinstance(value, dict):
        return {name: to_device(item, device, name) for name, item in value.items()}
    if isinstance(value, list):
        return value
    return value


def deterministic_relation_layer(
    layer: nn.Module, values: torch.Tensor, edge_index: torch.Tensor, relation: torch.Tensor
) -> torch.Tensor:
    count = values.shape[0]
    if edge_index.shape[1] == 0:
        message = torch.zeros_like(values)
    else:
        source, destination = edge_index
        if source.numel() > 1 and not torch.all(source[1:] >= source[:-1]):
            raise ValueError("relation edges must be source-sorted for deterministic segment reduction")
        query = layer.query(values).view(count, layer.heads, layer.head_dimension)
        key = layer.key(values).view(count, layer.heads, layer.head_dimension)
        val = layer.value(values).view(count, layer.heads, layer.head_dimension)
        score = (query[source] * key[destination]).sum(-1) / math.sqrt(layer.head_dimension)
        score = score + torch.einsum("er,hr->eh", relation, layer.relation_bias)
        lengths = torch.bincount(source, minlength=count)
        maxima = torch.segment_reduce(score, "max", lengths=lengths)
        exponent = torch.exp(score - maxima[source])
        denominator = torch.segment_reduce(exponent, "sum", lengths=lengths)
        weight = exponent / denominator[source]
        relation_message = torch.einsum("hdr,er->ehd", layer.relation_value, relation)
        edge_message = weight[:, :, None] * (val[destination] + relation_message)
        aggregate = torch.segment_reduce(edge_message, "sum", lengths=lengths)
        message = layer.output(aggregate.flatten(1))
    intermediate = layer.norm_attention(values + layer.dropout(message))
    return layer.norm_ffn(intermediate + layer.dropout(layer.ffn(intermediate)))


def local_infonce_sum(
    q1: torch.Tensor,
    q2: torch.Tensor,
    global_k1: torch.Tensor,
    global_k2: torch.Tensor,
    local_centers: torch.Tensor,
    global_centers: torch.Tensor,
    local_ids: torch.Tensor,
    global_ids: torch.Tensor,
    queue: dict[str, Any],
    temperature: float,
    exclusion_m: float,
    identity_diagnostic_context: dict[str, Any] | None = None,
) -> tuple[torch.Tensor, int]:
    validate_current_batch_lookup(
        local_ids,
        global_ids,
        global_embedding_rows=global_k1.shape[0],
        queue=queue,
        context=identity_diagnostic_context,
    )
    keys = torch.cat((global_k1, global_k2), 0)
    key_centers = torch.cat((global_centers, global_centers), 0)
    key_ids = torch.cat((global_ids, global_ids), 0)
    losses = []
    for queries, positives in ((q1, global_k2), (q2, global_k1)):
        for local_index in range(queries.shape[0]):
            query = queries[local_index]
            scene_id = local_ids[local_index]
            global_index = torch.nonzero(global_ids == scene_id).flatten()
            positive = positives[int(global_index[0])]
            distance = torch.linalg.vector_norm(key_centers - local_centers[local_index], dim=1)
            valid = (key_ids != scene_id) & (distance >= exclusion_m)
            negatives = [keys[valid]] if valid.any() else []
            valid_count = int(queue["valid_count"])
            if valid_count:
                qdistance = torch.linalg.vector_norm(
                    queue["centers"][:valid_count] - local_centers[local_index], dim=1
                )
                qvalid = (queue["scene_ids"][:valid_count] != scene_id) & (qdistance >= exclusion_m)
                if qvalid.any():
                    negatives.append(queue["values"][:valid_count][qvalid])
            positive_logit = (query * positive).sum().reshape(1) / temperature
            negative_logits = (
                torch.cat([query @ item.T for item in negatives]) / temperature
                if negatives
                else positive_logit.new_empty(0)
            )
            losses.append(
                -positive_logit[0] + torch.logsumexp(torch.cat((positive_logit, negative_logits)), 0)
            )
    return torch.stack(losses).sum(), len(losses)


def empty_queue(device: torch.device, capacity: int = 8192, dimension: int = 64) -> dict[str, Any]:
    return {
        "values": torch.zeros((capacity, dimension), dtype=torch.float32, device=device),
        "scene_ids": torch.zeros(capacity, dtype=torch.int64, device=device),
        "centers": torch.zeros((capacity, 2), dtype=torch.float32, device=device),
        "pointer": 0,
        "valid_count": 0,
        "enqueue_count": 0,
    }


@torch.no_grad()
def enqueue(
    queue: dict[str, Any], values: torch.Tensor, scene_ids: torch.Tensor, centers: torch.Tensor
) -> None:
    capacity = queue["values"].shape[0]
    for value, scene_id, center in zip(values, scene_ids, centers, strict=True):
        pointer = int(queue["pointer"])
        queue["values"][pointer].copy_(value)
        queue["scene_ids"][pointer].copy_(scene_id)
        queue["centers"][pointer].copy_(center)
        queue["pointer"] = (pointer + 1) % capacity
        queue["valid_count"] = min(capacity, int(queue["valid_count"]) + 1)
        queue["enqueue_count"] = int(queue["enqueue_count"]) + 1


def _state_hash_update(digest: Any, value: Any) -> None:
    if isinstance(value, torch.Tensor):
        tensor = value.detach().cpu().contiguous()
        digest.update(
            b"tensor\0" + str(tensor.dtype).encode() + b"\0" + canonical_json_bytes(list(tensor.shape))
        )
        digest.update(tensor.numpy().tobytes())
    elif isinstance(value, np.ndarray):
        array = np.ascontiguousarray(value)
        digest.update(
            b"ndarray\0" + str(array.dtype).encode() + b"\0" + canonical_json_bytes(list(array.shape))
        )
        digest.update(array.tobytes())
    elif isinstance(value, dict):
        digest.update(b"dict\0")
        for key in sorted(value, key=lambda item: str(item)):
            _state_hash_update(digest, str(key))
            _state_hash_update(digest, value[key])
    elif isinstance(value, (list, tuple)):
        digest.update(("tuple" if isinstance(value, tuple) else "list").encode() + b"\0")
        for item in value:
            _state_hash_update(digest, item)
    elif isinstance(value, bytes):
        digest.update(b"bytes\0" + value)
    else:
        digest.update(b"scalar\0" + canonical_json_bytes(value))


def state_content_digest(value: Any) -> str:
    digest = hashlib.sha256()
    _state_hash_update(digest, value)
    return digest.hexdigest()


def training_batch_digest(scene_ids: Sequence[str], view_pairs: Sequence[tuple[int, int]]) -> str:
    return canonical_digest(
        [
            {"scene_id": scene, "views": list(views)}
            for scene, views in zip(scene_ids, view_pairs, strict=True)
        ]
    )
