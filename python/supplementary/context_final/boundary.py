"""Keep only candidate lists at a tied 8/9 cutoff. Edges are receiver first."""
import pickle,sys,os
import numpy as np
import pandas as pd
from multiprocessing import Pool
from links import scene,base,frame,settings
from inputs import edge
from graph import rank

def audit(num):
    s=scene(num)
    i,j,b,d=edge(num)[4]
    a=s.graph(*settings[4])
    a.sort_indices()
    assert all(np.array_equal(u,v) for u,v in zip((i,j,b),(*a.nonzero(),a.data)))
    x,y=s.i,s.j
    q=np.rint(s.d/1e-9)
    cut=np.full(s.n,-1.)
    m=(s.rank==8)&(s.d<=50)
    cut[x[m]]=q[m]
    cross=(s.rank==9)&(q==cut[x])&(s.d<=50)
    tie=np.zeros(s.n,bool)
    tie[x[cross]]=True
    use=tie[x]&(q==cut[x])&(s.d<=50)
    u,v=x[use],y[use]
    slots=9-s.rank[use]+rank(u,s.n)-1
    np.savez_compressed(base/'ties'/str(num),i=u.astype('i2'),j=v.astype('i2'),d=s.d[use].astype('f4'),slots=slots.astype('i2'))
    if num>=2421:return []
    extra=s.rank[use]>8
    top=np.asarray(s.top[u,v]).reshape(-1) if len(u) else np.zeros(0)
    dup=np.zeros(s.n,bool)
    p=s.t==1
    _,inv,n=np.unique(s.xy[p],axis=0,return_inverse=True,return_counts=True)
    dup[p]=n[inv]>1
    rows=[]
    for k,t in enumerate('BPR'):
        f=s.t==k
        e=f[i]
        rows.append(dict(num=num,kind=t,n=f.sum(),duplicate=(dup&f).sum(),inside=((s.host>=0)&f).sum(),shared_host=((s.host>=0)&f&(np.bincount(s.host[s.host>=0],minlength=s.n)[s.host]>1)).sum(),ties=tie[f].sum(),eligible=f[x[(s.rank==9)&(s.d<=50)]].sum(),excluded=(extra&f[u]).sum(),added=(extra&f[u]&(top==0)).sum(),edges=e.sum(),zero=(e&(d==0)).sum()))
    return rows

def alternate(num,mode):
    i,j,b,d=edge(num)[4]
    if mode=='T0':return i,j,b,d
    with np.load(base/'ties'/f'{num}.npz') as z:
        u,v,ds,slots=[z[k] for k in ('i','j','d','slots')]
    if not len(u):return i,j,b,d
    n=int(max(i.max(),j.max(),v.max()))+1
    old=rank(u,n)<=slots
    code=i.astype('i8')*n+j
    pos=code.searchsorted(u[old].astype('i8')*n+v[old])
    assert (b[pos]&1).all()
    b[pos]-=1
    take=np.arange(len(u))
    if mode!='Tall':
        p=np.random.default_rng(num*1000+int(mode[1:])).permutation(n)
        take=np.lexsort((p[v],u))
        take=take[rank(u[take],n)<=slots[take]]
    code=np.r_[code,u[take].astype('i8')*n+v[take]]
    codes,loc,inv=np.unique(code,return_index=True,return_inverse=True)
    bits=np.zeros(len(codes),'u1')
    np.bitwise_or.at(bits,inv,np.r_[b,np.ones(len(take),'u1')])
    ok=bits>0
    return (codes[ok]//n).astype('i2'),(codes[ok]%n).astype('i2'),bits[ok],np.r_[d,ds[take]][loc[ok]]

if __name__=='__main__':
    with Pool(int(sys.argv[1])) as pool:
        rows=sum(list(pool.imap(audit,range(2421),chunksize=4)),[])
        df=pd.DataFrame(rows)
        df['region']=pd.read_csv(os.environ['REL']+'/region.csv').set_index('id').type.loc[df.num].values
        df.to_csv(base/'tie_audit.csv',index=False)
        print(df.groupby('kind').sum(numeric_only=True).to_string(),flush=True)
        list(pool.imap_unordered(audit,range(2421,len(frame)),chunksize=4))
