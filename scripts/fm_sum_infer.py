"""Full legacy evaluation inference, original observations, pre-projection embeddings."""

import os

os.environ["CUBLAS_WORKSPACE_CONFIG"] = ":4096:8"
for k in ["OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"]:
    os.environ[k] = "1"
import sys, time, fcntl, argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from supplementary.fm_sum import *
import torch, yaml
from sec_3_4_scene_representation.scene import encoder, encoder_input, original_batch
from sec_3_5_contrastive_learning_of_the_scene_encoder.optimization import parameters
from sec_3_5_contrastive_learning_of_the_scene_encoder.data import (
    build_vocabulary,
    validate_vocabulary_contract,
)
from sec_3_5_contrastive_learning_of_the_scene_encoder.contrastive import to_device, state_content_digest
from sec_3_2_encoders_for_four_entity_modalities.geometry_reader import GeometryReader

ap = argparse.ArgumentParser()
ap.add_argument("--models", nargs="+", default=["FM", "FM-Sum"])
a = ap.parse_args()
lock = Path("/mnt/hdd002/dhnyu/fusedata/runtime/gpu_locks/gpu1.lock").open("a+")
fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
device = torch.device("cuda:1")
torch.cuda.set_device(device)
torch.set_num_threads(1)
torch.use_deterministic_algorithms(True)
torch.backends.cuda.matmul.allow_tf32 = False
torch.backends.cudnn.allow_tf32 = False
torch.backends.cudnn.benchmark = False
r = parameters("FM")
roots = yaml.safe_load(Path("config/models.yml").read_text())
vocab = build_vocabulary(roots["categories"])
sizes = validate_vocabulary_contract(vocab)
s10 = Path(roots["s10_root"])
original = read(s10 / "original_inputs/manifest.json")
pins = {r["path"]: r["sha256"] for r in original["files"]}
creation = read(s10 / "geometry_features/manifest.json")["body"]["creation"]
gm = GeometryReader(
    s10 / "geometry_features/manifest.json",
    original,
    r["model"]["model"]["geometry"],
    dict(device=creation["device"], inference_seed=creation["seed"], batch_size=creation["batch_size"]),
)
ids = read(RANDOM / "embeddings/scene_ids.json")
assert len(ids) == len(set(ids)) == 9000
assert set(ids) == set(read(ROOT / "populations.json")["evaluation"])
counts = []
raw = {}
pools = {}
models = {}
states = {}
cp = {}
out = {}
norms = {}
repeat = {}
for name in a.models:
    dest = ROOT / "embeddings" / name
    if (dest / "receipt.json").exists():
        continue
    base_name = name.split("_epoch")[0]
    if "_epoch" in name:
        p = ROOT / "model_runs" / base_name / f"epoch_{int(name.split('_epoch')[1]):03d}.pt"
        selected = dict(
            checkpoint=str(p),
            sha256=sha(p),
            selection="preregistered common epoch20 diagnostic; not evaluation-selected",
        )
    else:
        selected = read((REF if name == "FM" else ROOT / "model_runs") / name / "selected.json")
        p = Path(selected["checkpoint"])
    assert sha(p) == selected["sha256"]
    state = torch.load(p, map_location="cpu", weights_only=False)
    m = encoder(r["model"], sizes, "FM")
    m = convert(m) if name == "FM-Sum" else m
    m.load_state_dict(state["online_model"])
    m.to(device).eval().requires_grad_(False)
    models[name] = m
    states[name] = state_content_digest(m.state_dict())
    cp[name] = selected
    out[name] = []
    raw[name] = []
    pools[name] = []
    m.scene_fusion.register_forward_pre_hook(
        lambda mod, args, key=name: pools[key].append(args[0][0, :768].cpu().numpy().copy())
    )
    norms[name] = []
if not models:
    sys.exit(0)
start = time.monotonic()
torch.cuda.reset_peak_memory_stats()
with torch.inference_mode():
    for i, sid in enumerate(ids):
        path = s10 / "original_inputs" / f"{sid}.pt"
        assert sha(path) == pins[path.name]
        sample = torch.load(path, map_location="cpu", weights_only=False)
        b, _ = original_batch(sample, "FM", vocab)
        x = to_device(encoder_input(b, "FM"), device)
        g = tuple(z.to(device) for z in gm.get(sample))
        counts.append(torch.bincount(sample["entities"]["entity_type"].long(), minlength=3).tolist())
        for name, m in models.items():
            z = m(x, g)["scene_embedding"]
            assert torch.isfinite(z).all() and z.norm() > 1e-12
            y = torch.nn.functional.normalize(z, dim=1).cpu().numpy()[0]
            raw[name].append(z.cpu().numpy()[0])
            out[name].append(y)
            norms[name].append(float(z.norm()))
            if i in [0, 100, 4734, 8999]:
                yy = torch.nn.functional.normalize(m(x, g)["scene_embedding"], dim=1).cpu().numpy()[0]
                pools[name].pop()
                assert np.array_equal(y, yy)
                repeat.setdefault(name, []).append(sid)
        if i % 250 == 0:
            print(i, len(ids), time.monotonic() - start, flush=True)
for name, m in models.items():
    assert state_content_digest(m.state_dict()) == states[name]
    assert sha(cp[name]["checkpoint"]) == cp[name]["sha256"]
    dest = ROOT / "embeddings" / name
    dest.mkdir(parents=True, exist_ok=True)
    z = np.stack(out[name])
    assert z.shape == (9000, 256) and np.max(abs(np.linalg.norm(z, axis=1) - 1)) < 2e-6
    assert len(pools[name]) == 9000
    if name == "FM":
        np.testing.assert_allclose(z, np.load(REF / "FM/embeddings.npy"), atol=2e-6)
    np.save(dest / "counts.npy", counts)
    np.save(dest / "pooled.npy", pools[name])
    np.save(dest / "raw.npy", raw[name])
    np.save(dest / "embeddings.npy", z)
    np.save(dest / "raw_norms.npy", norms[name])
    write(dest / "scene_ids.json", ids)
    write(
        dest / "receipt.json",
        dict(
            status="PASS",
            model=name,
            selected=cp[name],
            scene_ids=ids,
            shape=z.shape,
            sha256=sha(dest / "embeddings.npy"),
            state_hash=states[name],
            weights_unchanged=True,
            exact_repeat_scene_ids=repeat[name],
            scope="full9000 original legacy evaluation",
            original_manifest_sha256=sha(s10 / "original_inputs/manifest.json"),
            geometry_manifest_sha256=sha(s10 / "geometry_features/manifest.json"),
            preprocessing_sha256=original["body"]["preprocessing_sha256"],
            vocabulary_sha256=sha(roots["categories"]),
            all_original_file_hashes_verified=True,
            torch_version=torch.__version__,
            device=str(device),
            dtype="float32",
            TF32=False,
            seconds_all_models=time.monotonic() - start,
            max_allocated_MiB=torch.cuda.max_memory_allocated() / 2**20,
        ),
    )
print("PASS", list(models), flush=True)
