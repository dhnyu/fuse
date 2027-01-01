"""Retain per-run measurements, explicit epoch aliases and matched three-seed estimates."""
import json,os
from pathlib import Path
import numpy as np
import pandas as pd
from links import base
from runtime import states
from predict import artifacts
from batches import key

def merge(dest=None):
    dest = dest or base
    runs=pd.read_csv(base/'runs.csv')
    assert len(runs)==32
    eps=pd.DataFrame([dict(name=n,ep=e,state=t) for n in runs.name for t,e in states(n).items()])
    index=runs[['name','arch','level','seed']]
    def save(df,tag,keys=()):
        if 'ep' in df and 'state' not in df:
            df=df.merge(eps,on=['name','ep'],validate='many_to_many')
        df=df.merge(index,on='name',validate='many_to_one')
        df.to_csv(dest/(tag+'.csv'),index=False)
        if keys:
            by=['arch','level',*keys]
            cols=[k for k in df.select_dtypes('number') if k not in by+['ep','seed']]
            group=df.groupby(by,observed=True,dropna=False)
            assert group.size().max()<=3,(tag,group.size().max())
            out=group[cols].agg(['mean','std'])
            out.columns=['_'.join(v) for v in out.columns]
            out['seeds']=group.seed.nunique()
            out.reset_index().to_csv(dest/(tag+'_seeds.csv'),index=False)
        return df
    save(runs.drop(columns=['arch','level','seed']),'cost',['graph'])
    save(pd.concat([pd.read_csv(base/n/'history.csv').assign(name=n) for n in runs.name]),'history',['epoch'])
    tables={}
    for tag,pat,keys in [
        ('prediction','*-scores.csv',['split','group','state','target']),
        ('probes','probe?.csv',['group','kind','stage','method','state']),
        ('retrieval','*.search.csv',['split','kind','stage','policy','top','state']),
        ('layers','*.search.layers.csv',['split','kind','layer','state']),
        ('readings','*.reads.csv',['split','kind','stage','method','target','state']),
        ('effects','*.impact.csv',['split','kind','reference','group','mode','state']),
        ('overlap','*.impact.csv.rank',['split','kind','reference','group','mode','state','stage','policy','top'])]:
        files=sorted([f for n in runs.name for f in artifacts(n).glob(pat)] if tag in ('prediction','probes') else list((base/'metrics').glob(pat)))
        print(tag,len(files),flush=True)
        df=pd.concat([pd.read_csv(f) for f in files],ignore_index=True)
        if tag not in ('effects','overlap'):assert df.name.nunique()==32
        else:assert df.name.nunique()==12
        tables[tag]=save(df,tag,keys)
    diag=[]
    for n in runs.name:
        for f in sorted(artifacts(n).glob('*-evaluation-diag.csv')):
            for layer,x in pd.read_csv(f).groupby('layer'):
                row=dict(name=n,ep=int(f.name.split('-')[0]),layer=layer)
                for col,w in dict(neighbor='edges',nonneighbor='eligible',change='n',entropy='multi',peak='multi').items():
                    if col in x:
                        z=x.dropna(subset=[col])
                        if len(z):row[col]=np.average(z[col],weights=z[w])
                diag.append(row)
    layer=save(pd.DataFrame(diag),'attention',['state','layer'])
    sums={
        '2.1-C · 검증 손실 ↓ 및 비용':runs,
        'G4·G7 검색 · 주변 분포 TV ↓':tables['retrieval'].query("split=='evaluation' and stage=='context' and policy=='within' and top==10 and state=='best'"),
        '주변 판독 · 분포 제곱오차 ↓':tables['readings'].query("kind=='A' and stage=='U' and method=='linear' and state=='best' and metric=='SSE' and split=='validation'"),
        '자기 의미 · 방향 · 동점 · cos ↑ 안정':tables['effects'].query("split=='evaluation' and kind=='P' and reference=='U' and group=='all' and state=='best'").iloc[:,:16],
        '층별 코사인과 주의 집중':layer,
        '판독 · Macro F1 ↑':tables['probes'].query("group=='all' and stage=='context' and method=='linear'")[['name','state','kind','A9_f1','ROAD_RANK_f1','path5_f1','fourier']],
        'POI 경로 · Accuracy ↑':tables['prediction'].query("target=='path' and group=='all' and split=='validation'"),
        '3시드 비용과 검증 손실':pd.read_csv(dest/'cost_seeds.csv')
    }
    legacy=json.loads((Path(os.environ["PRIOR"])/"dashboard.json").read_text())
    (dest/'dashboard.json').write_text(json.dumps({**{k:json.loads(v.to_json(orient='records',double_precision=6)) for k,v in sums.items()},**legacy},ensure_ascii=False))
if __name__=='__main__':merge()
