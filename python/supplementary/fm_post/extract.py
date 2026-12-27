"""Frozen, two-GPU reduced forward. Ranking files act as completed-epoch markers."""

import hashlib
import os
import time
from pathlib import Path

import numpy as np
import torch
import torch.distributed as dist
from reduced import R, load, ranks, reserve, rt, scenes, setup
from scipy.spatial.distance import cdist

out = Path(os.environ["OUT"])
rank = int(os.environ["LOCAL_RANK"])
lock = reserve()
v, dev, m = setup(rank, 152973715)
net = m.online.eval()
df = scenes("evaluation")
xy = df[["center_x", "center_y"]].values
distances = cdist(xy, xy)
root = Path(os.environ["FAST"]) / "eval"
if not (root / "08992.pt").exists():
    root = R / "eval"
batches = []
ids = []
rows = []
for i, p in enumerate(sorted(root.glob("*.pt"))):
    x, g = load(p)
    if i % 2 == rank:
        rows.extend(range(len(ids), len(ids) + len(x["scene_ids"])))
        batches.append((rt.to_device(x, dev), tuple(t.to(dev) for t in g)))
    ids += x["scene_ids"]
ix = df.set_index("scene_id").index.get_indexer(ids)
assert sorted(ix) == list(range(9000))
if not rank:
    df.to_csv(out / "gallery.csv", index=False)
print("ready", rank, len(rows), torch.cuda.memory_allocated(), flush=True)
with torch.no_grad():
    for e in range(201):
        for model in ["FM0", "FM1"] if e <= 119 else ["FM0"]:
            d = out / model
            if (d / f"r{e}.npz").exists():
                continue
            t = time.perf_counter()
            src = R / (model + "-152973715") / f"e{e}.pt"
            net.load_state_dict(load(src), strict=True)
            z = torch.cat([net(x, g)["scene_embedding"] for x, g in batches])
            assert (
                z.shape == (len(rows), 256)
                and torch.isfinite(z).all()
                and (z.norm(dim=1) > 0).all()
            )
            both = [None, None]
            dist.all_gather_object(both, (ix[rows], z.cpu()))
            if not rank:
                z = torch.cat([q for _, q in both])[
                    np.argsort(np.concatenate([a for a, _ in both]))
                ]
                sec = time.perf_counter() - t
                if model == "FM1" and e == 0:
                    assert np.array_equal(z.numpy(), np.load(out / "FM0/z0.npy"))
                np.save(d / f"z{e}.npy", z.numpy())
                result = ranks(z, distances, dev)
                np.savez(
                    d / "tmp.npz",
                    **result,
                    norm=z.norm(dim=1).numpy(),
                    seconds=sec,
                    sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
                    peak=torch.cuda.max_memory_allocated(),
                )
                os.replace(d / "tmp.npz", d / f"r{e}.npz")
                print(
                    time.strftime("%T"),
                    model,
                    e,
                    round(sec, 3),
                    round(time.perf_counter() - t, 3),
                    flush=True,
                )
            dist.barrier()
dist.destroy_process_group()
