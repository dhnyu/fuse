"""Post-hoc targets. Empty neighborhoods get a separate bin, no fabricated classes."""
import sys
from isolated import *
from search_context import labels
from links import frame
from tie_bank import graph
from scipy.sparse import csr_matrix
from batches import widths

def hist(n,row,cat,w,valid=None):
    if valid is not None:row,cat=row[valid],cat[valid]
    c=np.bincount(row,minlength=n)
    v=csr_matrix((1/c[row],(row,cat)),shape=(n,w+1),dtype='f4')
    return v+csr_matrix(((c==0).astype('f4'),(np.arange(n),np.full(n,w))),shape=v.shape)

def prepare(s):
    q=sample(s)
    t=array(s,'t')
    y=array(s,'y')
    loc=array(s,'xy')
    n=len(q)
    ids=labels(s)
    centers=frame[['center_x','center_y']].values[array(s,'ptr').searchsorted(q,'right')-1+offset[s]]
    out=dict(q=q,h=array(s,'h')[q],t=t[q],code=ids[q],center=centers,y=y[q])
    for g in ('4','7'):
        x,j,f,d=original(s,g)
        row,e=ranges(x.searchsorted(q),x.searchsorted(q,'right'))
        v=j[e]
        dx,dy=(loc[v]-loc[q[row]]).T
        angle=np.where((dx==0)&(dy==0),8,np.floor((np.arctan2(dy,dx)+np.pi)*4/np.pi).astype(int)%8)
        for k,cat,w in [('type',t[v],3),('distance',np.searchsorted([0,5,10,25,50],d[e]),6),('direction',angle,9),('topology',f[e],32),('sem',ids[v]+1,int(ids.max()+2))]:
            z=hist(n,row,cat,w)
            if k=='sem':
                from scipy.sparse import save_npz
                save_npz(base/(s+g+'semantic.npz'),z)
            else:out[g+k]=z.toarray()
        if g=='4':
            for kind,key in enumerate(['building','road','poi']):
                l=2 if kind==2 else 0
                col=y[v,l]
                out[g+key]=hist(n,row,col,widths[kind][l],(col>=0)&(t[v]==kind)).toarray()
            for m in ties:
                a,b,*_=graph(s,m)
                r,p=ranges(a.searchsorted(q),a.searchsorted(q,'right'))
                intersect=np.intersect1d(row*len(t)+v,r*len(t)+b[p])
                common=np.bincount(intersect//len(t),minlength=n)
                total=np.bincount(row,minlength=n)+np.bincount(r,minlength=n)-common
                out[m]=np.where(total>0,common/np.maximum(total,1),1.)
    np.savez(base/(s+'.panel.npz'),**out)
if __name__=='__main__':
    for s in splits:prepare(s)
