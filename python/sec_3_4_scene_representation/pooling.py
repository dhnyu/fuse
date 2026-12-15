"""Current model-family registry and deterministic DS materialization."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import torch
import torch.nn.functional as F
from torch import nn

from sec_3_3_encoders_for_geospatial_entities.entities import RasterCNN, RelationAwareLayer, projected_block
from sec_3_5_contrastive_learning_of_the_scene_encoder.contrastive import deterministic_relation_layer
from sec_3_2_encoders_for_four_entity_modalities.modalities import (
    relation_set_embedding,
    sinusoidal_position_features,
)


@dataclass(frozen=True)
class FamilyContract:
    name: str
    modalities: tuple[str, ...]
    scene_raster: bool
    relation: str
    retained_sources: tuple[str, ...]


FAMILY_REGISTRY = {}


def family_contract(name: str) -> FamilyContract:
    if name not in FAMILY_REGISTRY:
        raise ValueError(f"unknown P9 model family: {name}")
    return FAMILY_REGISTRY[name]


def _dimension_contract(config: dict[str, Any]) -> tuple[int, int, float]:
    model = config["model"]
    d = int(model["d"])
    heads = int(model["attention_heads"])
    dropout = float(model["dropout"])
    if d not in (64, 128, 256) or int(model["d_c"]) != d or heads != 4 or d % heads:
        raise ValueError("P9 d/d_c/head contract mismatch")
    if int(model["head_dimension"]) != d // heads or int(model["ffn_dimension"]) != 2 * d:
        raise ValueError("P9 relative-to-d architecture mismatch")
    if (int(model["d_t"]), int(model["d_r"]), dropout) != (16, 32, 0.2):
        raise ValueError("P9 fixed auxiliary dimension/dropout mismatch")
    return d, heads, dropout


class SceneEncoder(nn.Module):
    """Instantiate only modules active in one P8 comparison family."""

    def __init__(
        self, config: dict[str, Any], vocabulary_sizes: dict[str, int], family: str = "FM"
    ) -> None:
        super().__init__()
        self.contract = family_contract(family)
        d, heads, dropout = _dimension_contract(config)
        self.dimension = d
        self.raster_sources = (
            tuple(source for source in ("LC", "DEM") if source in self.contract.retained_sources)
            if self.contract.scene_raster
            else ()
        )
        self.environment_sources = tuple(
            source for source in ("LC", "DEM") if source in self.contract.retained_sources
        )
        if family == "DS":
            self.ds_cnn = RasterCNN(26)
            self.ds_projection = projected_block(64, 2 * d, d, dropout, True)
            self.contrastive_projection = nn.Sequential(
                nn.Linear(d, 2 * d), nn.LayerNorm(2 * d), nn.GELU(), nn.Linear(2 * d, d)
            )
            return
        model = config["model"]
        wavelength = model["wavelengths"]
        self.register_buffer(
            "wavelengths",
            torch.logspace(
                math.log10(float(wavelength["minimum_m"])),
                math.log10(float(wavelength["maximum_m"])),
                int(wavelength["count"]),
            ),
        )
        if "relative" in self.contract.modalities:
            self.position_encoder = projected_block(64, d, d, dropout, True)
        if "geometry" in self.contract.modalities:
            self.magnitude_encoder = projected_block(128, 2 * d, d, dropout, False)
            self.phase_encoder = projected_block(256, 2 * d, d, dropout, False)
            self.geometry_fusion = projected_block(2 * d, 2 * d, d, dropout, True)
        if "semantic" in self.contract.modalities:
            fixed = 32
            names = tuple(
                name
                for source, keys in [("B", ("A9", "A11")), ("R", ("ROAD_RANK", "ROAD_TYPE"))]
                if source in self.contract.retained_sources
                for name in keys
            )
            self.category_embeddings = nn.ModuleDict(
                {name: nn.Embedding(vocabulary_sizes[name], fixed) for name in names}
            )
            if "B" in self.contract.retained_sources:
                self.building_numerical = projected_block(4, d, fixed, dropout, False)
                self.building_fusion = projected_block(3 * fixed, 2 * d, d, dropout, True)
            if "R" in self.contract.retained_sources:
                self.road_numerical = nn.Sequential(
                    nn.Linear(2, fixed), nn.LayerNorm(fixed), nn.GELU(), nn.Linear(fixed, fixed)
                )
                self.road_fusion = projected_block(3 * fixed, 2 * d, d, dropout, True)
            poi_names = [f"CLASS_L{x}" for x in range(1, 7)]
            poi_dims = [int(value) for value in model["poi_hierarchy_dimensions"]]
            if "P" in self.contract.retained_sources:
                self.poi_embeddings = nn.ModuleList(
                    [
                        nn.Embedding(vocabulary_sizes[name], width)
                        for name, width in zip(poi_names, poi_dims, strict=True)
                    ]
                )
                self.poi_projections = nn.ModuleList([nn.Linear(width, fixed) for width in poi_dims])
                self.poi_score = nn.Sequential(nn.Linear(fixed, d), nn.Tanh(), nn.Linear(d, 1))
                self.poi_fusion = projected_block(sum(poi_dims) + fixed, 2 * d, d, dropout, True)
        if "environmental" in self.contract.modalities:
            environmental_width = (23 if "LC" in self.environment_sources else 0) + (
                3 if "DEM" in self.environment_sources else 0
            )
            if environmental_width == 0:
                raise ValueError("environmental modality requires at least one retained raster source")
            self.object_raster_encoder = projected_block(environmental_width, d, d, dropout, True)
        if len(self.contract.modalities) > 1:
            self.type_embedding = nn.Embedding(3, 16)
            self.gates = nn.ModuleDict(
                {
                    name: nn.Sequential(
                        nn.Linear(d + 16, d), nn.GELU(), nn.Dropout(dropout), nn.Linear(d, d)
                    )
                    for name in self.contract.modalities
                }
            )
        self.entity_norm = nn.LayerNorm(d)
        if self.contract.relation != "none":
            relation_count = 5 if self.contract.relation == "heterogeneous" else 1
            self.relation_embedding = nn.Embedding(relation_count, 32)
            self.relation_layers = nn.ModuleList(
                [RelationAwareLayer(d, heads, 32, 2 * d, dropout) for _ in range(3)]
            )
        self.pool = nn.Sequential(nn.Linear(d, 32), nn.Tanh(), nn.Linear(32, 1))
        if self.contract.scene_raster:
            if "LC" in self.raster_sources:
                self.landcover_embedding = nn.Embedding(24, 16)
                self.landcover_cnn = RasterCNN(16)
                self.landcover_projection = projected_block(64, 2 * d, d, dropout, True)
            if "DEM" in self.raster_sources:
                self.dem_cnn = RasterCNN(1)
                self.dem_projection = projected_block(64, 2 * d, d, dropout, True)
        scene_inputs = 3 * d + len(self.raster_sources) * d
        self.scene_fusion = projected_block(scene_inputs, 2 * d, d, dropout, True)
        self.mask_embeddings = nn.Parameter(torch.empty(len(self.contract.modalities), d))
        nn.init.normal_(self.mask_embeddings, std=0.02)
        self.contrastive_projection = nn.Sequential(
            nn.Linear(d, 2 * d), nn.LayerNorm(2 * d), nn.GELU(), nn.Linear(2 * d, d)
        )

    def _semantic(self, entities: dict[str, torch.Tensor]) -> torch.Tensor:
        d = self.dimension
        output = torch.zeros(
            (entities["local_entity_id"].numel(), d), device=entities["local_entity_id"].device
        )
        building = entities["building_row_index"]
        if building.numel():
            category = entities["building_category"]
            categorical = torch.cat(
                (
                    self.category_embeddings["A9"](category[:, 0]),
                    self.category_embeddings["A11"](category[:, 1]),
                ),
                1,
            )
            numerical = self.building_numerical(
                torch.cat((entities["building_numerical"], entities["building_missing"].float()), 1)
            )
            output[building] = self.building_fusion(torch.cat((categorical, numerical), 1))
        road = entities["road_row_index"]
        if road.numel():
            category = entities["road_category"]
            categorical = torch.cat(
                (
                    self.category_embeddings["ROAD_RANK"](category[:, 0]),
                    self.category_embeddings["ROAD_TYPE"](category[:, 1]),
                ),
                1,
            )
            numerical = self.road_numerical(
                torch.cat((entities["road_numerical"], entities["road_missing"].float()), 1)
            )
            output[road] = self.road_fusion(torch.cat((categorical, numerical), 1))
        poi = entities["poi_row_index"]
        if poi.numel():
            category = entities["poi_category"]
            raw = [embedding(category[:, i]) for i, embedding in enumerate(self.poi_embeddings)]
            projected = torch.stack(
                [projection(value) for projection, value in zip(self.poi_projections, raw, strict=True)], 1
            )
            weights = torch.softmax(self.poi_score(projected).squeeze(-1), 1)
            output[poi] = self.poi_fusion(torch.cat((*raw, (weights[:, :, None] * projected).sum(1)), 1))
        return output

    def _pool(
        self, values: torch.Tensor, types: torch.Tensor, scenes: torch.Tensor, count: int
    ) -> torch.Tensor:
        result = values.new_zeros((count, 3, self.dimension))
        scores = self.pool(values).squeeze(-1)
        for scene in range(count):
            for kind in range(3):
                rows = torch.nonzero((scenes == scene) & (types == kind)).flatten()
                if rows.numel():
                    result[scene, kind] = (torch.softmax(scores[rows], 0)[:, None] * values[rows]).sum(0)
        return result

    def forward(
        self,
        batch: dict[str, Any],
        geometry: tuple[torch.Tensor, torch.Tensor] | None = None,
        ds_raster: torch.Tensor | None = None,
        assignments: torch.Tensor | None = None,
    ) -> dict[str, torch.Tensor]:
        if self.contract.name == "DS":
            expected = {"family_name", "scene_ids", "scene_center_5186", "scene_numeric_ids"}
            if (
                batch.get("family_name") != "DS"
                or set(batch) != expected
                or assignments is not None
                or geometry is not None
            ):
                raise ValueError("DS forbids entity encoder inputs")
            if (
                ds_raster is None
                or ds_raster.ndim != 4
                or ds_raster.shape != (len(batch["scene_ids"]), 26, 100, 100)
            ):
                raise ValueError("DS requires C_cat+4 (26) channels on the 100x100 grid")
            scene = self.ds_projection(self.ds_cnn(ds_raster))
            contrastive = F.normalize(self.contrastive_projection(scene), dim=1)
            return {"scene_embedding": scene, "contrastive_embedding": contrastive, "ds_raster": ds_raster}
        entities = batch["entities"]
        values: dict[str, torch.Tensor] = {}
        from sec_3_3_encoders_for_geospatial_entities.inputs import validate_family_encoder_input

        validate_family_encoder_input(batch, self.contract, geometry, assignments)
        if self.contract.name.startswith("B"):
            allowed = {
                index
                for index, source in enumerate(("B", "R", "P"))
                if source in self.contract.retained_sources
            }
            observed = set(int(value) for value in entities["entity_type"].unique().tolist())
            if not observed <= allowed:
                raise ValueError("B-series input contains an excluded entity source")
        if "relative" in self.contract.modalities:
            values["relative"] = self.position_encoder(
                sinusoidal_position_features(entities["relative_position_m"], self.wavelengths)
            )
        if "geometry" in self.contract.modalities:
            if geometry is None:
                raise ValueError("active geometry modality requires Fourier features")
            values["geometry"] = self.geometry_fusion(
                torch.cat((self.magnitude_encoder(geometry[0]), self.phase_encoder(geometry[1])), 1)
            )
        if "semantic" in self.contract.modalities:
            values["semantic"] = self._semantic(entities)
        if "environmental" in self.contract.modalities:
            blocks = batch["environment"]
            values["environmental"] = self.object_raster_encoder(
                torch.cat([blocks[source] for source in self.environment_sources], dim=1)
            )
        stacked = torch.stack([values[name] for name in self.contract.modalities], 1)
        if assignments is not None:
            if assignments.shape != (stacked.shape[0],):
                raise ValueError("P9 modality assignment shape mismatch")
            for modality in range(len(self.contract.modalities)):
                selected = assignments == modality
                if selected.any():
                    stacked[selected, modality] = self.mask_embeddings[modality]
        if len(self.contract.modalities) == 1:
            weights = torch.ones_like(stacked)
            contextual = self.entity_norm(stacked[:, 0])
        else:
            type_embedding = self.type_embedding(entities["entity_type"])
            logits = torch.stack(
                [
                    self.gates[name](torch.cat((values[name], type_embedding), 1))
                    for name in self.contract.modalities
                ],
                1,
            )
            availability_map = {"relative": 0, "geometry": 1, "semantic": 2, "environmental": 3}
            available = torch.stack(
                [
                    entities["modality_available"][:, availability_map[name]].bool()
                    for name in self.contract.modalities
                ],
                1,
            )[:, :, None]
            weights = torch.softmax(logits.masked_fill(~available, -torch.inf), 1)
            contextual = self.entity_norm((weights * stacked).sum(1))
        if self.contract.relation != "none":
            if self.contract.relation == "generic":
                relation = self.relation_embedding(
                    torch.zeros_like(batch["edges"]["relation_mask"], dtype=torch.long)
                )
            else:
                relation = relation_set_embedding(
                    batch["edges"]["relation_mask"].to(torch.uint8), self.relation_embedding
                )
            for layer in self.relation_layers:
                contextual = deterministic_relation_layer(
                    layer, contextual, batch["edges"]["edge_index"], relation
                )
        type_summary = self._pool(
            contextual, entities["entity_type"], batch["entity_scene_index"], len(batch["scene_ids"])
        )
        scene_parts = [type_summary.flatten(1)]
        if self.contract.scene_raster:
            rasters = batch["rasters"]
            if "LC" in self.raster_sources:
                fraction = rasters["landcover_class_fraction"]
                landcover = torch.einsum("bchw,cd->bdhw", fraction, self.landcover_embedding.weight[:22])
                valid = rasters["landcover_valid_mask"].bool()
                intentional = rasters["landcover_intentional_mask"].bool()
                if torch.any(intentional & valid):
                    raise ValueError("intentional land-cover mask overlaps valid support")
                landcover = torch.where(
                    valid[:, None], landcover, self.landcover_embedding.weight[22][None, :, None, None]
                )
                landcover = torch.where(
                    intentional[:, None],
                    self.landcover_embedding.weight[23][None, :, None, None],
                    landcover,
                )
                scene_parts.append(self.landcover_projection(self.landcover_cnn(landcover)))
            if "DEM" in self.raster_sources:
                scene_parts.append(
                    self.dem_projection(self.dem_cnn(rasters["dem_standardized_mean"][:, None]))
                )
        scene = self.scene_fusion(torch.cat(scene_parts, 1))
        contrastive = F.normalize(self.contrastive_projection(scene), dim=1)
        return {
            "modalities": values,
            "modality_weights": weights,
            "entity": contextual,
            "scene_embedding": scene,
            "contrastive_embedding": contrastive,
        }
