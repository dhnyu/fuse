"""§3.5. Model configuration and distributed contrastive updates."""

import datetime, hashlib, json, os, random, time
from pathlib import Path
import numpy as np, torch, yaml
import torch.distributed as dist
from torch.nn.parallel import DistributedDataParallel as DDP
from sec_3_4_scene_representation.scene import MomentumModel, assemble, mask, encoder_input
from sec_3_5_contrastive_learning_of_the_scene_encoder.data import (
    build_vocabulary,
    validate_vocabulary_contract,
)
from sec_3_5_contrastive_learning_of_the_scene_encoder.prepared_cache import ProductionPreparedData
from sec_3_5_contrastive_learning_of_the_scene_encoder.centers import SceneCenterIndex
from sec_3_2_encoders_for_four_entity_modalities.geometry_cache import GeometryCacheReader
from sec_3_5_contrastive_learning_of_the_scene_encoder.schedule import (
    materialize_hyperparameter_configuration,
    ExactScheduler,
)
from sec_3_5_contrastive_learning_of_the_scene_encoder.distributed import (
    configure_process,
    selected_pair,
    all_gather_tensor,
    retrieval_rank_diagnostics,
)
from sec_3_5_contrastive_learning_of_the_scene_encoder.contrastive import (
    empty_queue,
    enqueue,
    local_infonce_sum,
    to_device,
    state_content_digest,
)
from sec_3_5_contrastive_learning_of_the_scene_encoder.sampler import rotating_padding_state, logical_groups
from sec_4_1_experimental_setup.selection import evaluate_selection_candidate, qualifies_patience_reset

ROOT = Path(__file__).resolve().parents[2]


def config():
    return yaml.safe_load((ROOT / "config/models.yml").read_text())


def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for x in iter(lambda: f.read(8 << 20), b""):
            h.update(x)
    return h.hexdigest()


