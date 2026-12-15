"""Verify cross-artifact identities and write the reproducibility manifest."""

from supplementary.fm_sum import *
import subprocess, sys, platform, importlib.metadata as im
import pandas as pd

r = ROOT / "model_runs/FM-Sum"
selected = read(r / "selected.json")
assert sha(selected["checkpoint"]) == selected["sha256"]
D = ROOT / "diagnostics"
tr = pd.read_json(r / "training.jsonl", lines=True)
assert len(tr) == 76 * selected["stopped_epoch"] and np.isfinite(tr.select_dtypes("number")).all().all()
a = pd.read_csv(D / "descriptor_Q_summary.csv")
assert len(a) == 88 and a.n.min() > 0
p = pd.read_csv(D / "probing.csv")
assert len(p.query("fold==-1")) == 2 * 3 * 4 * 6
for m in ["FM", "FM-Sum"]:
    assert read(ROOT / "embeddings" / m / "scene_ids.json") == read(ROOT / "retrieval/scene_ids.json")
    assert (
        pd.read_csv(ROOT / "space" / m / "tables/variogram_bin_statistics.csv").pair_count.sum() == 40495500
    )
for k in ["local", "public"]:
    assert read(ROOT / (k + ".json"))["status"] == "PASS"
paths = [
    Path("python/supplementary/fm_sum.py"),
    *Path("scripts").glob("fm_sum*"),
    Path("tools/retrieval_inspector/fm_sum/map.js"),
    Path("config/fm_sum.json"),
    Path("config/study.yml"),
]
for k, h in read(ROOT / "configuration_diff.json")["sources"].items():
    assert sha(k) == h
products = [
    p
    for p in ROOT.rglob("*")
    if p.is_file()
    and not p.is_symlink()
    and p.name != "manifest_fm_sum.json"
    and "checkpoints" not in p.parts
]
write(
    ROOT / "manifest_fm_sum.json",
    dict(
        commit=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        python=sys.version,
        platform=platform.platform(),
        packages={
            k: im.version(k)
            for k in ["numpy", "torch", "pandas", "scipy", "scikit-learn", "umap-learn", "playwright"]
        },
        scripts={str(p): sha(p) for p in paths},
        outputs={str(p.relative_to(ROOT)): sha(p) for p in products},
        selected=selected,
        source=read(D / "reference.json"),
        training=dict(
            seconds=tr.elapsed_seconds.max(),
            rank0_peak_allocated_bytes=tr.peak_bytes.max(),
            pool_max=tr.pool_max.max(),
            fusion_max=tr.fusion_max.max(),
            gradient_max=tr.gradient_norm.max(),
        ),
    ),
)
print(len(products), "verified")
