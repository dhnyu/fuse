import time
from pathlib import Path
import os
import pandas as pd
from stage3 import *
from runtime import load_model,states
from batches import Data, key
from jobs import seeds
from inputs import array
from links import base

@torch.inference_mode()
def verify():
    rows=[]
    for f in sorted(base.glob('C*all/done')):
        name=f.parent.name
        assert all((f.parent/f'e{ep}.pt').is_file() for ep in range(61))
        h=pd.read_csv(f.parent/'history.csv')
        assert h.val_loss.argmin()==int(f.read_text()) and len(h)==61
        if not name.startswith('C5-3L_4_'):continue
        for tag,ep in states(name).items():
            enc=load_encoder(tag,name=name)
            net=load_model(name,'e'+str(ep))
            for split,j in [('training',0),('validation',13),('evaluation',1127)]:
                d=Data(split,4,'cpu',True,j,j+1)
                v=encode_scene(enc,split,j)
                assert torch.equal(v['entity_embedding'],v['contextualized_entity_embedding'][:,:96])
                assert torch.equal(v['representative_point'],d.xy)
                assert torch.equal(v['context_embedding'],net.encoder(d.h,d.typ,torch.zeros(len(d.h),dtype=torch.bool),d.i,d.j,d.r)[0][-1])
            print(name,tag,ep,'OK',flush=True)
        if '152973715' not in name:continue
        for tag in ['init','best']:
            enc=load_encoder(tag,name=name)
            net=load_model(name,tag)
            s='validation'
            for j in [0,1,2,3,4]:
                d=Data(s,4,'cpu',True,j,j+1)
                for mode in ['U','LOO']:
                    start=time.perf_counter()
                    out=encode_scene(enc,s,j,mode)
                    elapsed=time.perf_counter()-start
                    err=0.
                    for a in np.arange(0,len(d.h),max(1,len(d.h)//6)):
                        m=torch.zeros(len(d.h),dtype=torch.bool)
                        m[a]=mode=='LOO'
                        z=net.encoder(*d.args(m,0,1))[0][-1][a]
                        actual=out['context_embedding'][a]
                        torch.testing.assert_close(z,actual,rtol=2e-5,atol=2e-5)
                        err=max(err,float((z-actual).abs().max()))
                    rows.append(dict(name=name,state=tag,scene=j,n=len(d.h),mode=mode,seconds=elapsed,error=err))
    pd.DataFrame(rows).to_csv(Path(os.environ["FUSE_RESULT"])/'reloading.csv',index=False)
    for seed in seeds:
        common={}
        for a in ['C1a','C1b','C3','C4','C5-1L','C5','C5-3L']:
            for l in ([2,3] if a in ('C4','C5-3L') else [3]):
                for k,v in load_model(key(a,4,l,rs=seed),'init').state_dict().items():
                    assert torch.equal(common.setdefault((k,v.shape),v),v)
        print(seed,'init match')
if __name__=='__main__':verify()
