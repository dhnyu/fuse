"""Audit the archived panels and native predictions on the Worker, without running a model."""
import os
from pathlib import Path

if os.getenv("FUSE_DEVICE")!="cpu" or os.uname().nodename.split(".")[0]=="songlab":
    raise SystemExit("Use the Worker CPU job")

import numpy as np
import pandas as pd
import torch
from inputs import array, mask
from links import base
from network import depths
from predict import artifacts, groups, init_freq, metrics, panel_file
from runtime import positions, states


def verify_scores(name, split, ep, target, filters, saved):
    data=artifacts(name)
    with np.load(data/f"{ep}-{split}-pred.npz") as z:
        assert z.files==["arr_0","arr_1","arr_2"]
        predictions=[z[k] for k in z.files]
    for p,ids,width in zip(predictions,target,[6,7,15],strict=True):
        assert p.shape==(len(ids),width) and np.isfinite(p).all()
        assert np.isin(p[:,2::3],[0,1]).all() and (p[:,1::3]>=0).all()
    recalculated=pd.DataFrame(metrics(split,target,predictions,filters))
    keys=["group","target"]
    recalculated=recalculated.set_index(keys).sort_index()
    worst=0.
    for state,epoch in states(name).items():
        if ep!=epoch:
            continue
        ref=saved[(saved.state==state)&(saved.ep==ep)].set_index(keys).sort_index()
        assert ref.index.is_unique and ref.index.equals(recalculated.index),(name,split,ep)
        left=ref[recalculated.columns].to_numpy(float)
        right=recalculated.to_numpy(float)
        np.testing.assert_allclose(left,right,rtol=1.e-6,atol=1.e-7,equal_nan=True,
                                   err_msg=f"{name} {split} {ep} {state}")
        worst=max(worst,float(np.nanmax(abs(left-right))))
    return len(recalculated),worst


def main():
    torch.set_num_threads(1)
    init_freq()
    runs=pd.read_csv(base/"runs.csv")
    out=Path(os.environ["FUSE_RESULT"])
    rows=[]
    for split in ("training","validation","evaluation"):
        n=len(positions(split))
        if split!="training":
            m=mask(split)
            t=array(split,"t")
            index=[np.flatnonzero(m & (t==k)) for k in range(3)]
            filters=groups(split)
        for name,arch in zip(runs.name,runs.arch,strict=True):
            if split!="training":
                saved=pd.read_csv(artifacts(name)/(split+"-scores.csv"),float_precision="round_trip")
            for ep in sorted(set(states(name).values())):
                a=np.load(panel_file(name,ep,split),mmap_mode="r")
                assert a.dtype==np.float32 and a.shape==(2,max(1,depths[arch]),n,32)
                assert all(np.isfinite(layer).all() for v in a for layer in v)
                rec=dict(name=name,split=split,epoch=ep,panel_objects=n,layers=a.shape[1],panel_bytes=a.nbytes)
                if split!="training":
                    count,err=verify_scores(name,split,ep,index,filters,saved)
                    rec.update(masked=sum(map(len,index)),native_rows=count,max_abs_error=err)
                rows.append(rec)
            print(split,name,"OK",flush=True)
    table=pd.DataFrame(rows)
    assert len(table)==216 and table.native_rows.notna().sum()==144
    table.to_csv(out/"saved_predictions.csv",index=False)
    print("PASS",len(table),"panels",int(table.native_rows.sum()),"native scores, max diff",table.max_abs_error.max())


if __name__=="__main__":
    main()
