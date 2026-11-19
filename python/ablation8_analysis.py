"""Common-gallery comparisons: descriptive agreement, never accuracy vs FM.

Dissertation 4.3–4.5: original scene embeddings, Standard/non-local eligibility,
22 frozen descriptors (absolute scalar and full-vector Euclidean differences).
"""
import json
from pathlib import Path
import numpy as np,pandas as pd
from ablation8_runtime import config,sha,save_json,ROOT,stamp
from ablation8_models import NAMES
DESC=Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/s11_representation/df3b397b64b6aeebde547b2e/descriptor_acceptance/accepted')

def top_indices(vectors,xy,k=10):
 """Block cosine ranking; ties ascending shared lexical scene-ID index."""
 n=len(vectors);answer={m:[] for m in ('standard','nonlocal')};distances=[]
 for start in range(0,n,128):
  stop=min(n,start+128);scores=vectors[start:stop]@vectors.T
  distance=np.linalg.norm(xy[start:stop,None,:]-xy[None,:,:],axis=2)
  scores[np.arange(stop-start),np.arange(start,stop)]=-np.inf
  for mode in answer:
   a=scores.copy()
   if mode=='nonlocal':a[distance<2000]=-np.inf
   order=np.argsort(-a,axis=1,kind='stable')[:,:k]
   assert np.isfinite(np.take_along_axis(a,order,axis=1)).all()
   answer[mode].append((order,np.take_along_axis(a,order,axis=1),np.take_along_axis(distance,order,axis=1)))
 return {m:tuple(np.concatenate([x[i] for x in rows]) for i in range(3)) for m,rows in answer.items()}

def overlap(a,b,k):return np.mean([len(set(x[:k])&set(y[:k]))/k for x,y in zip(a,b)])

