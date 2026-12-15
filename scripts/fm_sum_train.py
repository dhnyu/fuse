"""Thesis §3.5, ablation10_runtime.update/validation and checkpoint protocol."""

import sys, os, subprocess

sys.path.insert(0, os.path.abspath("python"))
import copy
from supplementary.fm_sum import *

if "LOCAL_RANK" not in os.environ:
    from sec_3_5_contrastive_learning_of_the_scene_encoder.devices import gpu_locks

    env = dict(os.environ, CUDA_VISIBLE_DEVICES="0,1", NCCL_P2P_DISABLE="1", NCCL_IB_DISABLE="1")
    with gpu_locks():
        subprocess.run(
            [
                sys.executable,
                "-m",
                "torch.distributed.run",
                "--standalone",
                "--nproc_per_node=2",
                __file__,
                sys.argv[1],
            ],
            env=env,
            check=True,
        )
    sys.exit()
from sec_3_5_contrastive_learning_of_the_scene_encoder.optimization import (
    torch,
    dist,
    DDP,
    configure_process,
    MomentumModel,
    state_content_digest,
    assemble,
    encoder_input,
    to_device,
    ExactScheduler,
    empty_queue,
    update,
    validation,
    rng,
    restore_rng,
    evaluate_selection_candidate,
    qualifies_patience_reset,
    save_json,
    stamp,
    time,
    datetime,
)


