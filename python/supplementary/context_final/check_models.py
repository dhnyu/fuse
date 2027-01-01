"""Worker B-5: strict saved weights, layer leakage, numerical and validation replay."""
import json
import os
from pathlib import Path
import sys

if os.getenv("FUSE_DEVICE") != "gpu" or os.uname().nodename.split(".")[0] == "songlab":
    raise SystemExit("Submit this check to the Worker with the single-GPU lock")

import numpy as np
import pandas as pd
import torch

from batches import config, Data, loss, summarize, widths
from inputs import array
from isolated import Batch
from links import base
from network import depths, load_context_encoder, Model
from runtime import load_model, states
from stage3 import encode_scene

out = Path(os.environ["FUSE_RESULT"])
reference = "C5-3L_4_3_1_152973715_all"


def weights_equal(left, right):
    assert left.keys() == right.keys()
    for k in left:
        assert torch.equal(left[k],right[k]), k


def check_epochs(name):
    cfg = config(name)
    net = Model(cfg,widths)
    folder = base / name
    hist = pd.read_csv(folder / "history.csv")
    assert hist.epoch.tolist()==list(range(61)) and np.isfinite(hist.val_loss).all()
    assert hist.val_loss.idxmin()==states(name)["best"]
    for ep in range(61):
        ck = torch.load(folder / f"e{ep}.pt",weights_only=True,map_location="cpu")
        assert ck["config"] == cfg and ck["epoch"] == ep
        net.load_state_dict(ck["model"],strict=True)
        assert all(torch.isfinite(p).all() for p in net.parameters())
    return float(hist.val_loss.min())


def compare(name, tag, ep, data):
    net = load_model(name,"e"+str(ep))
    alias = torch.load(base/name/(tag+".pt"),weights_only=True,map_location="cpu")
    assert alias["epoch"]==ep and alias["config"]==config(name)
    weights_equal(net.state_dict(),alias["model"])
    enc = load_context_encoder(base/name/(tag+"_encoder.pt"))
    assert enc.config==config(name)
    weights_equal(net.encoder.state_dict(),enc.state_dict())
    d = data[enc.config["graph"]]
    mask = d.masks()
    args = d.args(mask,0,d.end)
    changed = d.h.clone()
    changed[mask,64:] = torch.randn_like(changed[mask,64:])*50
    before, att_before = net.encoder(*args)
    after, att_after = net.encoder(changed,*args[1:])
    assert len(before)==len(after)==max(1,depths[enc.arch])
    for a,b in zip(before+att_before, after+att_after, strict=True):
        assert torch.equal(a,b)
    for kind in range(3):
        i=mask & (d.t==kind)
        for a,b in zip(net.decode(before[-1][i],kind),net.decode(after[-1][i],kind),strict=True):
            assert torch.equal(a,b)
    results = enc.encode(d.h,d.t,args[3:],d.xy)
    assert results["context_embedding"].shape==(len(mask),32)
    combined = results["contextualized_entity_embedding"]
    assert combined.shape==(len(mask),128) and torch.equal(combined[:,:96],d.h)
    z = enc.encode(d.h,d.t,args[3:],d.xy,mask)
    assert not z["semantic_embedding"][mask].any()
    assert torch.equal(before[-1],z["context_embedding"])
    gpu = enc.to("cuda")
    difference = 0.
    for v in (args, d.args(torch.zeros_like(mask),0,d.end)):
        cpu_values = net.encoder(*v)[0]
        cuda_values = gpu(*(x.cuda() for x in v))[0]
        for a,b in zip(cpu_values,cuda_values,strict=True):
            torch.testing.assert_close(a,b.cpu(),rtol=1e-4,atol=3e-5)
            difference = max(difference,float((a-b.cpu()).abs().max()))
    return dict(name=name,state=tag,epoch=ep,gpu_error=difference,n=len(d.h),
                masked=int(mask.sum()),layers=len(before),leak=0,
                context=sum(p.numel() for p in enc.parameters()),
                decoder=sum(p.numel() for p in net.head.parameters()))


