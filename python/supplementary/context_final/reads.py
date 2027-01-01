import sys
import pandas as pd
import numpy as np
import torch
from isolated import splits,base
from experiment import path
from predict import panel_file
from runtime import positions,states
from probes import small
from readout import ridge

def read(name):
    data=[dict(np.load(base/(s+'.panel.npz'))) for s in splits]
    def join(k):return torch.from_numpy(np.concatenate([v[k] for v in data]))
    n,b,e=[len(a['q']) for a in data]
    t=join('t')
    h=join('h')
    y=join('y')
    tasks={k:join('4'+k) for k in ['type','distance','direction','topology','building','road','poi']}
    targets={}
    for k,title in enumerate(['use','grade','path']):
        labels=join('code').long() if k==2 else y[:,0].long()
        good=(t==k)&(labels>=0)
        vocab=torch.unique(labels[:n][good[:n]])
        ids=torch.searchsorted(vocab,labels)
        known=(ids<len(vocab))&(vocab[ids.clamp_max(len(vocab)-1)]==labels)
        targets[title]=(torch.nn.functional.one_hot(ids.clamp_max(len(vocab)-1),len(vocab)).float(),good,known)
    rows=[]
    idx=[]
    for s,v in zip(splits,data):
        p=positions(s)
        order=p.argsort()
        ix=order[p[order].searchsorted(v['q'])]
        assert np.array_equal(p[ix],v['q'])
        idx.append(ix)
    for ep in sorted(set(states(name).values())):
        u=torch.from_numpy(np.concatenate([np.load(panel_file(name,ep,s),mmap_mode='r')[0,-1,i] for s,i in zip(splits,idx)]))
        views=dict(U=u,combined=torch.cat([h,u],1))
        if ep==0 and name.startswith('C0'):views['entity']=h
        if path(name,ep,splits[0],'self').exists():
            vals=[dict(np.load(path(name,ep,s,'self'))) for s in splits]
            torch.testing.assert_close(u,torch.from_numpy(np.concatenate([v['U'] for v in vals])),atol=2e-4,rtol=1e-4)
            for k in ['LOO','Z','CF','M1','M2','M3']:
                views[k]=torch.from_numpy(np.concatenate([v[k] for v in vals]))
            views['combinedLOO']=torch.cat([h,views['LOO']],1)
        for stage,x in views.items():
            for method in ['linear','mlp']:
                for title in [*tasks,*targets]:
                    cat=title in targets
                    if cat:
                        target,ok,known=targets[title]
                        fit=ok&known
                    else:
                        target=tasks[title]
                        fit=ok=torch.ones(len(h),dtype=torch.bool)
                    p,choice=ridge(x,target,fit,n,b) if method=='linear' else small(x,target,fit,n,b,cat,'cpu')
                    loss=((p.argmax(1)==target[n:].argmax(1))&known[n:]).float() if cat else (p-target[n:]).square().sum(1)
                    for s,start,end in [('validation',0,b),('evaluation',b,b+e)]:
                        for k in [-1,0,1,2]:
                            take=ok[n+start:n+end]
                            if k>=0:take=take&(t[n+start:n+end]==k)
                            if take.any():
                                rows.append(dict(name=name,ep=ep,stage=stage,method=method,target=title,metric='accuracy' if cat else 'SSE',choice=choice,split=s,kind='BRPA'[k],n=int(take.sum()),value=float(loss[start:end][take].mean())))
            print(name,ep,stage,flush=True)
    pd.DataFrame(rows).to_csv(base/'metrics'/(name+'.reads.csv'),index=False)
if __name__=='__main__':read(sys.argv[1])