def worker(name, mode):
    root = ROOT / "model_runs" / name
    root.mkdir(exist_ok=True, parents=True)
    v, ref = values()
    grid = read(OWS / "configurations/grid.json")
    assert v["config"] == grid["effective_training"] and v["model_config"] == grid["effective_model"]
    rank = int(os.environ["LOCAL_RANK"])
    device = configure_process(v["config"], rank)
    dist.init_process_group("nccl", device_id=device, timeout=datetime.timedelta(minutes=20))
    model = MomentumModel(v["model_config"], v["vocabulary_sizes"], "FM").to(device)
    initial = state_content_digest(model.online.state_dict())
    assert initial == read(OWS / "model_runs/FM/result.json")["initial_hash"]
    before = sum(p.numel() for p in model.online.parameters())
    baseline = copy.deepcopy(model.online).eval() if mode == "smoke" else None
    convert(model.online)
    convert(model.target)
    after = sum(p.numel() for p in model.online.parameters())
    binding = {
        "sources": {
            p: sha(p)
            for p in [
                "scripts/fm_sum_train.py",
                "python/supplementary/fm_sum.py",
                "config/fm_sum.json",
                "python/sec_3_5_contrastive_learning_of_the_scene_encoder/optimization.py",
                "python/sec_3_4_scene_representation/pooling.py",
                "python/sec_3_5_contrastive_learning_of_the_scene_encoder/distributed.py",
                "python/sec_3_5_contrastive_learning_of_the_scene_encoder/contrastive.py",
                "python/sec_3_4_scene_representation/scene.py",
                "config/training.yml",
                "config/model_inputs.yml",
                "config/models.yml",
            ]
        }
    }
    if mode == "smoke":
        pop = read(OWS / "manifests/populations.json")
        for split in ("training", "validation"):
            assert list(getattr(v["data"], split + "_scenes")) == pop[split]
        assert sha(ref["checkpoint"]) == ref["sha256"]
        assert all(torch.equal(p, baseline.state_dict()[k]) for k, p in model.online.state_dict().items())
        assert before - after == 8257
        x = torch.arange(6 * 256, device=device, dtype=torch.float32).reshape(6, 256)
        out = model.online._pool(
            x,
            torch.tensor([0, 1, 2, 0, 0, 2], device=device),
            torch.tensor([0, 0, 0, 1, 0, -1], device=device),
            3,
        )
        assert (
            torch.equal(out[0, 0], x[0] + x[4])
            and torch.equal(out[1, 0], x[3])
            and not out[1, 1:].any()
            and not out[2].any()
            and torch.equal(out[0, 2], x[2])
        )
        b, g = assemble(v, [("validation_gallery", s, None) for s in pop["validation"][:4]])
        args = (to_device(encoder_input(b, "FM"), device), tuple(t.to(device) for t in g))
        with torch.no_grad():
            assert torch.equal(baseline(*args)["entity"], model.online.eval()(*args)["entity"])
        model.online.train()
        if rank == 0:
            write(ROOT / "populations.json", pop)
            write(
                ROOT / "configuration_diff.json",
                dict(
                    **SPEC,
                    parameters=[before, after],
                    initial_FM=initial,
                    shared=state_content_digest(model.online.state_dict()),
                    training=v["config"],
                    architecture=v["model_config"],
                    reference_selection=ref,
                    checks="sparse padding empty mixed and prepool PASS",
                    **binding,
                ),
            )
    else:
        assert (
            mode == "train"
            and read(root / "smoke.json")["status"] == "PASS"
            and binding["sources"] == read(ROOT / "configuration_diff.json")["sources"]
        )
    stats = {}

    def observe(m, args, out):
        if m.training:
            z = args[0].detach()
            stats.update(
                pool_max=z[:, :768].reshape(-1, 256).norm(dim=1).max(),
                fusion_max=out.detach().norm(dim=1).max(),
            )

    model.online.scene_fusion.register_forward_hook(observe)
    try:
        optimizer = torch.optim.AdamW(
            model.online.parameters(),
            lr=0.001,
            weight_decay=v["config"]["optimizer"]["weight_decay"],
            betas=tuple(v["config"]["optimizer"]["betas"]),
            eps=v["config"]["optimizer"]["eps"],
        )
        scheduler = ExactScheduler(optimizer, 0.001)
        queue = empty_queue(device, 8192, 256)
        start = 1
        best = None
        wait = 0
        history = []
        if mode == "train":
            cps = sorted(root.glob("epoch_*.pt"))
            if cps:
                cp = torch.load(cps[-1], map_location="cpu", weights_only=False)
                if cp["source_binding"] != binding["sources"]:
                    origin = binding.get("resume_sources", {}).get(name)
                    if (
                        not origin
                        or sha(cps[-1]) != origin["checkpoint_sha256"]
                        or cp["source_binding"] != origin["source_binding"]
                    ):
                        raise RuntimeError("resume code mismatch")
                if cp["config"] != v["config"]:
                    raise RuntimeError("resume training configuration changed")
                model.online.load_state_dict(cp["online_model"])
                model.target.load_state_dict(cp["ema_model"])
                optimizer.load_state_dict(cp["optimizer"])
                scheduler = ExactScheduler(optimizer, 0.001, cp["update"])
                queue = to_device(cp["queue"], device)
                best = cp["best"]
                wait = cp["patience"]
                history = cp["validation_history"]
                start = cp["epoch"] + 1
                restore_rng(cp["rng"][rank])
        ddp = DDP(model.online, device_ids=[rank], find_unused_parameters=False, bucket_cap_mb=50)
        t0 = time.monotonic()
        if mode == "smoke":
            trace = [
                update(ddp, model, v, optimizer, scheduler, queue, device, rank, 1, i) for i in range(2)
            ]
            result = validation(model.online, v, device, rank, 1, limit=16)
            hashes = [None] * 2
            dist.all_gather_object(hashes, state_content_digest(queue))
            assert hashes[0] == hashes[1]
            if rank == 0:
                save_json(
                    root / "smoke.json",
                    dict(
                        status="PASS",
                        trace=trace,
                        validation=result,
                        queue_synchronized=True,
                        elapsed_seconds=time.monotonic() - t0,
                        max_memory_bytes=torch.cuda.max_memory_allocated(),
                        time=stamp(),
                    ),
                    True,
                )
            return
        assert mode == "train" and (root / "smoke.json").exists()
        if wait < 4:
            for epoch in range(start, 201):
                for i in range(76):
                    event = update(ddp, model, v, optimizer, scheduler, queue, device, rank, epoch, i)
                    if rank == 0:
                        event.update(
                            **{k: float(t) for k, t in stats.items()},
                            peak_bytes=torch.cuda.max_memory_allocated(),
                            time=stamp(),
                            elapsed_seconds=time.monotonic() - t0,
                        )
                        with (root / "training.jsonl").open("a") as f:
                            f.write(json.dumps(event) + "\n")
                        if i % 5 == 0:
                            save_json(root / "status.json", dict(state="TRAINING", **event))
                if epoch % 5:
                    continue
                result = validation(model.online, v, device, rank, epoch)
                history.append(result)
                selected, _ = evaluate_selection_candidate(result, best, 1e-4)
                reset = qualifies_patience_reset(result, best, 1e-4)
                wait = 0 if reset else wait + 1
                if selected:
                    best = dict(result, checkpoint=str(root / f"epoch_{epoch:03d}.pt"))
                all_rng = [None] * 2
                dist.all_gather_object(all_rng, rng())
                if rank == 0:
                    dest = root / f"epoch_{epoch:03d}.pt"
                    assert not dest.exists()
                    cp = dict(
                        online_model=model.online.state_dict(),
                        ema_model=model.target.state_dict(),
                        optimizer=optimizer.state_dict(),
                        queue=queue,
                        update=scheduler.completed_updates,
                        epoch=epoch,
                        best=best,
                        patience=wait,
                        validation_history=history,
                        rng=all_rng,
                        source_binding=binding["sources"],
                        model=name,
                        config=v["config"],
                    )
                    tmp = dest.with_suffix(".stage")
                    torch.save(cp, tmp)
                    os.rename(tmp, dest)
                    save_json(root / "validation_history.json", history)
                    save_json(
                        root / "status.json",
                        dict(state="VALIDATED", epoch=epoch, patience=wait, best=best, time=stamp()),
                    )
                dist.barrier()
                if wait >= 4:
                    break
        assert best is not None
        if rank == 0:
            save_json(
                root / "selected.json",
                dict(
                    model=name,
                    mode="new_training",
                    checkpoint=best["checkpoint"],
                    sha256=sha(best["checkpoint"]),
                    validation={k: v for k, v in best.items() if k != "checkpoint"},
                    seed=v["config"]["training"]["root_seed"],
                    stopped_epoch=history[-1]["completed_epoch"],
                    resume_origin=binding.get("resume_sources", {}).get(name),
                    time=stamp(),
                ),
                True,
            )
            save_json(root / "status.json", dict(state="COMPLETE", selected=best, time=stamp()))
    finally:
        dist.destroy_process_group()


worker("FM-Sum", sys.argv[1])
