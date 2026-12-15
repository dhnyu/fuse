"""§§3.3–3.5. Context before or after fusing spatial features."""

from sec_3_3_encoders_for_geospatial_entities.entities import RasterCNN, projected_block
from sec_3_5_contrastive_learning_of_the_scene_encoder.contrastive import scene_numeric_id
import copy
import torch
from torch import nn
import torch.nn.functional as F

from sec_3_4_scene_representation.pooling import FamilyContract, FAMILY_REGISTRY, SceneEncoder
from sec_3_3_encoders_for_geospatial_entities.inputs import (
    assemble_family_batch,
    validate_family_encoder_input,
    project,
    projected_collate,
    family_encoder_batch,
    family_modality_assignments,
)
from sec_3_2_encoders_for_four_entity_modalities.modalities import (
    sinusoidal_position_features,
    relation_set_embedding,
)
from sec_3_5_contrastive_learning_of_the_scene_encoder.contrastive import deterministic_relation_layer

NAMES = (
    "FM",
    "fm_semantic_context",
    "RM",
    "VM-all",
    "VM-all-context",
    "vm_all_semantic_context",
    "VM-geographic",
    "VM-geographic-context",
    "VM-semantic",
    "VM-semantic-context",
)
NEW = ("vm_all_semantic_context", "fm_semantic_context")
RESUME = ("VM-all", "VM-geographic", "VM-semantic-context")
LABELS = {n: n for n in NAMES}
LABELS.update(vm_all_semantic_context="VM-all-context(1/2)", fm_semantic_context="FM-context(1/2)")
CONTRACTS = {}
for name in NAMES:
    if name == "RM" or name in NEW:
        continue
    modalities = (
        ("relative", "geometry")
        if "geographic" in name
        else ("semantic", "environmental")
        if "semantic" in name
        else ("relative", "geometry", "semantic", "environmental")
    )
    CONTRACTS[name] = FamilyContract(
        "ablation8:" + name,
        modalities,
        name == "FM",
        "heterogeneous" if name == "FM" or name.endswith("-context") else "none",
        ("B", "R", "P", "LC", "DEM") if "environmental" in modalities else ("B", "R", "P"),
    )
FAMILY_REGISTRY.update({c.name: c for c in CONTRACTS.values()})

for name in NEW:
    c = FamilyContract(
        "ablation10:" + name,
        ("relative", "geometry", "semantic", "environmental"),
        name == "fm_semantic_context",
        "heterogeneous",
        ("B", "R", "P", "LC", "DEM"),
    )
    CONTRACTS[name] = c
    FAMILY_REGISTRY[c.name] = c


def family(name):
    return CONTRACTS[name].name


class RasterEncoder(nn.Module):
    """Only FM's LC/DEM CNNs; no vector rasterization, entity or relation modules."""

    def __init__(self, config):
        super().__init__()
        d = config["model"]["d"]
        drop = config["model"]["dropout"]
        self.landcover_embedding = nn.Embedding(24, 16)
        self.landcover_cnn = RasterCNN(16)
        self.dem_cnn = RasterCNN(1)
        self.landcover_projection = projected_block(64, 2 * d, d, drop, True)
        self.dem_projection = projected_block(64, 2 * d, d, drop, True)
        self.scene_fusion = projected_block(2 * d, 2 * d, d, drop, True)
        self.contrastive_projection = nn.Sequential(
            nn.Linear(d, 2 * d), nn.LayerNorm(2 * d), nn.GELU(), nn.Linear(2 * d, d)
        )

    def forward(self, batch, geometry=None, ds_raster=None, assignments=None):
        if set(batch) != {"scene_ids", "rasters"} or any(
            x is not None for x in (geometry, ds_raster, assignments)
        ):
            raise ValueError("RM encoder accepts only scene identity and LC/DEM rasters")
        r = batch["rasters"]
        fraction = r["landcover_class_fraction"]
        lc = torch.einsum("bchw,cd->bdhw", fraction, self.landcover_embedding.weight[:22])
        valid = r["landcover_valid_mask"].bool()
        mask = r["landcover_intentional_mask"].bool()
        if torch.any(valid & mask):
            raise ValueError("LC mask/support overlap")
        lc = torch.where(valid[:, None], lc, self.landcover_embedding.weight[22][None, :, None, None])
        lc = torch.where(mask[:, None], self.landcover_embedding.weight[23][None, :, None, None], lc)
        scene = self.scene_fusion(
            torch.cat(
                (
                    self.landcover_projection(self.landcover_cnn(lc)),
                    self.dem_projection(self.dem_cnn(r["dem_standardized_mean"][:, None])),
                ),
                1,
            )
        )
        return {
            "scene_embedding": scene,
            "contrastive_embedding": F.normalize(self.contrastive_projection(scene), dim=1),
        }


