#!/usr/bin/env python3
"""Independent whole-population artifact QC; never writes the parent study."""
import os,sys,json,hashlib
from pathlib import Path
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import numpy as np,pandas as pd
from ablation10_models import NAMES,NEW,RESUME,LABELS
from ablation8_models import ALIASES
from ablation10_runtime import config,sha,save_json,stamp
c=config();root=Path(c['output_root']);parent=Path(c['parent_study'])
ids=pd.read_csv(root/'scene_ids.csv');names=ids.scene_id.to_numpy();xy=ids[['center_x','center_y']].to_numpy();lookup={s:i for i,s in enumerate(names)}
assert len(ids)==ids.scene_id.nunique()==9000 and list(names)==sorted(names)
assert sha(root/'scene_ids.csv')==sha(parent/'scene_ids.csv')
assert set(pd.read_csv(root/'validation_summary.csv').model)==set(NAMES)
manifest=json.loads((root/'analysis/manifest.json').read_text());assert manifest['models']==list(NAMES)
for f in manifest['files']:assert sha(f['path'])==f['sha256']
rows=0;diagnostics=[]
for model in NAMES:
 selected=json.loads((root/model/'selected.json').read_text());meta=json.loads((root/model/'embeddings.json').read_text())
 assert sha(selected['checkpoint'])==selected['sha256']
 assert sha(root/model/'embeddings.npy')==meta['sha256']
 assert meta['scene_ids_sha256']==sha(root/'scene_ids.csv')
 x=np.load(root/model/'embeddings.npy');assert x.shape==(9000,256) and x.dtype==np.float32 and np.isfinite(x).all() and np.allclose(np.linalg.norm(x,axis=1),1,atol=1e-6)
 _,counts=np.unique(x,axis=0,return_counts=True)
 diagnostics.append(dict(model=model,unique=len(counts),largest=int(counts.max()),affected=int(counts[counts>1].sum())))
 if model in ALIASES:
  old=ALIASES[model];p=json.loads((parent/old/'selected.json').read_text())
  assert selected['checkpoint']==p['checkpoint'] and selected['sha256']==p['sha256']
  assert sha(root/model/'embeddings.npy')==sha(parent/old/'embeddings.npy')
 else:
  assert model in NEW+RESUME
  if Path(selected['checkpoint']).parent!=root/model:
   assert model=='VM-all' and Path(selected['checkpoint']).parent==Path(c['interrupted_study'])/model
   audit=json.loads((Path(c['interrupted_study'])/'interruption_audit_20261119_0316.json').read_text())
   assert any(x['path']==selected['checkpoint'] and x['sha256']==selected['sha256'] for x in audit['available_checkpoints'])
  assert json.loads((root/model/'smoke.json').read_text())['status']=='PASS'
  history=json.loads((root/model/'validation_history.json').read_text());assert selected['validation'] in [{k:v for k,v in h.items()} for h in history]
 for mode in ('standard','nonlocal'):
  df=pd.read_parquet(root/'analysis'/f'{model}_{mode}_top10.parquet');assert len(df)==90000
  assert np.array_equal(df.query_scene_id,np.repeat(names,10)) and np.array_equal(df['rank'],np.tile(np.arange(1,11),9000))
  assert set(df.model)=={model} and set(df.retrieval_setting)=={mode}
  ix=df.candidate_scene_id.map(lookup).to_numpy().reshape(9000,10);scores=df.cosine_similarity.to_numpy().reshape(9000,10)
  assert np.isfinite(scores).all() and np.all(scores[:,:-1]>=scores[:,1:])
  assert all(len(set(r))==10 for r in ix) and np.all(ix!=np.arange(9000)[:,None])
  ties=scores[:,:-1]==scores[:,1:];assert np.all(ix[:,:-1][ties]<ix[:,1:][ties])
  distances=np.linalg.norm(xy[:,None]-xy[ix],axis=2);assert np.allclose(distances.ravel(),df.geographic_distance_m,rtol=0,atol=1e-7)
  if mode=='nonlocal':assert np.all(distances>=2000)
  if model in ALIASES:
   old=pd.read_parquet(parent/'analysis'/f'{ALIASES[model]}_{mode}_top10.parquet')
   for field in ('query_scene_id','rank','candidate_scene_id','cosine_similarity','geographic_distance_m'):assert np.array_equal(df[field],old[field]),(model,mode,field)
  rows+=len(df)
for mode in ('standard','nonlocal'):
 for k in (1,5,10):
  m=pd.read_csv(root/'analysis'/f'{mode}_agreement_top{k}.csv',index_col=0)
  assert list(m.index)==list(m.columns)==list(NAMES)
  assert np.array_equal(m.values,m.values.T) and np.allclose(np.diag(m),1) and np.all((m.values>=0)&(m.values<=1))
pairs=pd.read_csv(root/'analysis/targeted_comparisons.csv');assert len(pairs)==14
profiles=pd.read_csv(root/'analysis/targeted_descriptor_changes.csv');assert len(profiles)==14*22*3
assert len(pd.read_parquet(root/'analysis/targeted_queries.parquet'))==14*9000
assert len(pd.read_parquet(root/'analysis/representative_comparisons.parquet'))==14*6*2*10
registry=json.loads((root/'model_registry.json').read_text());assert [r['model_id'] for r in registry['models']]==list(NAMES)
for r in registry['models']:assert r['display_name']==LABELS[r['model_id']]
figures=json.loads((root/'figures/manifest.json').read_text())
for f in figures['files']:assert sha(f['path'])==f['sha256']
out=root/'verification.json';save_json(out,dict(status='PASS',time=stamp(),models=list(NAMES),reused=list(ALIASES),trained=list(NEW+RESUME),resumed=["VM-all"],query_count=9000,retrieval_rows=rows,parent_results_identical=True,duplicate_diagnostics=diagnostics,source_sha256=sha(__file__)),True)
print(out)
