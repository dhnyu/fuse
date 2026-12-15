import torch

"""Common fresh/resume DDP producer using unchanged thesis update and selection kernels."""
import copy, json, os, signal, subprocess, sys
from pathlib import Path
from sec_3_5_contrastive_learning_of_the_scene_encoder.files import identity, sha

SUPPORTED = {
    "model",
    "seed",
    "peak_learning_rate",
    "temperature",
    "negative_exclusion_m",
    "ema",
    "queue_capacity",
    "epochs",
    "updates_per_epoch",
    "validation_scenes",
    "patience",
    "nccl_p2p_disable",
    "stop_after_epoch",
    "mask_probability",
    "timeout_seconds",
    "validation_interval",
    "warmup_epochs",
    "global_batch_size",
    "world_size",
    "per_rank_batch_size",
}


def training_binding(request):
    import importlib.metadata as md
    from sec_3_5_contrastive_learning_of_the_scene_encoder.optimization import config, parameters

    cfg = copy.deepcopy(request["config"]["training"])
    unknown = set(cfg) - SUPPORTED
    if unknown:
        raise ValueError("Unsupported training configuration: " + str(sorted(unknown)))
    if cfg["model"] not in __import__("sec_3_4_scene_representation.scene", fromlist=["*"]).NAMES:
        raise ValueError("Unknown model")
    if min(cfg["epochs"], cfg["updates_per_epoch"], cfg["validation_scenes"], cfg["queue_capacity"]) < 1:
        raise ValueError("Invalid training budget")
    if cfg["validation_scenes"] < 2:
        raise ValueError("Validation requires at least two distinct gallery scenes")
    if (
        cfg["temperature"] <= 0
        or cfg["negative_exclusion_m"] < 0
        or not 0 <= cfg["ema"] <= 1
        or cfg.get("validation_interval", 5) < 1
    ):
        raise ValueError("Invalid training hyperparameter")
    for key, value in [("global_batch_size", 32), ("world_size", 2), ("per_rank_batch_size", 16)]:
        if cfg.get(key, value) != value:
            raise ValueError("Supported DDP requires batch32/world2/rank16")
    cfg.pop("stop_after_epoch", None)
    cfg.pop("timeout_seconds", None)
    cache = Path(config()["prepared_cache"])
    prepared = request.get("prepared")
    if prepared:
        from sec_3_5_contrastive_learning_of_the_scene_encoder.tensors import FreshPreparedData

        data = FreshPreparedData(prepared)
        if cfg["updates_per_epoch"] > (len(data.training_scenes) + 31) // 32:
            raise ValueError("Update budget exceeds fresh dataset groups")
        inputs = {prepared: sha(prepared)}
    else:
        inputs = {
            str(cache / p): sha(cache / p)
            for p in ("acceptance.json", "production_cache_manifest.json", "canonical_cache_plan.json")
        }
    routed = copy.deepcopy(parameters(cfg["model"]))
    schedule = dict(steps_per_epoch=76, maximum_epochs=200, warmup_epochs=10)
    if prepared and data.result.get("dataset_release"):
        schedule = dict(
            steps_per_epoch=(len(data.training_scenes) + 31) // 32,
            maximum_epochs=cfg["epochs"],
            warmup_epochs=cfg.get("warmup_epochs", 10),
        )
        routed["model"]["model"]["geometry"].update(
            data.result.get(
                "geometry_config", dict(normalization_length_m=data.result["geometry_normalization_m"])
            )
        )
        if schedule["warmup_epochs"] > schedule["maximum_epochs"]:
            raise ValueError("Specify a valid warmup for the new dataset schedule")
    return dict(
        scheduler=schedule,
        prepared_dataset=prepared,
        schema=4,
        training=cfg,
        effective_model=routed["model"],
        effective_training=routed["training"],
        prepared=inputs,
        sources=request.get("implementation"),
        environment=dict(
            python=sys.version,
            torch=md.version("torch"),
            numpy=md.version("numpy"),
            cuda=__import__("torch").version.cuda,
            visible_devices=os.environ.get("CUDA_VISIBLE_DEVICES", "all"),
        ),
    )