class EntityEncoder(SceneEncoder):
    def forward(self, batch, geometry=None, ds_raster=None, assignments=None):
        if "relative" not in self.contract.modalities and "relative_position_m" in batch["entities"]:
            raise ValueError("Inactive relative-position input")
        return super().forward(batch, geometry, ds_raster, assignments)


class SemanticFirstEncoder(SceneEncoder):
    def __init__(self, config, vocab, name):
        super().__init__(config, vocab, family(name))
        d = self.dimension
        drop = config["model"]["dropout"]
        self.context_gate = nn.Sequential(
            nn.Linear(d + 16, d), nn.GELU(), nn.Dropout(drop), nn.Linear(d, d)
        )
        self.final_entity_norm = nn.LayerNorm(d)

    @staticmethod
    def _weights(logits, available):
        # Finite fallback for a wholly unavailable branch; ordinary availability and
        # POI geometry masking are identical to established fusion.
        any_available = available.any(1, keepdim=True)
        scores = logits.masked_fill(~available[:, :, None], -torch.inf)
        scores = torch.where(any_available[:, :, None], scores, torch.zeros_like(scores))
        return torch.softmax(scores, 1) * available[:, :, None]

    def contextualize_semantics(self, initial, edges):
        relation = relation_set_embedding(edges["relation_mask"].to(torch.uint8), self.relation_embedding)
        for layer in self.relation_layers:
            initial = deterministic_relation_layer(layer, initial, edges["edge_index"], relation)
        return initial

    def forward(self, batch, geometry=None, ds_raster=None, assignments=None):
        if ds_raster is not None:
            raise ValueError("Semantic-first models do not accept DS inputs")
        validate_family_encoder_input(batch, self.contract, geometry, assignments)
        e = batch["entities"]
        available = e["modality_available"].bool()
        t = self.type_embedding(e["entity_type"])
        # Stage 1: entity-level semantic/environmental modalities only.
        sem = self._semantic(e)
        env = self.object_raster_encoder(
            torch.cat([batch["environment"][s] for s in self.environment_sources], 1)
        )
        se_values = torch.stack((sem, env), 1)
        if assignments is not None:
            se_values = se_values.clone()
            for local, global_id in enumerate((2, 3)):
                selected = assignments == global_id
                if selected.any():
                    se_values[selected, local] = self.mask_embeddings[global_id]
        se_logits = torch.stack(
            [self.gates[n](torch.cat((v, t), 1)) for n, v in [("semantic", sem), ("environmental", env)]], 1
        )
        se_weights = self._weights(se_logits, available[:, 2:4])
        initial = self.entity_norm((se_weights * se_values).sum(1))
        semantic_available = available[:, 2:4].any(1)
        initial = torch.where(semantic_available[:, None], initial, torch.zeros_like(initial))
        # Stage 2: no geographic embedding is computed or routed to this operation.
        context = self.contextualize_semantics(initial, batch["edges"])
        # Stage 3: independent direct geographic embeddings, bypassing Transformer.
        relative = self.position_encoder(
            sinusoidal_position_features(e["relative_position_m"], self.wavelengths)
        )
        geo = self.geometry_fusion(
            torch.cat((self.magnitude_encoder(geometry[0]), self.phase_encoder(geometry[1])), 1)
        )
        geographic = torch.stack((relative, geo), 1)
        if assignments is not None:
            geographic = geographic.clone()
            for i in (0, 1):
                selected = assignments == i
                if selected.any():
                    geographic[selected, i] = self.mask_embeddings[i]
        # Stage 4: exactly context + relative + geometry. No original sem/env shortcut.
        final_values = torch.cat((context[:, None], geographic), 1)
        final_logits = torch.stack(
            (
                self.context_gate(torch.cat((context, t), 1)),
                self.gates["relative"](torch.cat((relative, t), 1)),
                self.gates["geometry"](torch.cat((geo, t), 1)),
            ),
            1,
        )
        final_available = torch.stack((semantic_available, available[:, 0], available[:, 1]), 1)
        final_weights = self._weights(final_logits, final_available)
        entity = self.final_entity_norm((final_weights * final_values).sum(1))
        # Stage 5: unchanged type-specific entity pooling and optional FM raster branch.
        pooled = self._pool(entity, e["entity_type"], batch["entity_scene_index"], len(batch["scene_ids"]))
        parts = [pooled.flatten(1)]
        if self.contract.scene_raster:
            r = batch["rasters"]
            fraction = r["landcover_class_fraction"]
            lc = torch.einsum("bchw,cd->bdhw", fraction, self.landcover_embedding.weight[:22])
            valid = r["landcover_valid_mask"].bool()
            intentional = r["landcover_intentional_mask"].bool()
            if torch.any(valid & intentional):
                raise ValueError("LC mask/support overlap")
            lc = torch.where(valid[:, None], lc, self.landcover_embedding.weight[22][None, :, None, None])
            lc = torch.where(
                intentional[:, None], self.landcover_embedding.weight[23][None, :, None, None], lc
            )
            parts.extend(
                (
                    self.landcover_projection(self.landcover_cnn(lc)),
                    self.dem_projection(self.dem_cnn(r["dem_standardized_mean"][:, None])),
                )
            )
        scene = self.scene_fusion(torch.cat(parts, 1))
        return dict(
            scene_embedding=scene,
            contrastive_embedding=F.normalize(self.contrastive_projection(scene), dim=1),
            entity=entity,
            modalities=dict(relative=relative, geometry=geo, semantic=sem, environmental=env),
            semantic_initial=initial,
            semantic_context=context,
            semantic_weights=se_weights,
            final_weights=final_weights,
            final_values=final_values,
        )