def analyze():
 c=config();root=Path(c['output_root']);out=root/'analysis';out.mkdir(exist_ok=True);marker=out/'manifest.json'
 if marker.exists():return str(marker)
 ids=pd.read_csv(root/'scene_ids.csv');names=ids.scene_id.to_numpy();xy=ids[['center_x','center_y']].to_numpy();assert len(names)==9000
 rankings={};files=[];dist_rows=[]
 for model in NAMES:
  p=root/model/'embeddings.npy';meta=json.loads((root/model/'embeddings.json').read_text());assert sha(p)==meta['sha256'] and sha(root/'scene_ids.csv')==meta['scene_ids_sha256']
  x=np.load(p);assert x.shape==(9000,256) and np.isfinite(x).all() and np.allclose(np.linalg.norm(x,axis=1),1,atol=1e-6)
  rankings[model]=top_indices(x,xy)
  for mode,(ix,sim,dist) in rankings[model].items():
   a=pd.DataFrame(dict(query_scene_id=np.repeat(names,10),model=model,retrieval_setting=mode,rank=np.tile(np.arange(1,11),9000),candidate_scene_id=names[ix.ravel()],cosine_similarity=sim.ravel(),geographic_distance_m=dist.ravel()))
   assert (a.query_scene_id!=a.candidate_scene_id).all()
   if mode=='nonlocal':assert a.geographic_distance_m.min()>=2000
   path=out/f'{model}_{mode}_top10.parquet';a.to_parquet(path,index=False);files.append(path)
   d=dist[:,0];dist_rows.append(dict(model=model,setting=mode,n=9000,mean_m=np.mean(d),median_m=np.median(d),min_m=min(d),max_m=max(d),p05_m=np.quantile(d,.05),p95_m=np.quantile(d,.95)))
 for mode in ('standard','nonlocal'):
  for k in (1,5,10):
   matrix=np.array([[overlap(rankings[a][mode][0],rankings[b][mode][0],k) for b in NAMES] for a in NAMES])
   f=out/f'{mode}_agreement_top{k}.csv';pd.DataFrame(matrix,index=NAMES,columns=NAMES).to_csv(f);files.append(f)
 pd.DataFrame(dist_rows).to_csv(out/'rank1_distances.csv',index=False);files.append(out/'rank1_distances.csv')
 manifest=json.loads((DESC/'manifest.json').read_text());assert manifest['status']=='PASS'
 # Check all descriptor files against accepted manifest rather than redefine them.
 for name,expected in manifest['files'].items():assert sha(DESC/name)==expected
 dictionary=json.loads((DESC/'dictionary.json').read_text());assert len(dictionary)==22
 desc=pd.read_parquet(DESC/'descriptors.parquet').set_index('scene_id').loc[names]
 duplicate_rows=[]
 for model in NAMES:
  _,inverse,counts=np.unique(np.load(root/model/'embeddings.npy'),axis=0,return_inverse=True,return_counts=True)
  for group in np.flatnonzero(counts>1):
   members=np.flatnonzero(inverse==group)
   for i in members:
    duplicate_rows.append(dict(model=model,duplicate_group=int(group),group_size=int(counts[group]),scene_id=names[i],**{d:float(desc.iloc[i][d]) for d in ('building_coverage','road_density','poi_density')}))
 duplicate_file=out/'duplicate_embedding_groups.parquet';pd.DataFrame(duplicate_rows).to_parquet(duplicate_file,index=False);files.append(duplicate_file)
 arrays={}
 for d in dictionary:
  if d['kind']=='scalar':arr=desc[d['id']].to_numpy(float);valid=np.isfinite(arr)
  else:
   arr=np.full((9000,len(d['category_keys'])),np.nan)
   for i,x in enumerate(desc[d['id']]):
    if x is not None:arr[i]=x
   valid=np.isfinite(arr).all(1)
  arrays[d['id']]=(arr,valid)
 profiles=[]
 for mode in ('standard','nonlocal'):
  common={d['id']:np.logical_and.reduce([valid & valid[rankings[m][mode][0][:,0]] for m in NAMES]) for d in dictionary for _,valid in [arrays[d['id']]]}
  for model in NAMES:
   ix=rankings[model][mode][0];pair=pd.DataFrame(dict(query_scene_id=np.repeat(names,10),candidate_scene_id=names[ix.ravel()],rank=np.tile(np.arange(1,11),9000)))
   for d in dictionary:
    x,valid=arrays[d['id']];v=valid[:,None]&valid[ix]
    delta=x[:,None]-x[ix] if d['kind']=='scalar' else x[:,None,:]-x[ix]
    delta=np.abs(delta) if d['kind']=='scalar' else np.linalg.norm(delta,axis=-1)
    delta[~v]=np.nan;pair[d['id']]=delta.ravel()
    for region,values,total in [('rank1',delta[:,0],9000),('top10',delta.ravel(),90000),('rank1_common_valid',delta[common[d['id']],0],int(common[d['id']].sum()))]:
     values=values[np.isfinite(values)];profiles.append(dict(model=model,setting=mode,descriptor=d['id'],family=d['family'],difference=d['difference'],units=d['units'],region=region,total=total,valid_n=len(values),mean=float(np.mean(values)) if len(values) else None,median=float(np.median(values)) if len(values) else None,p05=float(np.quantile(values,.05)) if len(values) else None,p95=float(np.quantile(values,.95)) if len(values) else None))
   f=out/f'{model}_{mode}_descriptor_differences.parquet';pair.to_parquet(f,index=False);files.append(f)
 pd.DataFrame(profiles).to_csv(out/'descriptor_profiles.csv',index=False);files.append(out/'descriptor_profiles.csv')
 # Select using descriptors alone, before inspecting any retrieval output.
 lc=arrays['landcover_composition'][0];coverage=arrays['building_coverage'][0];poi=arrays['poi_density'][0];road=arrays['road_density'][0]
 scores={'commercial':lc[:,2],'residential':lc[:,0],'industrial_or_large_building':arrays['mean_building_footprint_size'][0], 'complex_road_network':road,'green_or_natural':np.nansum(lc[:,11:18],axis=1),'mixed_urban':-np.nansum(np.where(lc>0,lc*np.log(np.maximum(lc,1e-300)),0),axis=1)}
 chosen=[];used=set();rng=np.random.Generator(np.random.PCG64(c['query_selection_seed']))
 for category,score in scores.items():
  good=np.isfinite(score)
  if category in ('commercial','residential','mixed_urban'):good&=coverage>=np.nanmedian(coverage)
  if category=='industrial_or_large_building':good&=coverage>=.1
  eligible=np.flatnonzero(good);threshold=float(np.quantile(score[eligible],.95));pool=[i for i in eligible if score[i]>=threshold and names[i] not in used];assert pool
  i=int(rng.choice(pool));used.add(names[i]);chosen.append(dict(category=category,query_scene_id=names[i],score=float(score[i]),threshold_p95=threshold,candidate_count=len(pool),seed=c['query_selection_seed']))
 save_json(out/'query_selection.json',dict(queries=chosen,rule='one PCG64 draw per descriptor-defined upper-5-percent stratum in fixed category order; lexical source order; no retrieval-conditioned selection',limitations='illustrative descriptor strata, not independently verified land-use labels; industrial_or_large_building uses large footprint proxy',green_lc_internal_codes=list(range(12,19)),strata_definitions={'commercial':'LC class3 fraction; coverage >= population median','residential':'LC class1 fraction; coverage >= population median','industrial_or_large_building':'mean building footprint; coverage >= 0.1','complex_road_network':'road density','green_or_natural':'sum LC fractions classes12..18','mixed_urban':'LC composition entropy; coverage >= population median'}))
 files.append(out/'query_selection.json')
 save_json(marker,dict(time=stamp(),models=list(NAMES),query_count=9000,candidate_gallery='identical9000 original scenes',topk=10,rank1_agreement='same candidate proportion',topk_overlap='intersection size / K, equal-size overlap coefficient; NOT IoU',distance_crs='EPSG:5186',nonlocal_min_m=2000,descriptor_definition=str(DESC/'dictionary.json'),descriptor_sha256=sha(DESC/'descriptors.parquet'),descriptor_dictionary_sha256=sha(DESC/'dictionary.json'),implementation_sha256=sha(Path(__file__)),calibration='absolute cosines not compared across models',files=[dict(path=str(f),sha256=sha(f)) for f in files]),True)
 return str(marker)

