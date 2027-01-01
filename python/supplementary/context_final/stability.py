from isolated import *
from tie_bank import graph
import pandas as pd

def stats(s):
    t=array(s,'t')
    ptr=array(s,'ptr')
    out=[]
    n=len(t)
    for mode in ['T0',*ties]:
        left=original(s)
        right=graph(s,mode)
        for j in range(0,len(ptr)-1,40):
            lo,hi=ptr[j],ptr[min(len(ptr)-1,j+40)]
            def ids(edges):
                i,u=edges[:2]
                a,b=i.searchsorted(np.array([lo,hi],dtype=i.dtype))
                return (i[a:b].astype('i8')-lo)*n+u[a:b]
            x,y=ids(left),ids(right)
            same=np.intersect1d(x,y,assume_unique=True)
            common=np.bincount(same//n,minlength=hi-lo)
            new=np.bincount(y//n,minlength=hi-lo)
            total=new+np.bincount(x//n,minlength=hi-lo)-common
            jac=np.where(total>0,common/total.clip(1),1.)
            for k,l in enumerate('BRP'):
                ok=t[lo:hi]==k
                out.append([s,mode,l,ok.sum(),(jac[ok]<1).sum(),jac[ok].sum(),new[ok].sum()])
    return out
if __name__=='__main__':
    from multiprocessing import Pool
    with Pool(3) as p:data=sum(p.map(stats,splits),[])
    df=pd.DataFrame(data,columns=['split','tie','kind','n','changed','similarity','edges']).groupby(['split','tie','kind']).sum().reset_index()
    df['rate']=df.changed/df.n
    df['jaccard']=df.similarity/df.n
    df['bytes']=df.edges*13
    df.to_csv(base/'stability.csv',index=False)
