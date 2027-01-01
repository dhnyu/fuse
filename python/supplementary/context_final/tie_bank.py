"""External CSR-equivalent arrays for fixed-order comparisons and live queries."""
import sys,time
import numpy as np
import pandas as pd
from multiprocessing import Pool
from functools import lru_cache
from isolated import ties,splits,alternate,base,offset,array,original
def file(s,mode):
    return base/'ties'/(s+mode)
@lru_cache(maxsize=18)
def graph(s,mode):
    if mode not in ties:return original(s)
    return tuple(np.memmap(str(file(s,mode))+k,mode='r',dtype=dt) for k,dt in zip('xybd',['i4','i4','u1','f4']))
def save(pair):
    s,mode=pair
    path=file(s,mode)
    if path.exists():return
    start=time.monotonic()
    f=[open(str(path)+k,'wb') for k in 'xybd']
    p=array(s,'ptr')
    out=[]
    for num,a in enumerate(p[:-1]):
        j=num+offset[s]
        while not (base/'ties'/f'{j}.npz').exists():time.sleep(3)
        i,v,b,d=alternate(j,mode)
        for h,arr in zip(f,(i.astype('i4')+a.item(),v.astype('i4')+a.item(),b,d)):arr.tofile(h)
        out.append([num,len(i),13*len(i)])
    for h in f:h.close()
    x,y,b,d=graph(s,mode)
    assert len(x)==len(y)==len(b)==len(d)==sum(t[1] for t in out)
    assert x.max()<p[-1] and y.max()<p[-1] and (b>0).all()
    pd.DataFrame(out,columns=['scene','edges','bytes']).to_csv(path,index=False)
    print(s,mode,len(x),time.monotonic()-start,flush=True)
if __name__=='__main__':
    with Pool(6) as p:list(p.imap_unordered(save,[(s,m) for s in splits for m in ties]))
