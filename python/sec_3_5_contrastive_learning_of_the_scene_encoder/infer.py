import sys
import json, os
from pathlib import Path
from sec_3_5_contrastive_learning_of_the_scene_encoder.files import sha


def regression(request):
    import numpy as np
    import pandas as pd
    import torch
    import yaml
    from sec_3_4_scene_representation.scene import encoder, encoder_input
    from sec_3_5_contrastive_learning_of_the_scene_encoder.optimization import parameters
    from sec_3_5_contrastive_learning_of_the_scene_encoder.devices import gpu_locks
    from sec_3_5_contrastive_learning_of_the_scene_encoder.data import (
        build_vocabulary,
        validate_vocabulary_contract,
    )
    from sec_3_2_encoders_for_four_entity_modalities.geometry_reader import GeometryReader
    from sec_3_4_scene_representation.scene import original_batch
    from sec_3_5_contrastive_learning_of_the_scene_encoder.contrastive import to_device
    from sec_3_5_contrastive_learning_of_the_scene_encoder.files import effective

    name = request["model"]
    study = Path(request["study_root"])
    selected = json.loads((study / name / "selected.json").read_text())
    if sha(selected["checkpoint"]) != selected["sha256"]:
        raise ValueError("Checkpoint checksum mismatch")
    r = dict(
        checkpoint=selected["checkpoint"],
        scene_ids=study / "scene_ids.csv",
        embeddings=study / name / "embeddings.npy",
        routed=effective(study, name),
    )
    c = yaml.safe_load(Path("config/models.yml").read_text())
    routed = parameters(name)
    # Identity remains grounded in historical effective configuration.
    if routed["scientific"] != r["routed"]["scientific"]:
        raise ValueError("Runtime/effective scientific mismatch")
    torch.set_num_threads(1)
    os.environ["CUBLAS_WORKSPACE_CONFIG"] = ":4096:8"
    torch.use_deterministic_algorithms(True)
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cudnn.benchmark = False
    s10 = Path(c["s10_root"])
    original = json.loads((s10 / "original_inputs/manifest.json").read_text())
    vocab = build_vocabulary(c["categories"])
    device = torch.device("cuda:0")
    gm = None
    if name in (
        "FM",
        "VM-all",
        "VM-all-context",
        "VM-geographic",
        "VM-geographic-context",
        "vm_all_semantic_context",
        "fm_semantic_context",
    ):
        gm = GeometryReader(
            s10 / "geometry_features/manifest.json",
            original,
            routed["model"]["model"]["geometry"],
            dict(device="cuda:0", inference_seed=20260916, batch_size=1),
        )
    ids = pd.read_csv(r["scene_ids"]).scene_id.tolist()
    indices = np.linspace(0, len(ids) - 1, 6, dtype=int)
    saved = np.load(r["embeddings"], allow_pickle=False)
    hashes = {x["path"]: x["sha256"] for x in original["files"]}
    records = []
    with gpu_locks(), torch.inference_mode():
        model = encoder(routed["model"], validate_vocabulary_contract(vocab), name).to(device)
        model.load_state_dict(
            torch.load(r["checkpoint"], map_location="cpu", weights_only=False)["online_model"], strict=True
        )
        model.eval()
        for i in indices:
            path = s10 / "original_inputs" / f"{ids[i]}.pt"
            if sha(path) != hashes[path.name]:
                raise ValueError("Original input checksum mismatch")
            sample = torch.load(path, map_location="cpu", weights_only=False)
            batch, _ = original_batch(sample, name, vocab)
            geometry = None if gm is None else tuple(t.to(device) for t in gm.get(sample))
            z = model(to_device(encoder_input(batch, name), device), geometry)["scene_embedding"]
            z = torch.nn.functional.normalize(z, dim=1).cpu().numpy()[0]
            delta = float(np.max(np.abs(z - saved[i])))
            # Match the existing ablation10 inference compatibility tolerance.
            if not np.allclose(z, saved[i], atol=1e-6, rtol=1e-5):
                raise ValueError(f"Inference mismatch {name} {ids[i]} {delta}")
            records.append(
                dict(scene_id=ids[i], max_absolute_difference=delta, input_sha256=hashes[path.name])
            )
    return records