def train(request):
    from sec_3_5_contrastive_learning_of_the_scene_encoder.devices import gpu_locks

    if request["mode"] not in ("train", "resume"):
        raise ValueError("Explicit train/resume mode required")
    binding = training_binding(request)
    cfg = request["config"]["training"]
    root = Path(request["config"]["output_root"]) / "training" / identity(binding)
    root.mkdir(parents=True, exist_ok=True)
    selected = root / "selected.json"
    if selected.exists():
        value = json.loads(selected.read_text())
        if value["binding"] != binding or sha(value["checkpoint"]) != value["sha256"]:
            raise ValueError("Fresh checkpoint identity/checksum mismatch")
        return str(selected)
    mode = request["mode"]
    if mode not in ("train", "resume"):
        raise ValueError("Explicit train/resume mode required")
    if mode == "train" and (root / "rank0.pt").exists():
        raise RuntimeError("Incomplete training exists; select explicit resume mode")
    if mode == "resume" and not (root / "rank0.pt").exists():
        raise FileNotFoundError("Resume checkpoint absent")
    worker_request = root / "worker_request.json"
    revision = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True)
    dirty = subprocess.run(["git", "diff", "--quiet"], capture_output=True).returncode != 0
    provenance = dict(
        git_commit=revision.stdout.strip() if revision.returncode == 0 else "unversioned copied fixture",
        dirty_worktree=dirty,
        python=sys.executable,
    )
    env = dict(
        os.environ,
        OMP_NUM_THREADS="1",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        NUMEXPR_NUM_THREADS="1",
    )
    # Explicit pilot transport option, not an unconditional production default.
    if cfg["nccl_p2p_disable"]:
        env["NCCL_P2P_DISABLE"] = "1"
    with gpu_locks(), (root / (mode + ".log")).open("w") as log:
        worker_request.write_text(
            json.dumps(
                dict(
                    binding=binding,
                    stop_after_epoch=cfg.get("stop_after_epoch"),
                    mode=mode,
                    provenance=provenance,
                )
            )
        )
        with (root / "attempts.jsonl").open("a") as events:
            events.write(json.dumps(dict(mode=mode, provenance=provenance)) + "\n")
        command = [
            sys.executable,
            "-m",
            "torch.distributed.run",
            "--standalone",
            "--nproc_per_node=2",
            __file__,
            str(root),
        ]
        process = subprocess.Popen(
            command, env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True
        )
        try:
            status = process.wait(timeout=cfg.get("timeout_seconds", 180))
        except BaseException:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
            raise
        if status:
            raise subprocess.CalledProcessError(status, command)
    if not selected.exists():
        raise RuntimeError("Training deliberately stopped incomplete; resume the same identity")
    value = json.loads(selected.read_text())
    if value["binding"] != binding or sha(value["checkpoint"]) != value["sha256"]:
        raise ValueError("Invalid selected checkpoint")
    return str(selected)


def load_training_values(cfg, prepared=None):
    import sec_3_5_contrastive_learning_of_the_scene_encoder.optimization as rt

    new = None
    if prepared:
        new = json.loads(Path(prepared).read_text())
    if new and new.get("dataset_release"):
        from sec_3_5_contrastive_learning_of_the_scene_encoder.data import (
            build_vocabulary,
            validate_vocabulary_contract,
        )
        from sec_3_5_contrastive_learning_of_the_scene_encoder.centers import SceneCenterIndex

        r = copy.deepcopy(rt.parameters(cfg["model"]))
        r["model"]["model"]["geometry"].update(
            new.get("geometry_config", dict(normalization_length_m=new["geometry_normalization_m"]))
        )
        vocab = build_vocabulary(new["categories"])
        centers = {r["scene_id"]: (*r["center"], r["split"]) for r in new["centers"]}
        v = dict(
            config=r["training"],
            model_config=r["model"],
            family=cfg["model"],
            vocabulary=vocab,
            vocabulary_sizes=validate_vocabulary_contract(vocab),
            geometry_cache=True
            if cfg["model"] not in ("VM-semantic", "VM-semantic-context", "RM")
            else None,
            scene_centers=SceneCenterIndex(centers, new["dataset_release"]),
        )
    else:
        v = rt.load_values(cfg["model"], verify_payloads=True)
    v["config"] = copy.deepcopy(v["config"])
    if prepared:
        from sec_3_5_contrastive_learning_of_the_scene_encoder.tensors import FreshPreparedData

        v["data"] = FreshPreparedData(prepared)
        if v["geometry_cache"] is not None:
            v["geometry_cache"] = FreshGeometry(v["data"], v["model_config"]["model"])
    v["config"]["training"]["root_seed"] = cfg["seed"]
    if "mask_probability" in cfg:
        if not 0 <= cfg["mask_probability"] <= 1:
            raise ValueError("Invalid online masking probability")
        v["config"]["training"]["modality_mask_probability"] = cfg["mask_probability"]
    v["config"]["objective"]["contrastive_temperature"] = cfg["temperature"]
    v["config"]["objective"]["negative_exclusion_distance_m"] = cfg["negative_exclusion_m"]
    v["config"]["ema"]["coefficient"] = cfg["ema"]
    return v


