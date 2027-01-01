"""Build the dependency closure separately for each intervention target."""
from functools import lru_cache
import numpy as np
import torch
from inputs import array,mask
from batches import relation, Data
from runtime import panels,groupmask,load_model
from links import base,offset
from boundary import alternate

splits=['training','validation','evaluation']
angles=['X','Y','90','180','random','zeroD']
ties=['T1','T2','T3','T4','T5','Tall']

@lru_cache
def sample(s):
    m=mask(s)
    n=768 if s=='validation' else 2048
    return np.concatenate([i[m[i]][:n] for i in panels(s)]).astype('i8')

def change(r,mode,edge_id=None):
    if mode not in angles:return r
    z=r.clone()
    x,y=r[:,6],r[:,7]
    if mode=='X':z[:,6]=-x
    if mode=='Y':z[:,7]=-y
    if mode=='90':z[:,6],z[:,7]=-y,x
    if mode=='180':z[:,6:8]*=-1
    if mode=='zeroD':z[:,6:8]=0
    if mode=='random':
        # One deterministic angle per original directed edge, even in overlapping copies.
        u=np.asarray(edge_id,dtype='uint64')+np.uint64(4577)
        u=(u^(u>>30))*np.uint64(0xbf58476d1ce4e5b9)
        u=(u^(u>>27))*np.uint64(0x94d049bb133111eb)
        a=torch.tensor((u^(u>>31)).astype(float)*(2*np.pi/2**64),dtype=x.dtype,device=x.device)
        z[:,6]=a.cos()*x-a.sin()*y
        z[:,7]=a.sin()*x+a.cos()*y
    return z

def ranges(a,b):
    c=b-a
    ix=np.repeat(np.arange(len(a)),c)
    return ix,np.arange(len(ix))+(a-c.cumsum()+c)[ix]

@lru_cache(maxsize=6)
def original(s,g='4'):
    return tuple(array(s,g+k) for k in ['x','y','bit','d'])

def closure(s,q,depth=3,graph=None):
    x,y,b,d=original(s) if graph is None else graph
    n=len(array(s,'t'))
    root=q+np.arange(len(q))*n
    nodes=root
    for _ in range(depth):
        a=nodes%n
        a=a.astype(x.dtype)
        row,ix=ranges(x.searchsorted(a),x.searchsorted(a,'right'))
        src=nodes[row]
        dst=src-a[row]+y[ix]
        nodes=np.union1d(nodes,dst)
    return nodes%n,nodes.searchsorted(root),nodes.searchsorted(src),nodes.searchsorted(dst),b[ix],d[ix],ix

@lru_cache(maxsize=3)
def masks(s):
    m=mask(s)
    return {k:groupmask(s,k,m) for k in ['M1','M2','M3']}

class Batch:
    def __init__(self,s,q,dep=3,graph=None,device='cpu'):
        nodes,roots,i,j,b,d,self.ids=closure(s,q,dep,graph)
        def tensor(a):return torch.from_numpy(a).to(device)
        self.nodes=nodes
        self.s=s
        self.a=tensor(roots)
        self.h=tensor(array(s,'h')[nodes])
        self.t=torch.nn.functional.one_hot(tensor(array(s,'t')[nodes]).long(),3).float()
        self.i,self.j=tensor(i),tensor(j)
        self.r=relation(self.i,self.j,tensor(b),tensor(d),tensor(array(s,'xy')[nodes]),self.t)
    def run(self,encoder,mode='U',swap=None,direction=None):
        h=self.h
        m=torch.zeros(len(h),dtype=torch.bool,device=h.device)
        if mode=='LOO':m[self.a]=True
        if mode in ('Z','CF'):
            h=h.clone()
            h[self.a,64:]=0 if mode=='Z' else swap
        if mode in ('M1','M2','M3'):
            m=torch.from_numpy(masks(self.s)[mode][self.nodes]).to(h.device)
        return torch.stack([z[self.a] for z in encoder(h,self.t,m,self.i,self.j,change(self.r,direction or mode,self.ids))[0]])

@torch.inference_mode()
def verify():
    s='validation'
    net=load_model('C5-3L_4_3_1_152973715_all')
    q=sample(s).reshape(3,-1)[:,:12].flatten()
    batch=Batch(s,q)
    errors=[]
    for mode in ['U','LOO','Z','M1','M2','M3']:
        out=batch.run(net.encoder,mode)
        for l,id in enumerate(q):
            j=array(s,'ptr').searchsorted(id,'right')-1
            d=Data(s,4,'cpu',True,j,j+1)
            a=id-d.a
            m=torch.zeros(len(d.h),dtype=torch.bool)
            if mode=='LOO':m[a]=True
            if mode=='Z':
                d.h=d.h.clone()
                d.h[a,64:]=0
            if mode.startswith('M'):m=torch.from_numpy(masks(s)[mode][d.a:d.b])
            z=torch.stack([x[a] for x in net.encoder(*d.args(m,0,1))[0]])
            torch.testing.assert_close(z,out[:,l],rtol=2e-5,atol=2e-5)
            errors.append(float((z-out[:,l]).abs().max()))
        print(mode,len(q),max(errors))
if __name__=='__main__':verify()
