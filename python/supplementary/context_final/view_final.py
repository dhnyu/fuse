"""Additional comparisons inside the existing Context tab."""
import copy,json
from functools import lru_cache
import numpy as np
import torch
from batches import config,relation
from context_view import (data,epoch,model,lookup,mapdata,where,vector,order,resolve,
                          predict_one,probe,decode,group,live,encode,ids,key,states)
from isolated import angles,ties,change,array,base,offset
from experiment import infer,depths
from tie_bank import graph

@lru_cache(30)
def variant(s,j,g,pre,mode):
    d=copy.copy(data(s,j,g,pre))
    if mode in ties:
        x,y,b,dist=graph(s,mode)
        lo,hi=x.searchsorted(np.array([d.a,d.b],dtype=x.dtype))
        d.i=torch.tensor(x[lo:hi].astype('i8')-d.a)
        d.j=torch.tensor(y[lo:hi].astype('i8')-d.a)
        d.r=relation(d.i,d.j,torch.tensor(b[lo:hi]),torch.tensor(dist[lo:hi]),d.xy,d.typ)
        d.eptr=np.array([0,len(d.i)])
    if mode in angles:
        start=array(s,str(g)+'ptr')[j]
        d.r=change(d.r,mode,start+np.arange(len(d.i)))
    return d

@lru_cache(96)
def vectors(s,name,ep,stage,mode,subset):
    cfg=config(name)
    enc=model(name,ep).encoder
    layer=int(stage[1:])-1 if stage.startswith('l') else -1
    if layer>=depths[cfg['arch']]:raise ValueError('저장 모델에 해당 층이 없습니다.')
    if mode in ties+angles+['LOO','Z']:
        if cfg['graph']!=4 or not cfg['pre']:raise ValueError('이 진단은 G4 및 학습 E8에서만 지원합니다.')
        if mode in angles and (cfg['level']!=3 or cfg['arch'].startswith(('C0','C1'))):raise ValueError('변위가 있는 R3 구조를 선택하세요.')
        return np.concatenate([infer(s,np.array(subset[a:a+128]),enc,mode,level=layer) for a in range(0,len(subset),128)])
    if mode not in ('U','M1'):raise ValueError('추론 모드를 확인하세요.')
    if mode=='M1':
        if cfg['graph']!=4 or not cfg['pre']:raise ValueError('G4 학습 E8에서만 지원됩니다.')
        return infer(s,np.array(subset),enc,'U',True,layer)
    return live(s,name,ep,False,subset)[layer]

def compare(p):
    s=p['split']
    q=resolve(s,p)
    j,a=where(s,q)
    code,mask,pool=lookup(s)
    t=array(s,'t')
    k='BRP'[t[q]]
    xy=array(s,'xy')
    spec=json.loads(p['panels'])
    if not 1<=len(spec)<=8:raise ValueError('패널 수 오류')
    top=max(1,min(20,int(p['top'])))
    second=None
    if p.get('second'):
        sj,sa=p['second'].split(',')
        second=resolve(s,dict(scene=sj,entity=sa))
        if code[second]!=code[q] or t[second]!=t[q]:raise ValueError('두 번째 대상의 의미가 다릅니다.')
    ok=pool!=q
    if second is not None:ok&=pool!=second
    if not p.get('mixed'):ok&=t[pool]==t[q]
    if any(v[3]=='M1' for v in spec):ok&=mask[pool]
    if p.get('exclude'):
        idx,_=ids(s,k)
        rows=array(s,k)
        for item in [q,second]:
            if item is not None:ok&=~np.isin(pool,rows[idx==idx[np.where(rows==item)[0][0]]])
    ok&=np.linalg.norm(xy[pool]-xy[q],axis=1)>=float(p.get('distance',0))
    def policy(v):
        return p.get('policy','any') if v=='global' else v
    def eligible(v):
        if policy(v)=='any':return ok
        if code[q]<0:raise ValueError('의미 결측 대상')
        return ok&(code[pool]>=0)&((code[pool]==code[q])==(policy(v)=='same'))
    opts={v[4] for v in spec}
    keep=np.zeros(len(ok),bool)
    rng=np.random.default_rng(152973715)
    for v in sorted(opts):
        ix=np.flatnonzero(eligible(v))
        keep[rng.choice(ix,min(512,len(ix)),replace=False)]=True
    cand=pool[keep]
    subset=tuple(([q] if second is None else [q,second])+cand.tolist())
    off=len(subset)-len(cand)
    maps={};pred={};cols=[]
    def draw(id,g,mode):
        tie=mode if mode in ties else 'T0'
        ref=f'{id}-{g}-{tie}'
        if ref not in maps:
            b,l=where(s,id)
            d=variant(s,b,g,True,tie)
            raw=data(s,b,g,True)
            old=set(raw.j[raw.i==l].tolist());new=set(d.j[d.i==l].tolist())
            maps[ref]=dict(mapdata(s,id,g,p,d,old),added=sorted(new-old),removed=sorted(old-new))
        return ref
    for name,tag,stage,mode,pol in spec:
        ep=epoch(name,tag)
        cfg=config(name)
        g=cfg['graph']
        net=model(name,ep)
        d=variant(s,j,g,cfg['pre'],mode)
        pid=f'{name}@{ep}:{mode}'
        if pid not in pred:
            pred[pid]=predict_one(s,d,a,net,p)
            pred[pid]['probe']=probe(name,k)
        h=array(s,'h' if cfg['pre'] else 'h0')[list(subset)]
        if mode=='M1':h[:,64:]=0
        c=vectors(s,name,ep,stage,mode,subset)
        init=vectors(s,name,0,stage,mode,subset)
        norm=p.get('norm')=='1'
        gallery=vector(h,c,stage,norm)
        original=vector(h,init,stage,norm)
        parts=[vector(h,c,v,norm) for v in ['e','c','z']]
        valid=eligible(pol)[keep]
        def one(row):
            scores=np.round(gallery[off:]@gallery[row],7)
            old=order(np.round(original[off:]@original[row],7),valid,len(cand))
            ranks=np.zeros(len(cand),int)
            ranks[old]=np.arange(len(old))+1
            hit=order(scores,valid,top)
            return dict(map=draw(subset[row],g,mode),hits=[[draw(cand[i],g,mode),float(scores[i]),*[float(v[row]@v[off+i]) for v in parts],int(ranks[i]-r-1)] for r,i in enumerate(hit)],overlap=len(set(old[:top])&set(hit))/max(len(hit),1))
        col=dict(name=name,epoch=ep,stage=stage,id=pid,condition=mode,policy=policy(pol),predicted=decode(net,torch.from_numpy(c[0]),d,a) if not stage.startswith('l') else [],**one(0))
        if second is not None:col.update(second=one(1),cos=float(gallery[0]@gallery[1]))
        cols.append(col)
    ctrl=key('C0')
    net=model(ctrl,states(ctrl)['best'])
    d=data(s,j,7,True)
    z=encode(net,d,group(s,d,a,p['mode']),a)[0][-1]
    return dict(control=dict(pred=decode(net,z,d,a)),q=q,scene=j,entity=a,kind=k,panels=cols,maps=maps,pred=pred,n=len(cand),full=False,audit=True)
