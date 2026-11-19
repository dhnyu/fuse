#!/usr/bin/env python
"""Read-only independent QC of the completed five-model study; writes a new QC record."""
import hashlib,json,sys,datetime
from pathlib import Path
import numpy as np,pandas as pd,yaml
ROOT=Path(__file__).resolve().parents[1]
c=yaml.safe_load((ROOT/'config/ablation5.yml').read_text());root=Path(c['output_root'])
names=['FM','VM','RM','VM-semantic','VM-geographic']
def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for block in iter(lambda:f.read(8<<20),b''):h.update(block)
 return h.hexdigest()
def read(p):return json.loads(p.read_text())
completion=read(root/'completion.json');assert completion['status']=='PASS' and completion['models']==names
binding=read(root/'inputs.json')
for path,digest in binding['sources'].items():assert sha(ROOT/path)==digest,path
ids=pd.read_csv(root/'scene_ids.csv');assert len(ids)==ids.scene_id.nunique()==9000
assert ids.scene_id.tolist()==sorted(ids.scene_id)
xy=ids[['center_x','center_y']].to_numpy();lookup={s:i for i,s in enumerate(ids.scene_id)}
summary=[];rankings={};sample=np.random.default_rng(20261116).choice(9000,12,replace=False)
for model in names:
 d=root/model;selected=read(d/'selected.json');assert sha(selected['checkpoint'])==selected['sha256']
 meta=read(d/'embeddings.json');assert sha(meta['path'])==meta['sha256'] and sha(root/'scene_ids.csv')==meta['scene_ids_sha256']
 x=np.load(meta['path']);assert x.shape==(9000,256) and np.isfinite(x).all() and np.allclose(np.linalg.norm(x,axis=1),1,atol=1e-6)
 assert len(np.unique(x,axis=0))==meta['unique_embedding_rows']
 assert selected['validation']['query_count']==2000 and selected['validation']['gallery_count']==1000
 for setting in ('standard','nonlocal'):
  table=pd.read_parquet(root/'analysis'/f'{model}_{setting}_top10.parquet')
  assert len(table)==90000 and set(table.model)=={model} and set(table.retrieval_setting)=={setting}
  assert table.query_scene_id.tolist()==np.repeat(ids.scene_id.to_numpy(),10).tolist()
  assert np.array_equal(table['rank'].to_numpy(),np.tile(np.arange(1,11),9000))
  ix=np.array([lookup[s] for s in table.candidate_scene_id]).reshape(9000,10)
  assert all(len(set(row))==10 for row in ix) and np.all(ix!=np.arange(9000)[:,None])
  distance=np.linalg.norm(xy[:,None]-xy[ix],axis=2)
  assert np.allclose(distance,table.geographic_distance_m.to_numpy().reshape(9000,10),atol=1e-7)
  if setting=='nonlocal':assert np.all(distance>=2000)
  score=table.cosine_similarity.to_numpy().reshape(9000,10);assert np.isfinite(score).all() and np.all(score[:,:-1]>=score[:,1:])
  # Independently recompute sampled scores/eligibility and verify Top-10 cutoff.
  for i in sample:
   sim=x[i]@x.T;dist=np.linalg.norm(xy-xy[i],axis=1);sim[i]=-np.inf
   if setting=='nonlocal':sim[dist<2000]=-np.inf
   assert np.allclose(sim[ix[i]],score[i],atol=1e-6)
   cutoff=np.partition(sim,-10)[-10];assert np.min(sim[ix[i]])>=cutoff-1e-6
  rankings[model,setting]=ix
 summary.append(dict(model=model,mode=selected['mode'],selected_epoch=selected['validation']['completed_epoch'],scenes=9000,dimensions=256))
for setting in ('standard','nonlocal'):
 for k in (1,5,10):
  matrix=pd.read_csv(root/'analysis'/f'{setting}_agreement_top{k}.csv',index_col=0).loc[names,names].to_numpy()
  assert np.allclose(matrix,matrix.T) and np.allclose(matrix.diagonal(),1)
  for i,a in enumerate(names):
   for j,b in enumerate(names):
    value=np.mean([len(set(u[:k]).intersection(v[:k]))/k for u,v in zip(rankings[a,setting],rankings[b,setting])]);assert abs(value-matrix[i,j])<1e-12
for kind in ('analysis','figures'):
 m=read(root/kind/'manifest.json');assert m['implementation_sha256']==sha(ROOT/'python'/f'ablation5_{kind}.py')
 for record in m['files']:assert sha(record['path'])==record['sha256']
profiles=pd.read_csv(root/'analysis/descriptor_profiles.csv')
assert len(profiles)==5*2*22*3 and profiles.descriptor.nunique()==22
for (setting,descriptor),group in profiles[profiles.region=='rank1_common_valid'].groupby(['setting','descriptor']):
 assert len(group)==5 and group.valid_n.nunique()==1
selected_queries=read(root/'analysis/query_selection.json')['queries'];assert len({q['query_scene_id'] for q in selected_queries})==6
# Explain the largest vector-model tie using actual original tensor artifacts.
import torch
_,inverse,counts=np.unique(np.load(root/'VM/embeddings.npy'),axis=0,return_inverse=True,return_counts=True)
members=ids.scene_id[inverse==counts.argmax()].tolist();entity_counts=[]
for sid in members:
 sample_input=torch.load(Path(c['s10_root'])/'original_inputs'/f'{sid}.pt',map_location='cpu',weights_only=False)
 entity_counts.append(int(sample_input['entities']['local_entity_id'].numel()))
duplicate_diagnostic=dict(model='VM',largest_group_size=len(members),original_artifacts_read=len(entity_counts),zero_entity_scenes=sum(n==0 for n in entity_counts),scene_ids=members)

now=datetime.datetime.now().astimezone();dest=root/f"verification_{now.strftime('%Y%m%d_%H%M%S')}.json"
with dest.open('x') as f:json.dump(dict(status='PASS',time=now.isoformat(),script_sha256=sha(__file__),models=summary,duplicate_diagnostic=duplicate_diagnostic,retrieval_rows=900000,descriptor_profile_rows=len(profiles),sampled_cosine_checks_per_model_setting=len(sample),checks=['bound training sources','checkpoint and payload hashes','common 9000 IDs','finite unit scene embeddings','full retrieval schema and distances','sampled Top10 cutoff','all agreement entries','all descriptor/figure hashes','common-valid denominators','six unique descriptor-selected queries']),f,indent=2)
print(dest)