def encoder(config, vocab, name):
    if name not in NAMES:
        raise ValueError(name)
    if name == "RM":
        return RasterEncoder(config)
    return (
        SemanticFirstEncoder(config, vocab, name)
        if name in NEW
        else EntityEncoder(config, vocab, family(name))
    )


class MomentumModel(nn.Module):
    def __init__(self, config, vocab, name):
        super().__init__()
        self.online = encoder(config, vocab, name)
        self.target = copy.deepcopy(self.online)
        self.target.requires_grad_(False)
        self.target.eval()

    @torch.no_grad()
    def update_target(self, coefficient):
        for t, o in zip(self.target.parameters(), self.online.parameters(), strict=True):
            t.mul_(coefficient).add_(o, alpha=1 - coefficient)
        for t, o in zip(self.target.buffers(), self.online.buffers(), strict=True):
            t.copy_(o)


def encoder_input(batch, name):
    if name == "RM":
        return {k: batch[k] for k in ("scene_ids", "rasters")}
    b = family_encoder_batch(batch)
    for k in (
        "scene_center_5186",
        "scene_numeric_ids",
        "family_projection",
        "view_ids",
        "resources",
        "scene_ptr",
    ):
        b.pop(k, None)
    if "relative" not in CONTRACTS[name].modalities:
        b["entities"].pop("relative_position_m", None)
    return b


def assemble(values, records):
    if values["family"] == "RM":
        samples = [
            values["scene_centers"].attach(
                values["data"].sample(*r), "training" if r[0] == "training" else "validation"
            )
            for r in records
        ]
        # Whitelist: vectors cannot reach RM's batch, even via metadata.
        b = {
            "scene_ids": [s["scene_id"] for s in samples],
            "scene_center_5186": torch.stack([s["scene_center_5186"] for s in samples]).float(),
            "scene_numeric_ids": torch.tensor([scene_numeric_id(s["scene_id"]) for s in samples]),
            "rasters": {k: torch.stack([s["rasters"][k] for s in samples]) for k in samples[0]["rasters"]},
        }
        return b, None

    v = dict(values, family=family(values["family"]))
    b, g, _ = assemble_family_batch(v, records)
    return b, g


def mask(batch, name, config, epoch, role, rank):
    return None if name == "RM" else family_modality_assignments(batch, config, epoch, role, rank)[1]


def original_batch(sample, name, vocabulary):
    if name == "RM":
        return {
            "scene_ids": [sample["scene_id"]],
            "rasters": {k: v[None] for k, v in sample["rasters"].items()},
        }, None
    s, m = project(sample, family(name))
    b = projected_collate([(s, m)], vocabulary)
    b["family_name"] = family(name)
    c = CONTRACTS[name]
    offset = 0
    b["environment"] = {}
    for src, w in [("LC", 23), ("DEM", 3)]:
        if "environmental" in c.modalities and src in c.retained_sources:
            b["environment"][src] = b["entities"]["object_raster"][:, offset : offset + w]
            offset += w
    return b, m
