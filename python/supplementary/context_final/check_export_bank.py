"""Replay the two selected exports in bounded batches. Retain only the verification table."""
import csv
import json
import os
from pathlib import Path

if os.getenv("FUSE_DEVICE") != "gpu" or not os.getenv("FUSE_GPU_LOCK_FD"):
    raise SystemExit("Run on the Worker under the GPU lock")

import numpy as np
import torch
from inputs import array
from links import base, frame, offset
from predict import panel_file
from runtime import positions, samples
from stage3 import encode_batch, load_encoder


@torch.inference_mode()
def replay(split, state, name, epoch):
    enc = load_encoder(state, "cuda")
    assert not enc.training and not any(p.requires_grad for p in enc.parameters())
    ptr, t, xy, h = (array(split, key) for key in ("ptr", "t", "xy", "h"))
    index = positions(split)
    reference = np.load(panel_file(name, epoch, split), mmap_mode="r")[0, -1]
    assert reference.shape == (len(index), 32)
    highest = 0.0
    stop = rows = matched = 0
    torch.cuda.reset_peak_memory_stats()
    for i, j in samples(split, 115000):
        assert stop == i
        batch = encode_batch(enc, split, i, j, mode="U")
        a, b = int(ptr[i]), int(ptr[j])
        assert rows == a
        assert batch["scene_id"] == frame.scene_id.iloc[offset[split]+i:offset[split]+j].tolist()
        assert batch["ptr"].tolist() == (ptr[i:j+1]-a).tolist()
        ids = torch.from_numpy(np.arange(a, b) - np.repeat(ptr[i:j],np.diff(ptr[i:j+1])))
        assert torch.equal(batch["local_entity_id"].cpu(), ids)
        assert torch.equal(batch["entity_type"].cpu(), torch.from_numpy(t[a:b]))
        assert torch.equal(batch["representative_point"].cpu(), torch.from_numpy(xy[a:b]))
        z = batch["contextualized_entity_embedding"]
        assert z.shape == (b-a,128) and torch.isfinite(z).all()
        assert torch.equal(z[:,:96], batch["entity_embedding"])
        assert torch.equal(z[:,:96], torch.from_numpy(h[a:b]).cuda())
        assert torch.equal(z[:,96:], batch["context_embedding"])
        assert torch.equal(z[:,:64], batch["geometry_embedding"])
        assert torch.equal(z[:,64:96], batch["semantic_embedding"])
        pos = np.flatnonzero((index >= a) & (index < b))
        if len(pos):
            orig = torch.from_numpy(reference[pos])
            ctx = z[torch.from_numpy(index[pos]-a).cuda(),96:].cpu()
            torch.testing.assert_close(ctx, orig, atol=3e-5, rtol=1e-4)
            highest = max(highest, float((ctx-orig).abs().max()))
        matched += len(pos)
        stop, rows = j, b
        del batch, z
    assert stop == len(ptr)-1 and rows == len(h) and matched == len(index)
    return dict(split=split, state=state, epoch=epoch, scenes=stop, empty=int((np.diff(ptr)==0).sum()),
                rows=rows, prefix_equal=True, metadata_equal=True, finite=True, panel_rows=matched,
                panel_abs_max=highest, peak_MiB=torch.cuda.max_memory_allocated()/2**20)


if __name__ == "__main__":
    torch.set_num_threads(1)
    torch.cuda.set_per_process_memory_fraction(.50)
    torch.backends.cuda.matmul.allow_tf32 = False
    choice = json.loads((base/"choice.json").read_text())
    assert choice["mode"] == "U" and choice["graph"] == "G4"
    with (Path(os.environ["FUSE_RESULT"])/"export_bank.csv").open("x", newline="") as f:
        for state,epoch in (("best",choice["epoch"]),("init",0)):
            for split in ("validation","training","evaluation"):
                result = replay(split, state, choice["name"], epoch)
                if not f.tell():
                    writer = csv.DictWriter(f,fieldnames=list(result))
                    writer.writeheader()
                writer.writerow(result)
                f.flush()
                print(result, flush=True)