def save_json(path, value, exclusive=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if exclusive and path.exists():
        raise FileExistsError(path)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    os.replace(tmp, path)


def stamp():
    return datetime.datetime.now().astimezone().isoformat()


def parameters(name):
    c = config()
    # Published configuration IDs determine the original random seeds.
    row = dict(c["parameters"], model_family=name,
               configuration_id=c["configuration_ids"].get(name, c["new_configuration_prefix"] + name))
    routed = materialize_hyperparameter_configuration(
        row,
        yaml.safe_load((ROOT / "config/training.yml").read_text()),
        yaml.safe_load((ROOT / "config/model_inputs.yml").read_text()),
    )
    assert routed["model"]["model"]["d"] == routed["model"]["model"]["d_c"] == 256
    return routed


def load_values(name, verify_payloads=False):
    c = config()
    r = parameters(name)
    cache = Path(c["prepared_cache"])
    base = yaml.safe_load((ROOT / "config/training.yml").read_text())
    data = ProductionPreparedData(cache, "main_1.0x", 8, verify_payloads=verify_payloads)
    vocab = build_vocabulary(c["categories"])
    return dict(
        family=name,
        config=r["training"],
        model_config=r["model"],
        data=data,
        scene_centers=SceneCenterIndex.published(c, base["parents"]["p3_cache_id"]),
        vocabulary=vocab,
        vocabulary_sizes=validate_vocabulary_contract(vocab),
        geometry_cache=GeometryCacheReader(cache / "geometry/geometry_cache_manifest.json", 4 * 1024**3)
        if name
        in (
            "FM",
            "VM-all",
            "VM-all-context",
            "VM-geographic",
            "VM-geographic-context",
            "vm_all_semantic_context",
            "fm_semantic_context",
        )
        else None,
    )


def validation(model, v, device, rank, epoch, limit=None):
    model.eval()
    scenes = v["data"].validation_scenes
    if limit:
        scenes = scenes[:limit]
    records = [("validation_query", s, i) for s in scenes for i in (0, 1)] + [
        ("validation_gallery", s, None) for s in scenes
    ]
    local = list(enumerate(records))[rank::2]
    vectors = []
    indices = []
    with torch.inference_mode():
        for start in range(0, len(local), 8):
            sel = local[start : start + 8]
            b, g = assemble(v, [r for _, r in sel])
            x = to_device(encoder_input(b, v["family"]), device)
            g = None if g is None else tuple(t.to(device) for t in g)
            z = model(x, g)["scene_embedding"]
            assert torch.isfinite(z).all() and (z.norm(dim=1) > 0).all()
            vectors.append(torch.nn.functional.normalize(z, dim=1))
            indices.extend(i for i, _ in sel)
    z = all_gather_tensor(torch.cat(vectors))
    ix = all_gather_tensor(torch.tensor(indices, device=device))
    z = z[torch.argsort(ix)].cpu()
    assert sorted(ix.cpu().tolist()) == list(range(len(records)))
    n = len(scenes)
    sim = z[: 2 * n] @ z[2 * n :].T
    pos = torch.arange(n).repeat_interleave(2)
    loss = torch.nn.functional.cross_entropy(sim / v["config"]["objective"]["contrastive_temperature"], pos)
    positive = sim[torch.arange(2 * n), pos]
    other = sim.clone()
    other[torch.arange(2 * n), pos] = -torch.inf
    result = dict(
        completed_epoch=epoch,
        validation_retrieval_loss=float(loss),
        mean_source_separation_margin=float((positive - other.max(1).values).mean()),
        **retrieval_rank_diagnostics(sim, pos),
        query_count=2 * n,
        gallery_count=n,
    )
    model.train()
    return result


def update(ddp, model, v, optimizer, scheduler, queue, device, rank, epoch, batch_index):
    groups = logical_groups(
        rotating_padding_state(v["data"].training_scenes, v["config"]["training"]["root_seed"], epoch - 1),
        32,
    )
    local = groups[batch_index][rank * 16 : (rank + 1) * 16]
    pairs = [selected_pair(s, v["data"].views[s], v["config"], epoch) for s in local]
    optimizer.zero_grad(set_to_none=True)
    online = []
    keys = []
    meta = None
    for role in (0, 1):
        b, g = assemble(v, [("training", s, p[role]) for s, p in zip(local, pairs)])
        a = mask(b, v["family"], v["config"], epoch, role, rank)
        x = to_device(encoder_input(b, v["family"]), device)
        g = None if g is None else tuple(t.to(device) for t in g)
        online.append(ddp(x, g, None, None if a is None else a.to(device))["contrastive_embedding"])
        with torch.no_grad():
            keys.append(model.target(x, g)["contrastive_embedding"])
        if meta is None:
            meta = (b["scene_center_5186"].to(device), b["scene_numeric_ids"].to(device))
    gathered = all_gather_tensor(torch.stack(keys, 1))
    centers = all_gather_tensor(meta[0])
    ids = all_gather_tensor(meta[1])
    total, n = local_infonce_sum(
        *online,
        gathered[:, 0],
        gathered[:, 1],
        meta[0],
        centers,
        meta[1],
        ids,
        queue,
        v["config"]["objective"]["contrastive_temperature"],
        v["config"]["objective"]["negative_exclusion_distance_m"],
    )
    count = torch.tensor(n, device=device)
    dist.all_reduce(count)
    loss = total * 2 / int(count)
    lr = scheduler.set_for_next_update()
    loss.backward()
    missing = [name for name, p in model.online.named_parameters() if p.grad is None]
    if missing:
        raise RuntimeError("unused trainable parameters: " + str(missing))
    norm = torch.nn.utils.clip_grad_norm_(model.online.parameters(), 1.0, error_if_nonfinite=True)
    if not torch.isfinite(loss):
        raise FloatingPointError("nonfinite loss")
    optimizer.step()
    scheduler.advance()
    model.update_target(v["config"]["ema"]["coefficient"])
    enqueue(
        queue,
        gathered.reshape(-1, 256),
        ids[:, None].expand(-1, 2).reshape(-1),
        centers[:, None, :].expand(-1, 2, -1).reshape(-1, 2),
    )
    mean = loss.detach()
    dist.all_reduce(mean)
    mean /= 2
    return dict(
        epoch=epoch,
        batch_index=batch_index,
        update=scheduler.completed_updates,
        loss=float(mean),
        learning_rate=lr,
        gradient_norm=float(norm),
        queue_count=int(queue["valid_count"]),
    )


def rng():
    return dict(
        python=random.getstate(),
        numpy=np.random.get_state(),
        torch=torch.get_rng_state(),
        cuda=torch.cuda.get_rng_state(),
    )


def restore_rng(r):
    random.setstate(r["python"])
    np.random.set_state(r["numpy"])
    torch.set_rng_state(r["torch"])
    torch.cuda.set_rng_state(r["cuda"])


__all__ = [
    "DDP",
    "datetime",
    "time",
    "torch",
    "dist",
    "configure_process",
    "MomentumModel",
    "state_content_digest",
    "assemble",
    "encoder_input",
    "to_device",
    "ExactScheduler",
    "empty_queue",
    "update",
    "validation",
    "rng",
    "restore_rng",
    "evaluate_selection_candidate",
    "qualifies_patience_reset",
    "save_json",
    "stamp",
]
