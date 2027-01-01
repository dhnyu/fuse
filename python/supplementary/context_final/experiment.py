"""Common anchor interventions. Changes to coordinates are restricted to relation columns."""
import sys,time,json
import numpy as np
import torch
from isolated import *
from tie_bank import graph,file
from batches import key,config
from runtime import states
from jobs import seeds
from network import depths

def shared(s,q,dep,edges,device='cpu'):
    x,y,b,d=edges
    nodes=np.unique(q)
    for _ in range(dep):
        _,ix=ranges(x.searchsorted(nodes.astype(x.dtype)),x.searchsorted(nodes.astype(x.dtype),'right'))
        nodes=np.union1d(nodes,y[ix])
    def tens(a):return torch.from_numpy(a).to(device)
    i,j=[tens(nodes.searchsorted(a[ix])) for a in (x,y)]
    t=torch.nn.functional.one_hot(tens(array(s,'t')[nodes]).long(),3).float()
    r=relation(i,j,tens(b[ix]),tens(d[ix]),tens(array(s,'xy')[nodes]),t)
    return nodes,tens(nodes.searchsorted(q)),tens(array(s,'h')[nodes]),t,i,j,r,ix

@torch.inference_mode()
def infer(s,q,enc,mode,masking=False,level=-1):
    if mode in ('LOO','Z'):
        return Batch(s,q,max(1,depths[enc.arch])).run(enc,mode)[level].numpy()
    nodes,a,h,t,i,j,r,ix=shared(s,q,max(1,depths[enc.arch]),graph(s,mode))
    m=torch.zeros(len(h),dtype=torch.bool)
    if masking:
        m=torch.from_numpy(masks(s)['M1'][nodes])
        m[a]=True
    return enc(h,t,m,i,j,change(r,mode,ix))[0][level][a].numpy()

def path(name,ep,s,tag):
    return base/'metrics'/f'{name}.{ep}.{s}.{tag}.npz'

@torch.inference_mode()
def simulate(name,ep,s,tag):
    dest=path(name,ep,s,tag)
    if dest.exists():return
    net=load_model(name,'e'+str(ep))
    enc=net.encoder
    q=sample(s)
    seq={'self':['U','LOO','Z','CF','M1','M2','M3'],'dir':angles,'tie':ties}[tag]
    res={}
    if tag=='self':
        swap=torch.from_numpy(array(s,'h')[np.roll(q.reshape(3,-1),1,axis=1).flatten(),64:])
    for mode in seq:
        t0=time.perf_counter()
        vals=[]
        for a in range(0,len(q),128):
            part=q[a:a+128]
            if tag=='self':
                v=Batch(s,part,depths[enc.arch])
                out=v.run(enc,mode,swap[a:a+len(part)])[-1].numpy()
            else:
                nodes,roots,h,t,i,j,r,ix=shared(s,part,depths[enc.arch],graph(s,mode))
                r=change(r,mode,ix)
                m=torch.from_numpy(masks(s)['M1'][nodes])
                out=np.stack([enc(h,t,ms,i,j,r)[0][-1][roots].numpy() for ms in (torch.zeros_like(m),m)],1)
            vals.append(out)
        res[mode]=np.concatenate(vals)
        res['seconds_'+mode]=time.perf_counter()-t0
        print(name,ep,s,mode,round(res['seconds_'+mode],2),flush=True)
    if config(name)['level']==2 and tag=='dir':
        for mode in angles:np.testing.assert_array_equal(res['X'],res[mode])
    np.savez(dest,q=q,**res)

if __name__=='__main__':
    simulate(sys.argv[1],int(sys.argv[2]),*sys.argv[3:])
