import numpy as np

"""Throughput of just the original FM relation stack, on the same 80 validation scenes."""
import json
import sys
import time

import torch
from data import device, ip, load
from inputs import array
from links import base, frame
from reference import forward, network
from scene_encoder import relation_set_embedding
from training_support import deterministic_relation_layer


@torch.inference_mode()
def benchmark(dev):
    net = network("E0")
    parts = [load(f)[0] for f in sorted((ip / "val").glob("*.pt"))[:3]]
    assert [v for x, g in parts for v in x["scene_ids"]][:80] == frame.scene_id.iloc[
        2421:2501
    ].tolist()
    ptr = array("validation", "ptr")
    x = torch.cat([forward(net, a, g)["fused"] for a, g in parts])[: ptr[80]].to(dev)
    assert len(x) == ptr[80]
    net = net.to(dev)
    end = array("validation", "0ptr")[80]
    e = torch.tensor(
        np.stack([array("validation", "0" + k)[:end] for k in ["x", "y"]]), device=dev
    ).long()
    flags = torch.tensor(array("validation", "0bit")[:end], device=dev)

    def run():
        z = x
        rel = relation_set_embedding(flags, net.relation_embedding)
        for l in net.relation_layers:
            z = deterministic_relation_layer(l, z, e, rel)
        return z

    for _ in range(4):
        run()
    torch.cuda.synchronize()
    torch.cuda.reset_peak_memory_stats()
    start = time.perf_counter()
    for _ in range(20):
        run()
    torch.cuda.synchronize()
    sec = (time.perf_counter() - start) / 20
    row = {
        "n": len(x),
        "edges": int(end),
        "width": x.size(1),
        "params": sum(
            p.numel()
            for m in [net.relation_layers, net.relation_embedding]
            for p in m.parameters()
        ),
        "objects_s": len(x) / sec,
        "scenes_s": 80 / sec,
        "seconds": sec,
        "MiB": torch.cuda.max_memory_allocated() / 2**20,
    }
    print(row)
    (base / "fm.json").write_text(json.dumps(row))


if __name__ == "__main__":
    lock, dev = device(int(sys.argv[1]))
    benchmark(dev)
