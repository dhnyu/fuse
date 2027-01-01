"""Paired diagnostics on fixed targets, same candidate identities under intervention."""
from experiment import *
from search_context import unit
from scipy.sparse import load_npz
import pandas as pd

def cos(a,b):return (unit(a)*unit(b)).sum(1).clip(-1,1)
def overlap(a,b,k):
    common=((a[:,:k,None]==b[:,None,:k])&(a[:,:k,None]>=0)).any(2).sum(1)
    return common/np.maximum((a[:,:k]>=0).sum(1),1)
def ranking(x,allow):
    v=unit(x.astype(float))
    score=np.round(v[:len(allow)]@v.T,7)
    score[~allow]=-np.inf
    # Stable ordering at the last accepted tie.
    cut=np.partition(score,-20,axis=1)[:,-20]
    rows,cols=np.where(score>=cut[:,None])
    keep=np.isfinite(score[rows,cols])
    rows,cols=rows[keep],cols[keep]
    order=np.lexsort((-score[rows,cols],rows))
    rows,cols=rows[order],cols[order]
    rank=np.arange(len(rows))-np.searchsorted(rows,rows)
    out=np.full((len(allow),20),-1)
    good=rank<20
    out[rows[good],rank[good]]=cols[good]
    return out

def score(name,ep,s):
    dest=base/'metrics'/f'{name}.{ep}.{s}.impact.csv'
    if dest.exists():return
    net=load_model(name,'e'+str(ep))
    meta=dict(np.load(base/(s+'.panel.npz')))
    hist={k:load_npz(base/(s+k+'semantic.npz')) for k in '47'}
    data=dict(np.load(path(name,ep,s,'self')))
    for tag in ['dir','tie']:
        if path(name,ep,s,tag).exists():data.update(dict(np.load(path(name,ep,s,tag))))
    modes=[k for k in data if not k.startswith('seconds') and k!='q']
    assert np.array_equal(data['q'],meta['q'])
    n=len(data['q'])//3
    out=[];ranks=[];cases=[]
    for kind,letter in enumerate('BRP'):
        idx=np.arange(n)+kind*n
        h=meta['h'][idx]
        y=meta['y'][idx]
        code=meta['code'][idx]
        xy=meta['center'][idx]
        a=np.arange(512)
        far=np.square(xy[a,None]-xy).sum(2)>=4e6
        known=(code[a,None]>=0)&(code>=0)
        policies={'within':far,'same':far&known&(code[a,None]==code),'other':far&known&(code[a,None]!=code)}
        def predict(c):
            logits=net.decode(torch.from_numpy(c),kind)
            cols=len(logits) if kind==2 else 1
            pred=np.stack([z.argmax(1).numpy() for z in logits[:cols]],1)
            ok=y[:,:cols]>=0
            return np.where(ok.any(1),((pred==y[:,:cols])|~ok).all(1),np.nan),pred[:,0]
        ref={}
        for m in modes:
            c=data[m][idx]
            sc=c if c.ndim==2 else c[:,1]
            if c.ndim==3:c=c[:,0]
            hit,guess=predict(sc)
            ref[m]=(c,hit,guess)
        cache={}
        for m,(c,hit,guess) in ref.items():
            comp=['U']
            if m in ('Z','M1'):comp+=['LOO']
            if m in ('M2','M3'):comp+=['M1']
            subgroups={'all':np.ones(n,bool)}
            jac=meta[m][idx] if m in ties else np.ones(n)
            if m in ties:subgroups['changed']=jac<1
            for control in comp:
                x,_,_=ref[control]
                _,ph,pg=ref['M1' if m in ties+angles else control]
                diff=c-x
                for group,ok in subgroups.items():
                    if not ok.any():continue
                    out.append(dict(name=name,ep=ep,split=s,kind=letter,mode=m,reference=control,group=group,n=ok.sum(),jaccard=jac[ok].mean(),cos=cos(c,x)[ok].mean(),l2=np.linalg.norm(diff[ok],axis=1).mean(),combined=cos(np.c_[h,c],np.c_[h,x])[ok].mean(),acc=np.nanmean(hit[ok]),delta_acc=np.nanmean(hit[ok]-ph[ok]),flip=(guess[ok]!=pg[ok]).mean(),seconds=data['seconds_'+m].item(),**{'d'+str(j):v for j,v in enumerate(abs(diff[ok]).mean(0))}))
            views={'context':c}
            if m in ['U','LOO']:views.update(combined=np.c_[h,c],normalized=np.c_[unit(h[:,:64]),unit(h[:,64:]),unit(c)])
            if m=='U':views['entity']=h
            for stage,v in views.items():
                for pol,allow in policies.items():
                    if pol=='other' and m not in ['U','LOO']:continue
                    nn=ranking(v,allow)
                    cache[m,stage,pol]=nn
                    keep=nn>=0
                    vals={}
                    for g in '47':
                        tv=abs(hist[g][idx[a].repeat(20)]-hist[g][idx[nn.ravel()]]).sum(axis=1)
                        vals['sem'+g]=np.asarray(tv).reshape(nn.shape)*.5
                        dirs=meta[g+'direction'][idx]
                        vals['dir'+g]=abs(dirs[a,None]-dirs[nn]).sum(2)*.5
                    for control in comp:
                        for top in [1,5,10,20]:
                            ov=overlap(nn,cache[control,stage,pol],top)
                            for group,ok in subgroups.items():
                                sel=ok[a]&keep[:,0]
                                if not sel.any():continue
                                use=keep[:,:top]&sel[:,None]
                                ranks.append(dict(name=name,ep=ep,split=s,kind=letter,mode=m,reference=control,stage=stage,policy=pol,group=group,top=top,queries=sel.sum(),overlap=ov[sel].mean(),**{k:z[:,:top][use].mean() for k,z in vals.items()}))
                            if top==10 and pol=='within' and stage=='context' and control=='U':
                                cases.append(pd.DataFrame(dict(id=meta['q'][idx[a]],kind=letter,mode=m,cos=cos(c,x if len(comp)==1 else ref['U'][0])[a],overlap=ov,correct=hit[a],first=guess[a],neighbors=list(nn[:,:10]))))
    pd.concat(cases).to_csv(str(dest)+'.cases',index=False)
    pd.DataFrame(ranks).to_csv(str(dest)+'.rank',index=False)
    pd.DataFrame(out).to_csv(dest,index=False)
if __name__=='__main__':score(sys.argv[1],int(sys.argv[2]),sys.argv[3])
