#!/usr/bin/env python
"""Export existing ten-model results for the existing Composite C renderer.
No inference, ranking, training, preprocessing, or changes to accepted artifacts.
"""
from pathlib import Path
import argparse,hashlib,json,datetime,shutil,os
import numpy as np,pandas as pd
REPO=Path(__file__).resolve().parents[2]
STUDY=Path('/mnt/hdd002/dhnyu/fusedata/experiments/ablation10_20261119')
LEGACY=Path('/mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10_all_model_viewers/viewer_composite_c_e067ad37b57973b09f35349b')
MODELS=['FM','fm_semantic_context','RM','VM-all','VM-all-context','vm_all_semantic_context','VM-geographic','VM-geographic-context','VM-semantic','VM-semantic-context'];CHUNK=100

def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(8<<20),b''):h.update(b)
 return h.hexdigest()
def read(p):return json.loads(Path(p).read_text())
def write(p,j):
 p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(j,ensure_ascii=False,allow_nan=False,separators=(',',':')))
def build(out):
 assert not out.exists();out.mkdir(parents=True)
 provenance={'created':datetime.datetime.now().astimezone().isoformat(),'study':str(STUDY),'legacy':str(LEGACY),'sources':{},'code':{str(p.relative_to(REPO)):sha(p) for p in Path(__file__).parent.iterdir() if p.is_file()}}
 accepted=read(STUDY/'analysis/manifest.json');assert accepted['models']==MODELS and accepted['query_count']==9000
 hashes={r['path']:r['sha256'] for r in accepted['files']}
 def verified(p,expected):
  assert sha(p)==expected,str(p);provenance['sources'][str(p)]=expected
 # Keep the old viewer intact; all map assets and styles are reused by symlink.
 for p in LEGACY.iterdir():
  if p.name not in ('index.html','runtime.js','viewer_receipt.json'):(out/p.name).symlink_to(p.resolve())
 (out/'legacy').symlink_to(LEGACY,target_is_directory=True)
 historical=Path('/mnt/hdd002/dhnyu/fusedata/experiments/ablation5_20261116/viewer_20261116_v5')
 (out/'five-model').symlink_to(historical,target_is_directory=True)
 provenance['historical_five_model_receipt_sha256']=sha(historical/'build_receipt.json')
 source=(LEGACY/'runtime.js').read_text();prefix=source[:source.index('function decodeShard(')]
 (out/'shared_renderers.js').write_text(prefix)
 provenance['renderer_source_sha256']=sha(LEGACY/'runtime.js');provenance['renderer_extraction']='verbatim prefix before decodeShard: verified cache, composite rendering, linked zoom/pan, details'
 cfg=read(LEGACY/'config.json');verified(LEGACY/'index.json',cfg['index_sha256']);verified(LEGACY/'composite/catalog.json',cfg['composite_catalog_sha256'])
 catalog=read(LEGACY/'index.json');rows=[dict(zip(catalog['columns'],r)) for r in catalog['rows']];ids=[r['scene_id'] for r in rows]
 assert len(ids)==len(set(ids))==9000 and [r['query_index'] for r in rows]==list(range(1,9001))
 shared=pd.read_csv(STUDY/'scene_ids.csv').set_index('scene_id');assert set(shared.index)==set(ids)
 xy=shared.loc[ids,['center_x','center_y']].to_numpy();assert np.allclose(xy,np.array([[r['center_x'],r['center_y']] for r in rows]),atol=1e-8)
 lookup={s:i for i,s in enumerate(ids)};dups_path=STUDY/'analysis/duplicate_embedding_groups.parquet';verified(dups_path,hashes[str(dups_path)]);dups=pd.read_parquet(dups_path)
 dtype=np.dtype({'names':['candidate','flags','cosine','distance','duplicate_eligible'],'formats':['<u2','<u2','<f4','<f8','<u2'],'offsets':[0,2,4,8,16],'itemsize':24})
 nav={};shards={};examples={};validated=0
 for mode in ('standard','nonlocal'):
  data=np.zeros((9000,10,10),dtype=dtype)
  for mi,model in enumerate(MODELS):
   path=STUDY/'analysis'/f'{model}_{mode}_top10.parquet';verified(path,hashes[str(path)]);df=pd.read_parquet(path)
   assert len(df)==90000 and set(df.model)=={model} and set(df.retrieval_setting)=={mode}
   df['qi']=df.query_scene_id.map(lookup);df['ci']=df.candidate_scene_id.map(lookup);assert not df[['qi','ci']].isna().any().any()
   df=df.sort_values(['qi','rank']);assert np.array_equal(df.qi,np.repeat(np.arange(9000),10));assert np.array_equal(df['rank'],np.tile(np.arange(1,11),9000))
   ix=df.ci.to_numpy().reshape(9000,10);scores=df.cosine_similarity.to_numpy().reshape(9000,10);distance=df.geographic_distance_m.to_numpy().reshape(9000,10)
   assert np.all(ix!=np.arange(9000)[:,None]) and all(len(set(r))==10 for r in ix)
   assert np.isfinite(scores).all() and np.all(scores[:,:-1]>=scores[:,1:])
   assert np.allclose(distance,np.linalg.norm(xy[:,None]-xy[ix],axis=2),atol=1e-7)
   if mode=='nonlocal':assert np.all(distance>=2000)
   flags=np.zeros((9000,10),dtype=np.uint16);eligible=np.ones((9000,10),dtype=np.uint16)
   flags[:,1:]|=(scores[:,1:]==scores[:,:-1]);flags[:,:-1]|=(scores[:,:-1]==scores[:,1:])
   for _,g in dups[dups.model==model].groupby('duplicate_group'):
    members=np.array([lookup[s] for s in g.scene_id]);hits=np.isin(ix,members);qs=np.flatnonzero(hits.any(1))
    distances=np.linalg.norm(xy[qs,None]-xy[members][None],axis=2)
    valid=(qs[:,None]!=members[None])
    if mode=='nonlocal':valid&=distances>=2000
    counts=valid.sum(1)
    for q,count in zip(qs,counts):eligible[q,hits[q]]=count;flags[q,hits[q]]|=2 if count>1 else 0
   data[:,mi,:]['candidate']=ix+1;data[:,mi,:]['flags']=flags;data[:,mi,:]['cosine']=scores;data[:,mi,:]['distance']=distance;data[:,mi,:]['duplicate_eligible']=eligible
   assert np.array_equal(data[:,mi,:]['cosine'],scores);assert np.array_equal(data[:,mi,:]['distance'],distance)
   validated+=len(df)
  distinct=[len(set(row)) for row in data['candidate'][:,:,0]];nav[mode]=distinct
  examples[mode]={'ten_different':next((i+1 for i,n in enumerate(distinct) if n==10),None),'shared':next((i+1 for i,n in enumerate(distinct) if n<10),None),'all_same':next((i+1 for i,n in enumerate(distinct) if n==1),None),'ties':int(np.flatnonzero((data['flags'][:,:,0]>0).any(1))[0]+1)}
  shards[mode]=[]
  for start in range(0,9000,CHUNK):
   p=out/'comparison_data'/f'{mode}_{start//CHUNK:03d}.bin';p.parent.mkdir(exist_ok=True);p.write_bytes(data[start:start+CHUNK].tobytes());assert np.array_equal(np.frombuffer(p.read_bytes(),dtype=dtype).reshape(100,10,10),data[start:start+100]);shards[mode].append({'path':str(p.relative_to(out)),'sha256':sha(p)})
 desc_path=Path(accepted['descriptor_definition']).parent/'descriptors.parquet';dict_path=Path(accepted['descriptor_definition']);verified(desc_path,accepted['descriptor_sha256']);verified(dict_path,accepted['descriptor_dictionary_sha256']);dictionary=read(dict_path);assert len(dictionary)==22
 d=pd.read_parquet(desc_path).set_index('scene_id').loc[ids];desc_shards=[]
 def compact(value,kind):
  if value is None:return None
  if kind=='scalar':return float(value) if np.isfinite(value) else None
  a=np.asarray(value,float)
  if not np.isfinite(a).all():return None
  return {str(i):float(x) for i,x in enumerate(a) if x!=0}
 for start in range(0,9000,CHUNK):
  p=out/'comparison_data'/f'descriptors_{start//CHUNK:03d}.json';write(p,[[compact(row[t['id']],t['kind']) for t in dictionary] for _,row in d.iloc[start:start+CHUNK].iterrows()]);desc_shards.append({'path':str(p.relative_to(out)),'sha256':sha(p)})
 write(out/'comparison_data/navigation.json',nav)
 settings={'models':MODELS,'labels':{m:({'vm_all_semantic_context':'VM-all-context(1/2)','fm_semantic_context':'FM-context(1/2)'}.get(m,m)) for m in MODELS},'count':9000,'chunk':CHUNK,'record_bytes':24,'shards':shards,'descriptor_shards':desc_shards,'dictionary':dictionary,'navigation':{'path':'comparison_data/navigation.json','sha256':sha(out/'comparison_data/navigation.json')},'legacy_config_sha256':sha(LEGACY/'config.json'),'examples':examples,'provenance':{'study':str(STUDY),'analysis_sha256':sha(STUDY/'analysis/manifest.json'),'tie_policy':'descending saved cosine; exact ties lexical scene ID; primary rankings unchanged','descriptor_rule':'absolute scalar difference; full-vector Euclidean composition difference; null means undefined'}}
 write(out/'comparison.json',settings)
 for name in ('compare.js','compare.css'):shutil.copyfile(Path(__file__).parent/name,out/name)
 html=(Path(__file__).parent/'index.html').read_text().replace('__CONFIG_SHA__',sha(out/'comparison.json'));(out/'index.html').write_text(html)
 provenance.update(validated_retrieval_rows=validated,models=MODELS,queries=9000,examples=examples,outputs={str(p.relative_to(out)):sha(p) for p in out.rglob('*') if p.is_file() and not p.is_symlink()})
 write(out/'build_receipt.json',provenance);print(json.dumps({'root':str(out),'rows':validated,'examples':examples}))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--output',type=Path,required=True);build(p.parse_args().output)
