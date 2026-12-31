"""Use a locked GPU for outstanding inference once training has finished."""

import subprocess
import sys
import time
from pathlib import Path

import pandas as pd
import torch
from batches import Data, config
from data import device
from independent import load_entity_encoder
from independent import root as cf
from inputs import array
from links import base
from predict import artifacts, evaluate
from runtime import load_model


@torch.inference_mode()
def benchmark(dev):
    e8 = sum(
        p.numel()
        for k, p in load_entity_encoder(cf / "E8-96/encoder.pt").named_parameters()
        if k != "type_code.weight"
    )
    rows = []
    for f in sorted(base.glob("C*/done")):
        name = f.parent.name
        cfg = config(name)
        d = Data("validation", cfg["graph"], dev, cfg["pre"], 0, 80)
        net = load_model(name, "best", dev)
        a = d.args(torch.zeros(len(d.h), device=dev, dtype=torch.bool), 0, 80)
        for _ in range(4):
            net.encoder(*a)
        torch.cuda.synchronize()
        torch.cuda.reset_peak_memory_stats()
        start = time.perf_counter()
        for _ in range(20):
            net.encoder(*a)
        torch.cuda.synchronize()
        sec = (time.perf_counter() - start) / 20
        enc = sum(p.numel() for p in net.encoder.parameters())
        h = pd.read_csv(f.parent / "history.csv")
        assert len(h) == 61
        best = h.loc[int(f.read_text())]
        rows.append(
            dict(
                name=name,
                **cfg,
                best=int(best.epoch),
                val=best.val_loss,
                final=h.val_loss.iat[-1],
                context=enc,
                encoder=enc + e8,
                decoder=sum(p.numel() for p in net.head.parameters()),
                edges=int(
                    array(
                        "training" if cfg["region"] == "all" else "east",
                        str(cfg["graph"]) + "ptr",
                    )[-1]
                ),
                train_s=h.seconds[1:].sum(),
                valid_s=h.valid_s[1:].sum(),
                GiB=h.GiB.max(),
                inference_s=sec,
                objects_s=len(d.h) / sec,
                scenes_s=80 / sec,
                inference_MiB=torch.cuda.max_memory_allocated() / 2**20,
            )
        )
        del d, a, net
    pd.DataFrame(rows).to_csv(base / "runs.csv", index=False)


if __name__ == "__main__":
    gpu = int(sys.argv[1])
    lock, dev = device(gpu)
    if gpu == 0:
        benchmark(dev)
    jobs = []
    for f in sorted(base.glob("C*/done")):
        if len(sys.argv) > 2 and f.parent.name not in sys.argv[2:]:
            continue
        name = f.parent.name
        splits = (
            ["west"]
            if name.endswith("block")
            else ["training", "validation", "evaluation"]
        )
        for s in splits:
            evaluate([name], dev, s)
        if not (artifacts(name) / (splits[-1] + "-scores.csv")).exists():
            jobs.append(
                subprocess.Popen(
                    [sys.executable, str(Path(__file__).with_name("run_eval.py")), name]
                )
            )
    for p in jobs:
        assert p.wait() == 0