def check_loo(name,tag):
    enc=load_context_encoder(base/name/(tag+"_encoder.pt"))
    net=load_model(name,tag)
    records=[]
    for split, ix in (("training",0),("validation",13),("evaluation",1127)):
        d=Data(split,4,"cpu",True,ix,ix+1)
        v=encode_scene(enc,split,ix)
        assert torch.equal(v["entity_embedding"],v["contextualized_entity_embedding"][:,:96])
        assert torch.equal(v["representative_point"],d.xy)
        assert torch.equal(v["context_embedding"],net.encoder(*d.args(torch.zeros_like(d.t,dtype=torch.bool),0,1))[0][-1])
        targets=[np.linspace(0,len(d.h)-1,8,dtype=int)]
        targets.extend(np.flatnonzero(d.t.numpy()==t)[:2] for t in range(3))
        ids=np.unique(np.concatenate(targets))
        exact = Batch(split,d.a+ids,depths[enc.arch]).run(enc,"LOO")
        largest=0.
        for j,i in enumerate(ids):
            one=torch.zeros(len(d.h),dtype=torch.bool)
            one[i]=True
            full=torch.stack([z[i] for z in net.encoder(*d.args(one,0,1))[0]])
            torch.testing.assert_close(exact[:,j],full,atol=2e-5,rtol=2e-5)
            largest=max(largest,float((exact[:,j]-full).abs().max()))
        records.append(dict(name=name,state=tag,split=split,index=ix,anchors=len(ids),error=largest))
    return records


def replay():
    d=Data("validation",4,"cuda")
    net=load_model(reference,"e60","cuda")
    m=d.masks(0)
    stats=[]
    for u,v in d.batches():
        a,b=d.ptr[u],d.ptr[v]
        ids=[torch.where(m[a:b] & (d.t[a:b]==k))[0] for k in range(3)]
        if not sum(map(len,ids)):
            continue
        c=net.encoder(*d.args(m,u,v))[0][-1]
        _, stat=loss(net,c,ids,d.labels[a:b],d.lane[a:b])
        stats.append(stat)
    scores=summarize(torch.stack(stats).sum(0))
    scores.update(scenes=d.end,n=len(m),masked=int(m.sum()),ref=0.8721787060,
                  diff=abs(scores["loss"]-0.8721787060),peak_MiB=torch.cuda.max_memory_allocated()/2**20)
    print(scores)
    assert scores["scenes"]==1000 and scores["diff"]<=1e-4
    (out/"validation.json").write_text(json.dumps(scores,indent=2))


@torch.inference_mode()
def run(smoke):
    torch.set_num_threads(1)
    torch.cuda.set_per_process_memory_fraction(.65)
    torch.backends.cuda.matmul.allow_tf32=False
    runs=pd.read_csv(base/"runs.csv")
    assert runs.name.is_unique and len(runs)==32
    names=[reference] if smoke else runs.name
    data={g:Data("validation",g,"cpu",True,0,4) for g in [4,7]}
    lines=[]
    loo=[]
    common={}
    for name in names:
        if not smoke:
            best=check_epochs(name)
            assert abs(best-runs.set_index("name").loc[name,"val"])<1e-9
        for tag,ep in states(name).items():
            lines.append(compare(name,tag,ep,data))
            if name.startswith(("C5-3L_4_", "C4_4_")):
                loo.extend(check_loo(name,tag))
        # C0's 68-input and C1's 168-input projections have equal-sized bias
        # vectors but different fan-in, so they are not the same module.
        for label, module in load_model(name,"init").named_modules():
            params=dict(module.named_parameters(recurse=False))
            shapes=tuple((k,v.shape) for k,v in params.items())
            key=(config(name)["seed"],label,type(module),shapes)
            weights_equal(common.setdefault(key,params),params)
        print(name,"PASS")
    pd.DataFrame(lines).to_csv(out/"checkpoints.csv",index=False)
    pd.DataFrame(loo).to_csv(out/"loo.csv",index=False)
    if not smoke:
        replay()
    print("PASS",len(lines),"states",len(loo),"LOO groups")

if __name__=="__main__":
    run(sys.argv[1:]==["smoke"])
