"""Benchmark both exported inference paths on matched scenes, without training."""
import json
import os
from pathlib import Path
import time

if not os.getenv("FUSE_JOB") or os.uname().nodename.split(".")[0]=="songlab":
    raise SystemExit("Run on the Worker")

import numpy as np
import pandas as pd
import torch
from batches import key
from fuse_paths import path
from inputs import array
from jobs import seeds
from links import base
from stage3 import encode_batch, load_encoder

out=Path(os.environ["FUSE_RESULT"])
device="cuda" if os.environ["FUSE_DEVICE"]=="gpu" else "cpu"


def sync():
    if device=="cuda":
        torch.cuda.synchronize()


@torch.inference_mode()
def measure():
    choice=json.loads((base/"choice.json").read_text())
    arch=choice["name"].split("_")[0]
    assert choice["graph"]=="G4"
    split="validation"
    ptr=array(split,"ptr")
    # Same five scenes as the pre-migration reload diagnostic. One full scene at a time.
    rows=[]
    for rs in seeds:
        name=key(arch,4,choice["relation"],rs=rs)
        for state in ["init","best"]:
            checkpoint=path("FUSE_CHECKPOINT_ROOT","stage2",name,state+"_encoder.pt")
            encoder=load_encoder(device=device,checkpoint=checkpoint)
            for mode in ("U","LOO"):
                encode_batch(encoder,split,0,1,mode)
                sync()
                for scene in range(5):
                    if device=="cuda":
                        torch.cuda.reset_peak_memory_stats()
                    duration=[]
                    for _ in range(3):
                        sync()
                        start=time.perf_counter()
                        v=encode_batch(encoder,split,scene,scene+1,mode)
                        sync()
                        duration.append(time.perf_counter()-start)
                        n=len(v["entity_embedding"])
                        assert n==ptr[scene+1]-ptr[scene]
                        assert torch.equal(v["entity_embedding"],v["contextualized_entity_embedding"][:,:96])
                        assert v["context_embedding"].shape==(n,32) and v["context_embedding"].isfinite().all()
                        del v
                    sec=float(np.median(duration))
                    peak=torch.cuda.max_memory_allocated()/2**20 if device=="cuda" else None
                    rows.append(dict(name=name,seed=rs,state=state,mode=mode,device=device,
                                     validation_scene=scene,objects=n,seconds=sec,objects_per_s=n/sec,
                                     gpu_allocated_MiB=peak,repeat1=duration[0],repeat2=duration[1],repeat3=duration[2]))
                print(name,state,mode,sum(r["seconds"] for r in rows[-5:]),flush=True)
    df=pd.DataFrame(rows)
    assert len(df)==60
    df.to_csv(out/"timings.csv",index=False)
    timing=df.groupby(["seed","state","mode"]).seconds.sum().unstack()
    print("Five-scene totals, median of 3 passes per scene")
    print(timing.assign(loo_over_u=timing.LOO/timing.U).to_string())


if __name__=="__main__":
    torch.set_num_threads(1)
    if device=="cuda":
        torch.cuda.set_per_process_memory_fraction(.65)
        torch.backends.cuda.matmul.allow_tf32=False
    measure()