def infer(request):
    """Fresh selected checkpoint → original validation-scene pre-head embeddings."""
    import numpy as np, pandas as pd, torch
    import sec_3_5_contrastive_learning_of_the_scene_encoder.optimization as rt
    from sec_3_4_scene_representation.scene import encoder, encoder_input
    from sec_3_5_contrastive_learning_of_the_scene_encoder.train import load_training_values
    from sec_3_5_contrastive_learning_of_the_scene_encoder.contrastive import to_device
    from sec_3_5_contrastive_learning_of_the_scene_encoder.devices import gpu_locks

    selected = json.loads(Path(request["selected"]).read_text())
    if selected["status"] != "complete" or selected.get("legacy") is not False:
        raise ValueError("Fresh complete checkpoint required")
    if sha(selected["checkpoint"]) != selected["sha256"]:
        raise ValueError("Checkpoint checksum mismatch")
    cfg = selected["binding"]["training"]
    v = load_training_values(cfg, selected["binding"].get("prepared_dataset"))
    inference = request.get("inference", dict(split="validation", scenes=cfg["validation_scenes"]))
    if inference["split"] not in ("validation", "evaluation"):
        raise ValueError("Unsupported inference split")
    binding = dict(
        checkpoint=selected["sha256"],
        config=cfg,
        inference=inference,
        sources=request.get("implementation"),
    )
    from sec_3_5_contrastive_learning_of_the_scene_encoder.files import identity

    fresh = selected["binding"].get("prepared_dataset")
    if fresh:
        binding["prepared_dataset_sha256"] = sha(fresh)
    if inference["split"] == "evaluation" and not fresh:
        import yaml

        legacy = yaml.safe_load(Path("config/models.yml").read_text())
        binding["original_manifest_sha256"] = sha(
            Path(legacy["s10_root"]) / "original_inputs/manifest.json"
        )
    root = Path(request["output_root"]) / "fresh_inference" / identity(binding)
    root.mkdir(parents=True, exist_ok=True)
    rows = []
    vectors = []
    with gpu_locks(), torch.inference_mode():
        device = rt.configure_process(v["config"], 0)
        model = encoder(v["model_config"], v["vocabulary_sizes"], cfg["model"]).to(device)
        model.load_state_dict(
            torch.load(selected["checkpoint"], map_location="cpu", weights_only=False)["online_model"],
            strict=True,
        )
        model.eval()
        if inference["split"] == "evaluation" and fresh:
            from sec_3_4_scene_representation.scene import original_batch

            ids = v["data"].result["evaluation_ids"][: inference["scenes"]]
            if v["data"].result.get("dataset_release"):
                centers = {r["scene_id"]: r["center"] for r in v["data"].result["centers"]}
            else:
                obs = json.loads(Path(v["data"].result["observations"]).read_text())
                centers = {r["scene_id"]: r["center"] for r in obs["result"]["records"]}
        else:
            ids = v["data"].validation_scenes[: inference["scenes"]]
        for sid in ids:
            if inference["split"] == "evaluation" and fresh:
                sample = v["data"].sample("evaluation_original", sid, None)
                sample["scene_center_5186"] = torch.tensor(centers[sid], dtype=torch.float64)
                batch, _ = original_batch(sample, cfg["model"], v["vocabulary"])
                batch["scene_center_5186"] = torch.tensor([centers[sid]], dtype=torch.float64)
                g = (
                    None
                    if v["geometry_cache"] is None
                    else v["geometry_cache"]._get("evaluation_original", sid, sample["view_id"])
                )
            else:
                batch, g = rt.assemble(v, [("validation_gallery", sid, None)])
            geom = None if g is None else tuple(x.to(device) for x in g)
            z = model(to_device(encoder_input(batch, cfg["model"]), device), geom)["scene_embedding"]
            z = torch.nn.functional.normalize(z, dim=1).cpu().numpy()[0]
            if not np.isfinite(z).all():
                raise ValueError("Nonfinite embedding")
            xy = (
                centers[sid]
                if fresh and inference["split"] == "evaluation"
                else batch["scene_center_5186"][0].tolist()
            )
            rows.append(dict(scene_id=sid, center_x=xy[0], center_y=xy[1]))
            vectors.append(z)
    x = np.stack(vectors)
    order = np.argsort([r["scene_id"] for r in rows])
    x = x[order]
    rows = [rows[i] for i in order]
    stage = root / "embeddings.stage.npy"
    np.save(stage, x)
    final = root / "embeddings.npy"
    if final.exists() and not np.array_equal(np.load(final), x):
        raise ValueError("Fresh inference output collision")
    stage.replace(final)
    ids = root / "scene_ids.csv"
    pd.DataFrame(rows).to_csv(ids, index=False)

    meta = dict(model=cfg["model"], sha256=sha(final), scene_ids_sha256=sha(ids), shape=list(x.shape))
    metadata = final.with_suffix(".json")
    metadata.write_text(json.dumps(meta))
    return final, ids, metadata


if __name__ == "__main__":
    import yaml

    config = yaml.safe_load(Path(sys.argv[1]).read_text())
    for path in infer(
        dict(selected=sys.argv[2], inference=config["inference"], output_root=config["output_root"])
    ):
        print(path)