def paired_analysis(root):
 """Paired descriptive changes: context minus no-context, matched valid queries."""
 out=root/'analysis';rows=[];profiles=[];per_query=[]
 dictionary=json.loads((DESC/'dictionary.json').read_text())
 for mode in ('standard','nonlocal'):
  for plain,context in [('VM-all','VM-all-context'),('VM-geographic','VM-geographic-context'),('VM-semantic','VM-semantic-context')]:
   a=pd.read_parquet(out/f'{plain}_{mode}_top10.parquet');b=pd.read_parquet(out/f'{context}_{mode}_top10.parquet')
   assert a.query_scene_id.equals(b.query_scene_id) and a['rank'].equals(b['rank'])
   ai=a.candidate_scene_id.to_numpy().reshape(9000,10);bi=b.candidate_scene_id.to_numpy().reshape(9000,10)
   ad=a.geographic_distance_m.to_numpy().reshape(9000,10)[:,0];bd=b.geographic_distance_m.to_numpy().reshape(9000,10)[:,0]
   delta=bd-ad
   row=dict(setting=mode,plain=plain,context=context,rank1_agreement=float(np.mean(ai[:,0]==bi[:,0])),top5_overlap=overlap(ai,bi,5),top10_overlap=overlap(ai,bi,10),plain_rank1_mean_m=float(ad.mean()),context_rank1_mean_m=float(bd.mean()),distance_change_mean_m=float(delta.mean()),distance_change_median_m=float(np.median(delta)),distance_change_p05_m=float(np.quantile(delta,.05)),distance_change_p95_m=float(np.quantile(delta,.95)))
   rows.append(row)
   per_query.append(pd.DataFrame(dict(query_scene_id=a.query_scene_id.to_numpy().reshape(9000,10)[:,0],setting=mode,plain=plain,context=context,same_rank1=ai[:,0]==bi[:,0],plain_distance_m=ad,context_distance_m=bd,change_m=delta,top5_overlap=[len(set(x[:5])&set(y[:5]))/5 for x,y in zip(ai,bi)],top10_overlap=[len(set(x)&set(y))/10 for x,y in zip(ai,bi)])))
   da=pd.read_parquet(out/f'{plain}_{mode}_descriptor_differences.parquet');db=pd.read_parquet(out/f'{context}_{mode}_descriptor_differences.parquet')
   for d in dictionary:
    for region,k in [('rank1',1),('top5',5),('top10',10)]:
     va=da[d['id']].to_numpy().reshape(9000,10)[:,:k];vb=db[d['id']].to_numpy().reshape(9000,10)[:,:k]
     valid=np.isfinite(va)&np.isfinite(vb);dv=vb[valid]-va[valid]
     profiles.append(dict(setting=mode,plain=plain,context=context,descriptor=d['id'],region=region,matched_valid_n=int(valid.sum()),plain_mean=float(va[valid].mean()) if valid.any() else None,context_mean=float(vb[valid].mean()) if valid.any() else None,change_mean=float(dv.mean()) if len(dv) else None,change_median=float(np.median(dv)) if len(dv) else None))
 distances=[]
 for model in NAMES:
  for mode in ('standard','nonlocal'):
   frame=pd.read_parquet(out/f'{model}_{mode}_top10.parquet')
   for rank in range(11):
    values=frame.geographic_distance_m.to_numpy() if rank==0 else frame.loc[frame['rank']==rank,'geographic_distance_m'].to_numpy()
    distances.append(dict(model=model,setting=mode,region='top10' if rank==0 else f'rank{rank}',n=len(values),mean_m=float(values.mean()),median_m=float(np.median(values)),p05_m=float(np.quantile(values,.05)),p95_m=float(np.quantile(values,.95)),min_m=float(values.min()),max_m=float(values.max())))
 pd.DataFrame(distances).to_csv(out/'retrieval_distance_summaries.csv',index=False)
 pd.DataFrame(rows).to_csv(out/'paired_contextualization.csv',index=False)
 pd.DataFrame(profiles).to_csv(out/'paired_descriptor_changes.csv',index=False)
 pd.concat(per_query).to_parquet(out/'paired_queries.parquet',index=False)
 return [out/n for n in ('paired_contextualization.csv','paired_descriptor_changes.csv','paired_queries.parquet','retrieval_distance_summaries.csv')]

