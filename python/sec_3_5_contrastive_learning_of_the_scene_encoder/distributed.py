"""current training scientific worker: DDP updates, validation, staging, and exact restore.

This module contains no authority publication, ledger writer, acceptance, target,
or v1 control-plane dependency. Rank zero communicates with the sole controller.
"""

from __future__ import annotations

import os
import random
from typing import Any

import numpy as np
import torch
import torch.distributed as dist

from sec_3_5_contrastive_learning_of_the_scene_encoder.contrastive import (
    derive_seed,
)


def configure_process(config: dict[str, Any], rank: int) -> torch.device:
    os.environ["CUBLAS_WORKSPACE_CONFIG"] = config["numeric"]["cublas_workspace_config"]
    for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "1"
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True, warn_only=False)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    seed = int(config["training"]["root_seed"])
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.set_device(rank)
    torch.cuda.manual_seed(seed + rank)
    return torch.device("cuda", rank)


def all_gather_tensor(value: torch.Tensor) -> torch.Tensor:
    values = [torch.empty_like(value) for _ in range(dist.get_world_size())]
    dist.all_gather(values, value)
    return torch.cat(values)


def selected_pair(
    scene: str, available: tuple[int, ...], config: dict[str, Any], epoch: int
) -> tuple[int, int]:
    generator = torch.Generator().manual_seed(
        derive_seed(
            config,
            "training-view-selection",
            epoch=epoch,
            global_rank=0,
            operation="two-views-without-replacement",
            scene_id=scene,
        )
    )
    order = torch.randperm(len(available), generator=generator).tolist()
    return available[order[0]], available[order[1]]


def retrieval_rank_diagnostics(similarities: torch.Tensor, positive: torch.Tensor) -> dict[str, float]:
    """Compute dissertation supplementary ranks without affecting selection."""
    order = torch.argsort(similarities, dim=1, descending=True, stable=True)
    ranks = torch.nonzero(order == positive[:, None], as_tuple=False)[:, 1] + 1
    if ranks.numel() != similarities.shape[0]:
        raise ValueError("VALIDATION_RANK_COVERAGE_MISMATCH")
    rank_values = ranks.float()
    return {
        "MRR": float((1.0 / rank_values).mean()),
        "HIT@1": float((ranks <= 1).float().mean()),
        "HIT@5": float((ranks <= 5).float().mean()),
        "HIT@10": float((ranks <= 10).float().mean()),
    }