def worker(root):
    import datetime, torch
    import torch.distributed as dist
    from torch.nn.parallel import DistributedDataParallel as DDP
    import sec_3_5_contrastive_learning_of_the_scene_encoder.optimization as rt
    from sec_3_4_scene_representation.scene import MomentumModel
    from sec_3_5_contrastive_learning_of_the_scene_encoder.schedule import ExactScheduler
    from sec_3_5_contrastive_learning_of_the_scene_encoder.contrastive import (
        empty_queue,
        state_content_digest,
        to_device,
    )

    root = Path(root)
    request = json.loads((root / "worker_request.json").read_text())
    binding = request["binding"]
    cfg = binding["training"]
    v = load_training_values(cfg, binding.get("prepared_dataset"))
    rank = int(os.environ["LOCAL_RANK"])
    device = rt.configure_process(v["config"], rank)
    dist.init_process_group("nccl", device_id=device, timeout=datetime.timedelta(seconds=60))
    try:
        model = MomentumModel(v["model_config"], v["vocabulary_sizes"], cfg["model"]).to(device)
        optimizer = torch.optim.AdamW(
            model.online.parameters(),
            lr=cfg["peak_learning_rate"],
            weight_decay=v["config"]["optimizer"]["weight_decay"],
            betas=tuple(v["config"]["optimizer"]["betas"]),
            eps=v["config"]["optimizer"]["eps"],
        )
        scheduler = ExactScheduler(optimizer, cfg["peak_learning_rate"], **binding.get("scheduler", {}))
        queue = empty_queue(device, cfg["queue_capacity"], 256)
        start = 1
        history = []
        best = None
        wait = 0
        state = root / f"rank{rank}.pt"
        if request["mode"] == "resume":
            cp = torch.load(state, map_location="cpu", weights_only=False)
            if cp["binding"] != binding:
                raise ValueError("Resume identity mismatch")
            model.online.load_state_dict(cp["online"])
            model.target.load_state_dict(cp["target"])
            optimizer.load_state_dict(cp["optimizer"])
            scheduler = ExactScheduler(
                optimizer, cfg["peak_learning_rate"], cp["update"], **binding.get("scheduler", {})
            )
            scheduler.load_state_dict(
                cp.get(
                    "scheduler_state", dict(peak=cfg["peak_learning_rate"], completed_updates=cp["update"])
                )
            )
            queue = to_device(cp["queue"], device)
            rt.restore_rng(cp["rng"])
            start = cp["epoch"] + 1
            history = cp["history"]
            best = cp["best"]
            wait = cp["wait"]
        ddp = DDP(model.online, device_ids=[rank], find_unused_parameters=False, bucket_cap_mb=50)
        for epoch in range(start, cfg["epochs"] + 1):
            trace = [
                rt.update(ddp, model, v, optimizer, scheduler, queue, device, rank, epoch, i)
                for i in range(cfg["updates_per_epoch"])
            ]
            due = epoch % cfg.get("validation_interval", 5) == 0 or epoch == cfg["epochs"]
            if due:
                validation = rt.validation(
                    model.online, v, device, rank, epoch, limit=cfg["validation_scenes"]
                )
                history.append(dict(trace=trace, validation=validation))
                selected, _ = rt.evaluate_selection_candidate(validation, best, 1e-4)
                reset = rt.qualifies_patience_reset(validation, best, 1e-4)
                wait = 0 if reset else wait + 1
                if selected:
                    best = dict(validation, checkpoint=str(root / "best.pt"))
                    if rank == 0:
                        temp = root / "best.stage.pt"
                        torch.save(
                            dict(
                                online_model=model.online.state_dict(), model=cfg["model"], binding=binding
                            ),
                            temp,
                        )
                        temp.replace(root / "best.pt")
            else:
                history.append(dict(trace=trace, validation=None))
            cp = dict(
                binding=binding,
                online=model.online.state_dict(),
                target=model.target.state_dict(),
                optimizer=optimizer.state_dict(),
                scheduler_state=scheduler.state_dict(),
                queue=queue,
                rng=rt.rng(),
                update=scheduler.completed_updates,
                epoch=epoch,
                history=history,
                best=best,
                wait=wait,
            )
            temp = root / f"rank{rank}.stage.pt"
            torch.save(cp, temp)
            temp.replace(state)
            digests = [None] * 2
            dist.all_gather_object(digests, state_content_digest(queue))
            assert digests[0] == digests[1]
            if binding.get("prepared_dataset"):
                (root / f"input_trace_rank{rank}.json").write_text(json.dumps(v["data"].accesses))
            if rank == 0:
                (root / "progress.json").write_text(
                    json.dumps(
                        dict(
                            status="incomplete",
                            epoch=epoch,
                            updates=scheduler.completed_updates,
                            queue_synchronized=True,
                            history=history,
                        )
                    )
                )
            dist.barrier()
            if (
                request["stop_after_epoch"]
                and epoch >= request["stop_after_epoch"]
                and epoch < cfg["epochs"]
            ):
                return
            if wait >= cfg["patience"]:
                break
        if rank == 0:
            checkpoint = str(root / "best.pt")
            value = dict(
                schema_version=2,
                status="complete",
                legacy=False,
                binding=binding,
                provenance=request.get("provenance"),
                checkpoint=checkpoint,
                sha256=sha(checkpoint),
                best=best,
                history=history,
                peak_vram_bytes=torch.cuda.max_memory_allocated(),
            )
            temp = root / "selected.stage.json"
            temp.write_text(json.dumps(value))
            temp.replace(root / "selected.json")
    finally:
        dist.destroy_process_group()