def report():
 from ablation8_models import ALIASES
 from ablation8_pipeline import gpu_locks
 from model_data import build_vocabulary,validate_vocabulary_contract
 from ablation8_models import encoder
 from ablation8_runtime import parameters,check_sources
 import torch,datetime
 from zoneinfo import ZoneInfo
 c=config();root=Path(c['output_root']);check_sources()
 if (root/'completion.json').exists():
  receipt=json.loads((root/'completion.json').read_text())
  for f in receipt['outputs']:assert sha(f['path'])==f['sha256']
  return str(root/'completion.json')
 manifest=json.loads((root/'analysis/manifest.json').read_text())
 for f in manifest['files']:assert sha(f['path'])==f['sha256']
 files=paired_analysis(root);summary=[];duplicates=[];registry=[]
 for name in NAMES:
  selected=json.loads((root/name/'selected.json').read_text());meta=json.loads((root/name/'embeddings.json').read_text())
  assert sha(selected['checkpoint'])==selected['sha256'];assert sha(root/name/'embeddings.npy')==meta['sha256']
  cp=torch.load(selected['checkpoint'],map_location='cpu',weights_only=False)
  r,roots,_=parameters(name);v=validate_vocabulary_contract(build_vocabulary(roots['categories']))
  model=encoder(r['model'],v,name);model.load_state_dict(cp['online_model'],strict=True)
  counts=np.unique(np.load(root/name/'embeddings.npy'),axis=0,return_counts=True)[1]
  duplicates.append(dict(model=name,unique_embeddings=len(counts),largest_duplicate_group=int(counts.max()),affected_scenes=int(counts[counts>1].sum()),duplicate_groups=int((counts>1).sum())))
  summary.append(dict(model=name,origin='reused' if name in ALIASES else 'newly_trained',historical_model=ALIASES.get(name),checkpoint=selected['checkpoint'],checkpoint_sha256=selected['sha256'],seed=selected['seed'],training_epochs_this_study=0 if name in ALIASES else selected['stopped_epoch'],parameters=sum(p.numel() for p in model.parameters()),**selected['validation']))
  registry.append(dict(model=name,origin='reused' if name in ALIASES else 'newly_trained',historical_model=ALIASES.get(name),checkpoint=selected['checkpoint'],checkpoint_sha256=selected['sha256'],embedding=str(root/name/'embeddings.npy'),embedding_sha256=meta['sha256'],seed=selected['seed'],online_trainable_parameters_including_projection=sum(p.numel() for p in model.parameters()),contract=json.loads((root/name/'component_contract.json').read_text()),configuration=str(root/name/'effective_configuration.json'),configuration_sha256=sha(root/name/'effective_configuration.json')))
  del cp,model
 pd.DataFrame(summary).to_csv(root/'validation_summary.csv',index=False);pd.DataFrame(duplicates).to_csv(root/'analysis/duplicate_summary.csv',index=False)
 save_json(root/'model_registry.json',dict(encoder_factory='ablation8_models.encoder',internal_contract_namespace='ablation8:',models=registry,aliases=ALIASES,scene_ids=str(root/'scene_ids.csv'),scene_ids_sha256=sha(root/'scene_ids.csv')),True)
 files += [root/'validation_summary.csv',root/'analysis/duplicate_summary.csv',root/'model_registry.json']
 now=datetime.datetime.now(ZoneInfo('Asia/Seoul'));path=ROOT/'reports'/f'{now:%Y%m%d_%H%M}_ablation8_training_evaluation.md'
 text=f'''# Eight-model training and retrieval analysis

Purpose / prompt: extend five models to eight, train only three new variants, preserve historical data and manuscript, compare contextualization and upgrade the Inspector.

Created: {now.isoformat()}. Inputs: {c['parent_study']}; exact source/configuration hashes in {root}/inputs.json. No manuscript edits. The manuscript/blueprint describe the historical 17-model design and nominal d=128; this explicitly authorized extension preserves the selected five-model d=256 settings in an isolated study and targets store.

Reused checkpoints: FM, RM, VM-all-context (historical VM), VM-geographic-context (historical VM-geographic), VM-semantic. Newly trained: VM-all, VM-geographic, VM-semantic-context. Historical directory names remain unchanged. All checkpoint state dictionaries loaded strictly under their eight-model contracts; hashes and embedding identity/order verified.

Training: same 2,421 training / 1,000 validation / 9,000 evaluation scenes, fixed K=8 views, two GPU ranks, batch 16/rank, 76 updates/epoch, maximum 200 epochs, validation every 5 epochs, patience 4, unchanged InfoNCE, negative exclusion, EMA=.999, FIFO queue, learning-rate schedule and online-encoder checkpoint selection. Seeds, parameter counts, selected epochs and validation metrics: validation_summary.csv. Full logs and effective configurations live under the study root and configured log_root.

Retrieval: normalized selected online scene embeddings, no inference augmentation or masking. Common 9,000 originals; self excluded, Non-local requires EPSG:5186 center distance >=2,000 m. Rank is 1-based. Exact score ties use ascending scene ID. No duplicate scenes removed. Matrices report agreement and intersection/K, not IoU. Descriptor profiles use the established 22 definitions; paired descriptor deltas use matched finite observations. Positive context-minus-plain distance or descriptor deltas mean farther retrieval or greater descriptor mismatch respectively.

Limitations: these are descriptive representation comparisons, not ground-truth similarity accuracy or isolated causal effects. Parameter counts and configuration-derived training seeds differ. Semantic-context deliberately contains geographic information through the graph. Semantic/environmental attributes can themselves encode geometry-dependent quantities; direct location and geometry embeddings are excluded. Duplicate embeddings and finite-precision score ties may determine ranks through lexical tie handling; see duplicate_summary.csv and duplicate_embedding_groups.parquet.

Reproduce: `Rscript scripts/run_ablation8.R`. Individual stages: `python scripts/ablation8.py prepare`, `smoke --model NAME`, `train --model NAME`, `infer --model NAME`, `analyze`, `report`. Independent GPU jobs use the shared GPU locks. Resume uses complete epoch checkpoints, optimizer, EMA, queue and rank RNG states. No old experiment is rewritten.

Validation: model/legacy regression tests, syntax, targets manifest/network/validation, real-data two-GPU smoke tests and completed training; final payload hashes, checkpoint schema and 9,000x256 finite normalized embeddings checked. Inspector deployment and actual browser verification are reported separately; this report alone does not certify deployment.

Final training/evaluation files: {root}. Next step: verify and deploy the eight-model Inspector on the existing service/tunnel.
'''
 text+='\n## Selected checkpoints and validation\n\n| Model | Origin | Selected epoch | Trained epochs | Validation loss | MRR | Parameters | Seed |\n|---|---|---:|---:|---:|---:|---:|---:|\n'
 for row in summary:
  text+=f"| {row['model']} | {row['origin']} | {row['completed_epoch']} | {row['training_epochs_this_study']} | {row['validation_retrieval_loss']:.6f} | {row['MRR']:.6f} | {row['parameters']} | {row['seed']} |\n"
 text+='\n## Exact embedding duplicates\n\n| Model | Unique embeddings | Affected scenes | Largest group |\n|---|---:|---:|---:|\n'
 for row in duplicates:text+=f"| {row['model']} | {row['unique_embeddings']} | {row['affected_scenes']} | {row['largest_duplicate_group']} |\n"
 text+='\n## Paired contextualization summaries\n\n| Setting | Pair (plain vs context) | Rank-1 agreement | Top-5 overlap | Top-10 overlap | Mean distance change (m) |\n|---|---|---:|---:|---:|---:|\n'
 for row in pd.read_csv(root/'analysis/paired_contextualization.csv').to_dict('records'):
  text+=f"| {row['setting']} | {row['plain']} | {row['rank1_agreement']:.4f} | {row['top5_overlap']:.4f} | {row['top10_overlap']:.4f} | {row['distance_change_mean_m']:.2f} |\n"
 text+='\nAll overlap values are intersection/K proportions. Distance changes are context minus plain. Parameters include the contrastive head used in training. The same established learned-token modality masking and fusion/gating implementation is preserved; no masking or architecture retuning was introduced.\n'
 with path.open('x') as f:f.write(text)
 save_json(root/'completion.json',dict(status='PASS',scope='training_and_evaluation',models=list(NAMES),report=str(path),time=stamp(),outputs=[dict(path=str(p),sha256=sha(p)) for p in files]),True)
 return str(root/'completion.json')
