#!/usr/bin/env python
"""Independent full export/source equality and strict metric-distance checks."""
import argparse,json
from pathlib import Path
import numpy as np,pandas as pd
from build import read,sha,STUDY,MODELS
p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();root=a.root
receipt=read(root/'build_receipt.json')
for rel,digest in receipt['outputs'].items():assert sha(root/rel)==digest,rel
for path,digest in receipt['sources'].items():assert sha(path)==digest,path
catalog=read(root/'index.json');rows=[dict(zip(catalog['columns'],x)) for x in catalog['rows']];ids=[r['scene_id'] for r in rows];xy=np.array([[r['center_x'],r['center_y']] for r in rows]);lookup={s:i for i,s in enumerate(ids)}
shared=pd.read_csv(STUDY/'scene_ids.csv').set_index('scene_id').loc[ids,['center_x','center_y']].to_numpy();assert np.allclose(xy,shared,rtol=0,atol=1e-8)
settings=read(root/'comparison.json');nav=read(root/'comparison_data/navigation.json');total=0;maximum=0.
dtype=np.dtype({'names':['candidate','flags','cosine','distance','duplicate_eligible'],'formats':['<u2','<u2','<f4','<f8','<u2'],'offsets':[0,2,4,8,16],'itemsize':24})
for mode in ['standard','nonlocal']:
 arr=np.concatenate([np.frombuffer((root/f['path']).read_bytes(),dtype=dtype).reshape(100,10,10) for f in settings['shards'][mode]])
 assert nav[mode]==[len(set(x)) for x in arr['candidate'][:,:,0]]
 for mi,model in enumerate(MODELS):
  df=pd.read_parquet(STUDY/'analysis'/f'{model}_{mode}_top10.parquet');df['qi']=df.query_scene_id.map(lookup);df=df.sort_values(['qi','rank']);src_ix=df.candidate_scene_id.map(lookup).to_numpy().reshape(9000,10);ix=arr['candidate'][:,mi,:].astype(int)-1
  assert np.array_equal(ix,src_ix);assert np.array_equal(arr['cosine'][:,mi,:].ravel(),df.cosine_similarity);assert np.array_equal(arr['distance'][:,mi,:].ravel(),df.geographic_distance_m)
  dist=np.linalg.norm(xy[:,None,:]-xy[ix],axis=2);error=np.max(np.abs(dist-arr['distance'][:,mi,:]));maximum=max(maximum,float(error));assert np.allclose(dist,arr['distance'][:,mi,:],rtol=0,atol=1e-6)
  assert np.all(ix!=np.arange(9000)[:,None]);assert np.all(dist>=2000) if mode=='nonlocal' else True
  total+=len(df)
result={'status':'PASS','retrieval_rows':total,'query_count':9000,'models':MODELS,'source_and_export_hashes':True,'candidate_indices_exact':True,'cosines_exact':True,'distances_exact_to_source':True,'max_distance_recalculation_error_m':maximum,'max_center_roundtrip_error_m':float(np.max(np.abs(xy-shared))),'distance_check_rtol':0,'distance_check_atol_m':1e-6,'navigation_counts_exact':True,'script_sha256':sha(__file__)}
with a.output.open('x') as f:json.dump(result,f,indent=2)
print(json.dumps(result))
