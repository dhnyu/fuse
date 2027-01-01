"""Check that the FM gallery and per-scene Inspector input use the same observation order."""
import os
from pathlib import Path

if os.getenv("FUSE_DEVICE")!="cpu" or os.uname().nodename.split(".")[0]=="songlab":
    raise SystemExit("Run as a Worker CPU job")

import torch
import numpy as np
import pandas as pd
from data import kinds,frame,ip,raw,load
from inputs import array
from panel import indices,legacy,path
from reference import network,forward,subset

out=Path(os.environ["FUSE_RESULT"])
split="evaluation"
ptr=array(split,"ptr")
scenes=frame(split).scene_id.tolist()


def check(start):
    end=min(len(scenes),start+32)
    x,g=load(ip/f"eval/{start:05d}.pt")
    assert x["scene_ids"]==scenes[start:end]
    e=x["entities"]
    sid=x["entity_scene_index"].numpy()
    a,b=ptr[start],ptr[end]
    assert np.array_equal(sid,np.repeat(np.arange(end-start),np.diff(ptr[start:end+1])))
    assert np.array_equal(e["local_entity_id"].numpy(),np.arange(a,b)-ptr[start+sid])
    assert [tuple(v.shape) for v in g]==[(b-a,128),(b-a,256)]
    assert all(torch.isfinite(v).all() for v in g)
    for k,title in kinds.items():
        rows=e[title+"_row_index"]
        where=array(split,k)
        l,r=where.searchsorted([a,b])
        assert np.array_equal(rows.numpy(),where[l:r]-a),(k,start)
        assert torch.equal(e["relative_position_m"][rows],features[k]["xy"][l:r]),(k,start)
    return dict(start=start,last=end-1,scenes=end-start,entities=int(b-a),edges=x["edges"]["edge_index"].shape[1])


@torch.inference_mode()
def compare(j):
    start=j//32*32
    x,g=load(ip/f"eval/{start:05d}.pt")
    x,g=subset(x,g,torch.arange(len(x["scene_ids"]))==j-start)
    assert x["scene_ids"]==[scenes[j]]
    for model in legacy:
        values=forward(network(model),x,g)
        for k in kinds:
            ix=indices(split,k)["ix"]
            pos=np.flatnonzero(features[k]["scene"][ix].numpy()==j)
            if not len(pos):
                continue
            local=features[k]["local"][ix[pos]].long()
            for stage,stored in load(path(model,split,k)).items():
                left=stored[pos].float()
                right=values[stage][local].float()
                assert left.shape==right.shape and left.isfinite().all() and right.isfinite().all()
                valid=(left.norm(dim=1)>0)&(right.norm(dim=1)>0)
                cosine=torch.nn.functional.cosine_similarity(left.double(),right.double())
                yield dict(scene=j,model=model,kind=k,stage=stage,n=len(pos),
                           valid=int(valid.sum()),minimum_cos=float(cosine[valid].min()) if valid.any() else None,
                           max_abs=float((left-right).abs().max()))


if __name__=="__main__":
    torch.set_num_threads(1)
    features={k:raw(split,k) for k in kinds}
    assert len(scenes)==9000
    blocks=pd.DataFrame([check(start) for start in range(0,len(scenes),32)])
    assert blocks.entities.sum()==ptr[-1] and blocks.scenes.sum()==len(scenes)
    blocks.to_csv(out/"fm_blocks.csv",index=False)
    matches=pd.DataFrame(compare(1127))
    assert set(matches.model)==set(legacy) and set(matches.kind)==set(kinds)
    matches.to_csv(out/"fm_gallery.csv",index=False)
    print("PASS FM blocks",len(blocks),"scenes",blocks.scenes.sum(),"objects",blocks.entities.sum(),
          "gallery checks",len(matches),"min cosine",matches.minimum_cos.min(),"max delta",matches.max_abs.max())