class FreshGeometry:
    """Same scientific Fourier kernel, bounded in-memory per-view reuse."""

    def __init__(self, data, model):
        self.data = data
        self.model = model
        self.cache = {}

    def _get(self, role, scene, view_id):
        from sec_3_5_contrastive_learning_of_the_scene_encoder.data import ragged_collate
        from sec_3_2_encoders_for_four_entity_modalities.modalities import geometry_fourier_features

        key = (role, scene, view_id)
        if key not in self.cache:
            matches = [
                e for e in self.data.result["entries"] if (e["role"], e["scene_id"], e["view_id"]) == key
            ]
            if len(matches) != 1:
                raise ValueError("Fourier input identity mismatch")
            e = matches[0]
            sample = self.data.sample(role, scene, e["view"])
            self.cache[key] = geometry_fourier_features(
                ragged_collate([sample]), self.model, torch.device("cpu")
            )
        return self.cache[key]


if __name__ == "__main__":
    if "LOCAL_RANK" in os.environ:
        worker(sys.argv[1])
    else:
        import yaml

        config = yaml.safe_load(Path(sys.argv[1]).read_text())
        selected = train(
            dict(
                config=config,
                prepared=sys.argv[2],
                mode="resume" if os.getenv("FUSE_RESUME") == "1" else "train",
            )
        )
        print(selected)
        print(json.loads(Path(selected).read_text())["checkpoint"])
