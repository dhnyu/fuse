import hashlib
import json

import numpy as np
import pandas as pd
from audit import unit
from compare import F, W, coords, encode, netnames, seeds, tag
from perturb import experiments, synthetic
from sec_3_5_contrastive_learning_of_the_scene_encoder import optimization as rt
from source500 import h
from spectral import features

assert len(dict(experiments(synthetic(), np.random.default_rng(1)))) >= 19
for split, n, v in [
    ("training", 2421, 9),
    ("validation", 1000, 3),
    ("evaluation", 9000, 3),
]:
    z = np.load(W / (split + ".npy"))
    assert z.shape == (n, v, 3, 129)
    assert np.allclose(
        features(z), np.load(W / (split + "_features.npy")), rtol=0, atol=1e-12
    )
x = features(z[:, 0])
records = []
for s in seeds:
    for m in netnames:
        path = tag(m, s) + ".npy"
        a = np.load(W / "vectors" / path)
        assert np.allclose(a, unit(encode(m, s, x).astype(float)), atol=1e-6)
        ranks = np.load(W / "ranks" / path)
        assert (ranks != np.arange(n)[:, None]).all()
        assert np.linalg.norm(coords[:, None] - coords[ranks[1]], axis=2).min() >= 2000
    for k in ["G2", "G3", "G4"]:
        folder = W / "runs" / f"{k}-{s}"
        best = None
        for r in pd.read_csv(folder / "history.csv").dropna(subset=["ce"]).itertuples():
            v = dict(
                completed_epoch=r.epoch,
                validation_retrieval_loss=r.ce,
                mean_source_separation_margin=r.margin,
            )
            if rt.evaluate_selection_candidate(v, best, 0.0001)[0]:
                best = v
        assert (
            best["completed_epoch"] == json.loads((folder / "done").read_text())["best"]
        )
        for label in ["init", "best", "final"]:
            p = folder / (label + ".pt")
            records.append(
                dict(
                    model=k,
                    seed=s,
                    label=label,
                    path=str(p.relative_to(W)),
                    sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
                )
            )
    assert np.array_equal(
        np.load(W / "vectors" / f"G3-Init_{s}.npy"),
        np.load(W / "vectors" / f"G4-Z-Init_{s}.npy"),
    )
pd.DataFrame(records).to_csv(F / "checkpoints.csv", index=False)
files = [p for p in W.iterdir() if p.suffix in [".csv", ".npy", ".npz", ".wkb"]]


def digest(p):
    with p.open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


(F / "inputs.json").write_text(
    json.dumps(dict(parents=h, files={p.name: digest(p) for p in files}), indent=2)
)
print("verified")
