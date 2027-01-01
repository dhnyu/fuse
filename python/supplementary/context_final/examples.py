"""Pick contrasting observations by explicit criteria on the frozen diagnostic panel."""
import json
import numpy as np
import pandas as pd
import torch
from context_view import where,gis,attr,hierarchy,classes,lookup
from links import base
from inputs import array
from batches import key
from experiment import path
from runtime import states,load_model
from isolated import sample

s='evaluation'
case=[]
def add(i,title,view,value,second=None):
    j,a=where(s,int(i))
    r=gis(s,j)[0].iloc[a]
    case.append(dict(title=title,scene=j,local=a,kind=r.kind,attr=attr(r),view=view,value=float(value),second=second))
name=key('C5-3L',4)
def table(ep):
    return pd.read_csv(base/'metrics'/f'{name}.{ep}.{s}.impact.csv.cases').set_index('id')
v=table(states(name)['best'])
u=v[v['mode']=='U'].copy()
initial=table(0)
def overlap(x,y):return len(set(x.strip('[]').split())&set(y.strip('[]').split()))/10
u['init']=[overlap(x,y) for x,y in zip(u.neighbors,initial[initial['mode']=='U'].neighbors)]
add(u.init.idxmin(),'초기 대비 순위 변화',7,u.init.min())
for m,title,view in [('LOO','자기 의미 민감',11),('T1','동점 민감',13),('180','방향 민감',12)]:
    a=v[v['mode']==m]
    if m=='T1':a=a[a.kind=='P']
    add(a.cos.idxmin(),title,view,a.cos.min())
    if m=='180':add(a.cos.idxmax(),'방향 둔감',view,a.cos.max())
q=sample(s)
def hit(model):
    net=load_model(model)
    from predict import panel_file
    from runtime import positions
    p=positions(s)
    i=p.argsort()
    ix=i[p[i].searchsorted(q)]
    z=torch.tensor(np.load(panel_file(model,states(model)['best'],s),mmap_mode='r')[1,-1,ix])
    y=array(s,'y')[q]
    parts=[]
    for k,a in enumerate(z.chunk(3)):
        labels=y[k*len(a):(k+1)*len(a)]
        pred=np.stack([x.argmax(1).numpy() for x in net.decode(a,k)[:5 if k==2 else 1]],1)
        truth=labels[:,:pred.shape[1]]
        parts.append(((pred==truth)|(truth<0)).all(1)&(truth>=0).any(1))
    return np.concatenate(parts)
a,b=hit(key('C4',4)),hit(name)
for m,title in [(a&~b,'C4만 정답'),(b&~a,'C5-3L만 정답')]:
    add(q[np.flatnonzero(m)[0]],title,8,m.sum())
codes,_,pool=lookup(s)
pos=array(s,'xy')[pool]
for title,words in [('편의점',['체인화편의점']),('카페',['카페']),('음식점',['음식점업']),('학교',['초등학교','고등학교','중학교','대학교']),('은행',['일반은행']),('서점',['서점'])]:
    ids=[i for i,h in enumerate(hierarchy) if set(words)&set(x[1] for x in h[:5])]
    ok=np.isin(codes[pool],2000+classes(5)[ids])
    for j in np.flatnonzero(ok):
        other=np.flatnonzero((codes[pool]==codes[pool[j]])&(np.linalg.norm(pos-pos[j],axis=1)>2000))
        if not len(other):continue
        # Same L5 code. Select the candidate with greatest neighbor type discrepancy.
        x,y=[array(s,'4'+k) for k in ['x','y']]
        t=array(s,'t')
        def mix(z):
            rows=y[x.searchsorted(np.int32(z)):x.searchsorted(np.int32(z),'right')]
            return np.bincount(t[rows],minlength=3)/max(1,len(rows))
        tv=np.array([abs(mix(pool[j])-mix(pool[i])).sum()/2 for i in other[:100]])
        partner=pool[other[tv.argmax()]]
        assert np.array_equal(array(s,'h')[pool[j]],array(s,'h')[partner])
        add(pool[j],title+' 쌍',11,tv.max(),','.join(map(str,where(s,partner))))
        break
print(case)
(base/'examples.json').write_text(json.dumps(case,ensure_ascii=False))
pd.DataFrame(case).to_csv(base/'examples.csv',index=False)
