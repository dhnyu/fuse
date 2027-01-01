"""Replay saved intervention results on a small fixed panel without altering any cache."""
import os
from pathlib import Path

if os.environ.get("FUSE_DEVICE")!="cpu" or os.uname().nodename.split(".")[0]=="songlab":
    raise SystemExit("Run via a Worker CPU job")
import numpy as np
import pandas as pd
import torch
from isolated import angles, ties, Batch, sample, array
from links import base
from network import depths
from runtime import load_model, states
from tie_bank import graph


@torch.inference_mode()
def check(split):
    allq=sample(split).reshape(3,-1)
    # Positions in the original mask0 panel. Preserve the wraparound donor for CF.
    pos=[0,1,2,3,4,63,127,255,511]
    q=allq[:,pos].flatten()
    alt=np.roll(allq,1,axis=1)[:,pos].flatten()
    swap=torch.from_numpy(array(split,"h")[alt,64:])
    assert np.array_equal(array(split,"t")[q],np.repeat(np.arange(3),len(pos)))
    data={}
    selected=pd.read_csv(base/"runs.csv")
    rows=selected[selected.arch.isin(["C4","C5-3L"]) & selected.level.isin([2,3])]
    assert len(rows)==12
    for row in rows.itertuples():
        depth=depths[row.arch]
        for ep in sorted(set(states(row.name).values())):
            net=load_model(row.name,"e"+str(ep))
            frozen=pd.read_csv(base/"metrics"/f"{row.name}.{ep}.{split}.impact.csv.cases")
            modes=frozen["mode"].unique()
            assert "U" in modes and "LOO" in modes
            original=None
            for mode in ["U"]+sorted(set(modes)-{"U"}):
                key=(depth,mode if mode in ties else "U")
                if key not in data:
                    data[key]=Batch(split,q,depth,graph(split,key[1]))
                batch=data[key]
                z=batch.run(net.encoder,mode,swap)[-1]
                if mode=="U":
                    original=z
                if mode in angles+ties:
                    pred=batch.run(net.encoder,"M1",direction=mode)[-1]
                else:
                    pred=z
                first=torch.cat([net.decode(v,k)[0].argmax(1) for k,v in enumerate(pred.chunk(3))])
                ref=frozen[frozen["mode"]==mode].set_index("id").loc[q]
                assert len(ref)==len(q) and np.array_equal(first.numpy(),ref["first"]), (row.name,ep,mode)
                cos=torch.nn.functional.cosine_similarity(z,original).numpy()
                np.testing.assert_allclose(cos,ref.cos,rtol=2e-5,atol=2e-5)
                yield dict(split=split,name=row.name,epoch=ep,mode=mode,
                           n=len(q),first_match=int((ref["first"]==first.numpy()).sum()),
                           max_cos_error=np.max(np.abs(cos-ref.cos.to_numpy())))
        print(split,row.name,"OK",flush=True)


if __name__=="__main__":
    torch.set_num_threads(1)
    report=pd.DataFrame([r for split in ["validation","evaluation"] for r in check(split)])
    assert set(report["mode"])==set(["U","LOO","CF","Z","M1","M2","M3"]+angles+ties)
    assert report.name.nunique()==12 and report.n.sum()==report.first_match.sum()
    report.to_csv(Path(os.environ["FUSE_RESULT"])/"intervention_check.csv",index=False)
    print("PASS",report.n.sum(),"paired anchor tests, maximum absolute cosine difference",report.max_cos_error.max())
