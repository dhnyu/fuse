"""Current dissertation scene encoder."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import torch
from shapely import Polygon
from torch import nn
import triangle


_FREQUENCY_CACHE: dict[tuple[str, float, float, int, int], torch.Tensor] = {}


def mlp(*layers: Any) -> nn.Sequential:
    return nn.Sequential(*layers)


def projected_block(
    input_dim: int, hidden_dim: int, output_dim: int, dropout: float, final_ln: bool
) -> nn.Sequential:
    layers: list[nn.Module] = [
        nn.Linear(input_dim, hidden_dim),
        nn.LayerNorm(hidden_dim),
        nn.GELU(),
        nn.Dropout(dropout),
        nn.Linear(hidden_dim, output_dim),
    ]
    if final_ln:
        layers.append(nn.LayerNorm(output_dim))
    return nn.Sequential(*layers)


def sinusoidal_position_features(position_m: torch.Tensor, wavelengths: torch.Tensor) -> torch.Tensor:
    phase = 2.0 * torch.pi * position_m[:, :, None] / wavelengths[None, None, :]
    return torch.stack(
        (phase[:, 0].sin(), phase[:, 0].cos(), phase[:, 1].sin(), phase[:, 1].cos()), dim=2
    ).flatten(1)


def relation_set_embedding(relation_mask: torch.Tensor, embedding: nn.Embedding) -> torch.Tensor:
    bits = torch.arange(5, device=relation_mask.device, dtype=torch.uint8)
    active = ((relation_mask[:, None] >> bits[None, :]) & 1).to(embedding.weight.dtype)
    return active @ embedding.weight


def segment_fourier(points: torch.Tensor, frequencies: torch.Tensor) -> torch.Tensor:
    if points.shape[0] < 2:
        return torch.zeros(frequencies.shape[0], dtype=torch.complex64, device=frequencies.device)
    start, end = points[:-1], points[1:]
    delta = end - start
    length = torch.linalg.vector_norm(delta, dim=1)
    midpoint = (start + end) * 0.5
    dot_delta = delta @ frequencies.T
    dot_midpoint = midpoint @ frequencies.T
    response = length[:, None] * torch.exp(-2j * torch.pi * dot_midpoint) * torch.sinc(dot_delta)
    return response.sum(dim=0).to(torch.complex64)


def _triangle_fourier(triangles: np.ndarray, frequencies: torch.Tensor) -> torch.Tensor:
    total = torch.zeros(frequencies.shape[0], dtype=torch.complex64, device=frequencies.device)
    u, v = frequencies[:, 0], frequencies[:, 1]
    for triangle_vertices in triangles:
        tri = torch.as_tensor(triangle_vertices, dtype=torch.float32, device=frequencies.device)
        canonical = torch.tensor([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]], device=frequencies.device)
        source = torch.cat((tri.T, torch.ones((1, 3), device=frequencies.device)), dim=0)
        target = torch.cat((canonical.T, torch.ones((1, 3), device=frequencies.device)), dim=0)
        transform = target @ torch.linalg.inv(source)
        a, b, x0 = transform[0]
        c, d, y0 = transform[1]
        determinant = a * d - b * c
        area = 1.0 / (2.0 * determinant.abs())
        x = (b * y0 - d * x0) / determinant
        y = (c * x0 - a * y0) / determinant
        phase = torch.exp(-2j * torch.pi * (u * x + v * y))
        transformed_u = (u * d - v * c) / determinant
        transformed_v = (v * a - u * b) / determinant
        uv = transformed_u + transformed_v
        epsilon = torch.finfo(torch.float32).eps * 16
        zero_u = transformed_u.abs() <= epsilon
        zero_v = transformed_v.abs() <= epsilon
        zero_uv = uv.abs() <= epsilon
        both_zero = zero_u & zero_v
        safe_u = torch.where(zero_u, torch.ones_like(transformed_u), transformed_u)
        safe_v = torch.where(zero_v, torch.ones_like(transformed_v), transformed_v)
        safe_uv = torch.where(zero_uv, torch.ones_like(uv), uv)
        base_u = torch.exp(-2j * torch.pi * transformed_u)
        base_v = torch.exp(-2j * torch.pi * transformed_v)
        base_uv = torch.exp(-2j * torch.pi * uv)
        response = (transformed_u * (-base_uv) + uv * base_u - transformed_v) / (
            4 * torch.pi**2 * safe_u * safe_v * safe_uv
        )
        response_uv = -(base_u + 2j * torch.pi * transformed_u - 1) / (4 * torch.pi**2 * safe_u**2)
        response_v = ((2j * torch.pi * transformed_u + 1) * base_u - 1) / (4 * torch.pi**2 * safe_u**2)
        response_u = -(base_v + 2j * torch.pi * transformed_v - 1) / (4 * torch.pi**2 * safe_v**2)
        response = torch.where(zero_uv, response_uv, response)
        response = torch.where(zero_v, response_v, response)
        response = torch.where(zero_u, response_u, response)
        response = torch.where(both_zero, area.to(torch.complex64), response / determinant.abs() * phase)
        total += response.to(torch.complex64)
    return total


def _geometry_frequencies(config: dict[str, Any], device: torch.device) -> torch.Tensor:
    key = (
        str(device),
        float(config["geometry"]["minimum_radial_frequency"]),
        float(config["geometry"]["maximum_radial_frequency"]),
        int(config["geometry"]["radial_frequencies"]),
        int(config["geometry"]["angular_orientations"]),
    )
    cached = _FREQUENCY_CACHE.get(key)
    if cached is not None:
        return cached
    radial = torch.logspace(math.log10(key[1]), math.log10(key[2]), key[3], device=device)
    theta = torch.arange(key[4], device=device) * torch.pi / key[4]
    cached = torch.stack(
        ((radial[:, None] * theta.cos()).flatten(), (radial[:, None] * theta.sin()).flatten()), dim=1
    )
    _FREQUENCY_CACHE[key] = cached
    return cached


def _triangle_fourier_batched(triangles: np.ndarray, frequencies: torch.Tensor) -> torch.Tensor:
    """Evaluate all triangles together while retaining the accepted analytic response."""
    if len(triangles) == 0:
        return torch.zeros(frequencies.shape[0], dtype=torch.complex64, device=frequencies.device)
    canonical = torch.tensor([[0.0, 0.0], [1.0, 0.0], [1.0, 1.0]], device=frequencies.device)
    target = torch.cat((canonical.T, torch.ones((1, 3), device=frequencies.device)), dim=0)
    transforms = []
    for triangle_vertices in triangles:
        tri = torch.as_tensor(triangle_vertices, dtype=torch.float32, device=frequencies.device)
        source = torch.cat((tri.T, torch.ones((1, 3), device=frequencies.device)), dim=0)
        transforms.append(target @ torch.linalg.inv(source))
    transform = torch.stack(transforms)
    a, b, x0 = transform[:, 0, 0], transform[:, 0, 1], transform[:, 0, 2]
    c, d, y0 = transform[:, 1, 0], transform[:, 1, 1], transform[:, 1, 2]
    determinant = a * d - b * c
    area = 1.0 / (2.0 * determinant.abs())
    x = (b * y0 - d * x0) / determinant
    y = (c * x0 - a * y0) / determinant
    u, v = frequencies[:, 0].unsqueeze(0), frequencies[:, 1].unsqueeze(0)
    determinant = determinant.unsqueeze(1)
    phase = torch.exp(-2j * torch.pi * (u * x.unsqueeze(1) + v * y.unsqueeze(1)))
    transformed_u = (u * d.unsqueeze(1) - v * c.unsqueeze(1)) / determinant
    transformed_v = (v * a.unsqueeze(1) - u * b.unsqueeze(1)) / determinant
    uv = transformed_u + transformed_v
    epsilon = torch.finfo(torch.float32).eps * 16
    zero_u, zero_v, zero_uv = (
        transformed_u.abs() <= epsilon,
        transformed_v.abs() <= epsilon,
        uv.abs() <= epsilon,
    )
    both_zero = zero_u & zero_v
    safe_u = torch.where(zero_u, torch.ones_like(transformed_u), transformed_u)
    safe_v = torch.where(zero_v, torch.ones_like(transformed_v), transformed_v)
    safe_uv = torch.where(zero_uv, torch.ones_like(uv), uv)
    base_u = torch.exp(-2j * torch.pi * transformed_u)
    base_v = torch.exp(-2j * torch.pi * transformed_v)
    base_uv = torch.exp(-2j * torch.pi * uv)
    response = (transformed_u * (-base_uv) + uv * base_u - transformed_v) / (
        4 * torch.pi**2 * safe_u * safe_v * safe_uv
    )
    response_uv = -(base_u + 2j * torch.pi * transformed_u - 1) / (4 * torch.pi**2 * safe_u**2)
    response_v = ((2j * torch.pi * transformed_u + 1) * base_u - 1) / (4 * torch.pi**2 * safe_u**2)
    response_u = -(base_v + 2j * torch.pi * transformed_v - 1) / (4 * torch.pi**2 * safe_v**2)
    response = torch.where(zero_uv, response_uv, response)
    response = torch.where(zero_v, response_v, response)
    response = torch.where(zero_u, response_u, response)
    response = torch.where(
        both_zero, area[:, None].to(torch.complex64), response / determinant.abs() * phase
    )
    total = torch.zeros(frequencies.shape[0], dtype=torch.complex64, device=frequencies.device)
    for triangle_response in response:
        total += triangle_response.to(torch.complex64)
    return total


def _ring_coordinates(geometry: dict[str, torch.Tensor], ring_index: int) -> np.ndarray:
    start = int(geometry["ring_coordinate_start"][ring_index])
    end = int(geometry["ring_coordinate_end"][ring_index])
    coordinates = (
        geometry["ring_coordinates_xy_m"][start:end].detach().cpu().numpy().astype(np.float64, copy=False)
    )
    if len(coordinates) > 1 and np.array_equal(coordinates[0], coordinates[-1]):
        coordinates = coordinates[:-1]
    return coordinates


def _triangulate_component(
    exterior: np.ndarray, holes: list[np.ndarray], normalization_length_m: float
) -> np.ndarray:
    rings = [exterior, *holes]
    vertices = np.concatenate(rings, axis=0) / normalization_length_m
    segments: list[tuple[int, int]] = []
    offset = 0
    for ring in rings:
        count = len(ring)
        segments.extend((offset + index, offset + (index + 1) % count) for index in range(count))
        offset += count
    specification: dict[str, Any] = {"vertices": vertices, "segments": np.asarray(segments, dtype=np.int32)}
    if holes:
        hole_points = [Polygon(hole).representative_point().coords[0] for hole in holes]
        specification["holes"] = np.asarray(hole_points, dtype=np.float64) / normalization_length_m
    result = triangle.triangulate(specification, "pYQ")
    if "triangles" not in result:
        raise ValueError("constrained polygon triangulation produced no triangles")
    return result["vertices"][result["triangles"]]


@torch.no_grad()
def geometry_fourier_features(
    batch: dict[str, Any], config: dict[str, Any], device: torch.device, implementation: str = "vectorized"
) -> tuple[torch.Tensor, torch.Tensor]:
    geometry = batch["geometry"]
    entity_type = batch["entities"]["entity_type"]
    if implementation not in {"legacy", "vectorized"}:
        raise ValueError(f"unknown geometry Fourier implementation: {implementation}")
    frequencies = _geometry_frequencies(config, device)
    count = entity_type.numel()
    magnitude = torch.zeros((count, frequencies.shape[0]), dtype=torch.float32, device=device)
    phase = torch.zeros((count, frequencies.shape[0] * 2), dtype=torch.float32, device=device)
    scale = float(config["geometry"]["normalization_length_m"])
    entity_parts = geometry["entity_part_offsets"]
    part_coordinates = geometry["part_coordinate_offsets"]
    entity_rings = geometry["entity_ring_offsets"]
    ring_components = geometry["ring_component_index"]
    coordinates = geometry["part_coordinates_xy_m"]
    for entity_index in range(count):
        kind = int(entity_type[entity_index])
        if kind == 2:
            continue
        response = torch.zeros(frequencies.shape[0], dtype=torch.complex64, device=device)
        part_start, part_end = int(entity_parts[entity_index]), int(entity_parts[entity_index + 1])
        if kind == 1:
            for part_index in range(part_start, part_end):
                start, end = int(part_coordinates[part_index]), int(part_coordinates[part_index + 1])
                response += segment_fourier(coordinates[start:end].to(device) / scale, frequencies)
        else:
            ring_start, ring_end = int(entity_rings[entity_index]), int(entity_rings[entity_index + 1])
            for component_index in range(part_start, part_end):
                component_rings = [
                    index
                    for index in range(ring_start, ring_end)
                    if int(ring_components[index]) == component_index
                ]
                exteriors = [
                    index for index in component_rings if int(geometry["ring_is_hole"][index]) == 0
                ]
                holes = [index for index in component_rings if int(geometry["ring_is_hole"][index]) == 1]
                if len(exteriors) != 1:
                    raise ValueError("polygon component does not have exactly one exterior ring")
                triangles = _triangulate_component(
                    _ring_coordinates(geometry, exteriors[0]),
                    [_ring_coordinates(geometry, index) for index in holes],
                    scale,
                )
                response += (
                    _triangle_fourier_batched if implementation == "vectorized" else _triangle_fourier
                )(triangles, frequencies)
        values = response.abs()
        angles = torch.angle(response)
        magnitude[entity_index] = torch.log1p(values)
        phase[entity_index] = torch.cat((angles.cos(), angles.sin()))
    return magnitude, phase
