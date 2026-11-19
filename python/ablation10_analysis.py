"""Common-gallery comparisons: descriptive agreement, never accuracy vs FM.

Dissertation 4.3–4.5: original scene embeddings, Standard/non-local eligibility,
22 frozen descriptors (absolute scalar and full-vector Euclidean differences).
"""
import json
from pathlib import Path
import numpy as np,pandas as pd
from ablation10_runtime import config,sha,save_json,ROOT,stamp
from ablation10_models import NAMES,LABELS
from ablation8_models import ALIASES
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
 rankings={};files=[];dist_rows=[];reused_rankings={}
 parent=Path(c['parent_study']);parent_manifest=json.loads((parent/'analysis/manifest.json').read_text());parent_hashes={f['path']:f['sha256'] for f in parent_manifest['files']}
 for model in NAMES:
  p=root/model/'embeddings.npy';meta=json.loads((root/model/'embeddings.json').read_text());assert sha(p)==meta['sha256'] and sha(root/'scene_ids.csv')==meta['scene_ids_sha256']
  x=np.load(p);assert x.shape==(9000,256) and np.isfinite(x).all() and np.allclose(np.linalg.norm(x,axis=1),1,atol=1e-6)
  if model in ALIASES:
   rankings[model]={}
   for mode in ('standard','nonlocal'):
    source=parent/'analysis'/f'{ALIASES[model]}_{mode}_top10.parquet';assert sha(source)==parent_hashes[str(source)]
    saved=pd.read_parquet(source);assert np.array_equal(saved.query_scene_id,np.repeat(names,10)) and np.array_equal(saved['rank'],np.tile(np.arange(1,11),9000))
    indices=pd.Index(names).get_indexer(saved.candidate_scene_id).reshape(9000,10);assert (indices>=0).all()
    rankings[model][mode]=(indices,saved.cosine_similarity.to_numpy().reshape(9000,10),saved.geographic_distance_m.to_numpy().reshape(9000,10))
    reused_rankings[str(source)]=sha(source)
  else:rankings[model]=top_indices(x,xy)
  for mode,(ix,sim,dist) in rankings[model].items():
   a=pd.DataFrame(dict(query_scene_id=np.repeat(names,10),model=model,display_name=LABELS[model],retrieval_setting=mode,rank=np.tile(np.arange(1,11),9000),candidate_scene_id=names[ix.ravel()],cosine_similarity=sim.ravel(),geographic_distance_m=dist.ravel()))
   assert (a.query_scene_id!=a.candidate_scene_id).all()
   if mode=='nonlocal':assert a.geographic_distance_m.min()>=2000
   path=out/f'{model}_{mode}_top10.parquet';a.to_parquet(path,index=False);files.append(path)
   d=dist[:,0];dist_rows.append(dict(model=model,setting=mode,n=9000,mean_m=np.mean(d),median_m=np.median(d),min_m=min(d),max_m=max(d),p05_m=np.quantile(d,.05),p95_m=np.quantile(d,.95)))
 for mode in ('standard','nonlocal'):
  for k in (1,5,10):
   matrix=np.array([[overlap(rankings[a][mode][0],rankings[b][mode][0],k) for b in NAMES] for a in NAMES])
   f=out/f'{mode}_agreement_top{k}.csv';pd.DataFrame(matrix,index=NAMES,columns=NAMES).to_csv(f);files.append(f)
   display=out/f'{mode}_agreement_top{k}_display.csv';pd.DataFrame(matrix,index=[LABELS[n] for n in NAMES],columns=[LABELS[n] for n in NAMES]).to_csv(display);files.append(display)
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
 save_json(marker,dict(time=stamp(),models=list(NAMES),query_count=9000,candidate_gallery='identical9000 original scenes',topk=10,rank1_agreement='same candidate proportion',topk_overlap='intersection size / K, equal-size overlap coefficient; NOT IoU',distance_crs='EPSG:5186',nonlocal_min_m=2000,descriptor_definition=str(DESC/'dictionary.json'),descriptor_sha256=sha(DESC/'descriptors.parquet'),descriptor_dictionary_sha256=sha(DESC/'dictionary.json'),implementation_sha256=sha(Path(__file__)),calibration='absolute cosines not compared across models',reused_ranking_sources=reused_rankings,files=[dict(path=str(f),sha256=sha(f)) for f in files]),True)
 return str(marker)

CONTRASTS=[
 ('presence_all','presence','VM-all','VM-all-context'),
 ('presence_geographic','presence','VM-geographic','VM-geographic-context'),
 ('presence_semantic','presence','VM-semantic','VM-semantic-context'),
 ('placement_entity','placement','VM-all-context','vm_all_semantic_context'),
 ('placement_full','placement','FM','fm_semantic_context'),
 ('additional_geography','modalities','VM-semantic-context','vm_all_semantic_context'),
 ('additional_scene_rasters','modalities','vm_all_semantic_context','fm_semantic_context'),
]

def targeted_analysis(root):
 out=root/'analysis';rows=[];profiles=[];per_query=[];representatives=[];distances=[]
 dictionary=json.loads((DESC/'dictionary.json').read_text())
 selected=json.loads((out/'query_selection.json').read_text())['queries'];categories={x['query_scene_id']:x['category'] for x in selected}
 for mode in ('standard','nonlocal'):
  rankings={m:pd.read_parquet(out/f'{m}_{mode}_top10.parquet') for m in NAMES}
  descriptors={m:pd.read_parquet(out/f'{m}_{mode}_descriptor_differences.parquet') for m in NAMES}
  for contrast,kind,model_a,model_b in CONTRASTS:
   a=rankings[model_a];b=rankings[model_b]
   assert a.query_scene_id.equals(b.query_scene_id) and a['rank'].equals(b['rank'])
   ai=a.candidate_scene_id.to_numpy().reshape(9000,10);bi=b.candidate_scene_id.to_numpy().reshape(9000,10)
   ad=a.geographic_distance_m.to_numpy().reshape(9000,10)[:,0];bd=b.geographic_distance_m.to_numpy().reshape(9000,10)[:,0];delta=bd-ad
   base=dict(contrast=contrast,kind=kind,setting=mode,model_a=model_a,model_b=model_b,label_a=LABELS[model_a],label_b=LABELS[model_b])
   rows.append(dict(base,rank1_agreement=float(np.mean(ai[:,0]==bi[:,0])),top5_overlap=overlap(ai,bi,5),top10_overlap=overlap(ai,bi,10),a_rank1_mean_m=float(ad.mean()),b_rank1_mean_m=float(bd.mean()),distance_change_mean_m=float(delta.mean()),distance_change_median_m=float(np.median(delta)),distance_change_p05_m=float(np.quantile(delta,.05)),distance_change_p95_m=float(np.quantile(delta,.95))))
   per_query.append(pd.DataFrame(dict(base,query_scene_id=a.query_scene_id.to_numpy().reshape(9000,10)[:,0],candidate_a=ai[:,0],candidate_b=bi[:,0],same_rank1=ai[:,0]==bi[:,0],distance_a_m=ad,distance_b_m=bd,change_m=delta,top5_overlap=[len(set(x[:5])&set(y[:5]))/5 for x,y in zip(ai,bi)],top10_overlap=[len(set(x)&set(y))/10 for x,y in zip(ai,bi)])))
   for side,frame in [('a',a),('b',b)]:
    chosen=frame[frame.query_scene_id.isin(categories)].copy();chosen['contrast']=contrast;chosen['kind']=kind;chosen['side']=side;chosen['stratum']=chosen.query_scene_id.map(categories);representatives.append(chosen)
   for d in dictionary:
    for region,k in [('rank1',1),('top5',5),('top10',10)]:
     va=descriptors[model_a][d['id']].to_numpy().reshape(9000,10)[:,:k];vb=descriptors[model_b][d['id']].to_numpy().reshape(9000,10)[:,:k];valid=np.isfinite(va)&np.isfinite(vb);dv=vb[valid]-va[valid]
     profiles.append(dict(base,descriptor=d['id'],units=d['units'],region=region,matched_valid_n=int(valid.sum()),mean_a=float(va[valid].mean()) if valid.any() else None,mean_b=float(vb[valid].mean()) if valid.any() else None,change_mean=float(dv.mean()) if len(dv) else None,change_median=float(np.median(dv)) if len(dv) else None))
  for model,frame in rankings.items():
   for rank in range(11):
    values=frame.geographic_distance_m.to_numpy() if rank==0 else frame.loc[frame['rank']==rank,'geographic_distance_m'].to_numpy()
    distances.append(dict(model=model,display_name=LABELS[model],setting=mode,region='top10' if rank==0 else f'rank{rank}',n=len(values),mean_m=float(values.mean()),median_m=float(np.median(values)),p05_m=float(np.quantile(values,.05)),p95_m=float(np.quantile(values,.95)),min_m=float(values.min()),max_m=float(values.max())))
 pd.DataFrame(rows).to_csv(out/'targeted_comparisons.csv',index=False)
 pd.DataFrame(profiles).to_csv(out/'targeted_descriptor_changes.csv',index=False)
 pd.concat(per_query).to_parquet(out/'targeted_queries.parquet',index=False)
 pd.concat(representatives).to_parquet(out/'representative_comparisons.parquet',index=False)
 pd.DataFrame(distances).to_csv(out/'retrieval_distance_summaries.csv',index=False)
 return [out/n for n in ('targeted_comparisons.csv','targeted_descriptor_changes.csv','targeted_queries.parquet','representative_comparisons.parquet','retrieval_distance_summaries.csv')]

def report():
 import torch,datetime
 from zoneinfo import ZoneInfo
 from ablation8_models import ALIASES
 from ablation10_models import encoder,NEW,RESUME
 from ablation10_runtime import parameters,check_sources
 from model_data import build_vocabulary,validate_vocabulary_contract
 from ablation10_figures import figures
 c=config();root=Path(c['output_root']);binding=check_sources()
 if (root/'completion.json').exists():
  receipt=json.loads((root/'completion.json').read_text())
  for f in receipt['outputs']:assert sha(f['path'])==f['sha256']
  return str(root/'completion.json')
 manifest=json.loads((root/'analysis/manifest.json').read_text())
 for f in manifest['files']:assert sha(f['path'])==f['sha256']
 files=targeted_analysis(root);summary=[];duplicates=[];registry=[];matrix=[]
 for name in NAMES:
  selected=json.loads((root/name/'selected.json').read_text());meta=json.loads((root/name/'embeddings.json').read_text());contract=json.loads((root/name/'component_contract.json').read_text())
  assert sha(selected['checkpoint'])==selected['sha256'] and sha(root/name/'embeddings.npy')==meta['sha256']
  x=np.load(root/name/'embeddings.npy');assert x.shape==(9000,256) and np.isfinite(x).all() and np.allclose(np.linalg.norm(x,axis=1),1,atol=1e-6)
  cp=torch.load(selected['checkpoint'],map_location='cpu',weights_only=False)
  r,roots,_=parameters(name);v=validate_vocabulary_contract(build_vocabulary(roots['categories']));model=encoder(r['model'],v,name);model.load_state_dict(cp['online_model'],strict=True)
  count=sum(p.numel() for p in model.parameters());counts=np.unique(x,axis=0,return_counts=True)[1]
  origin='reused_five_model' if name in ALIASES else 'resumed_epoch_85' if name=='VM-all' else 'new_architecture' if name in NEW else 'previously_configured_unstarted_run'
  duplicates.append(dict(model=name,display_name=LABELS[name],unique_embeddings=len(counts),largest_duplicate_group=int(counts.max()),affected_scenes=int(counts[counts>1].sum()),duplicate_groups=int((counts>1).sum())))
  summary.append(dict(model=name,display_name=LABELS[name],origin=origin,checkpoint=selected['checkpoint'],checkpoint_sha256=selected['sha256'],seed=selected['seed'],parameters=count,training_epochs_this_study=0 if name in ALIASES else selected['stopped_epoch']-(85 if name=='VM-all' else 0),**selected['validation']))
  placement='semantic_environmental_before_geographic_fusion' if name in NEW else 'all_active_modalities_after_fusion' if contract['relation']!='none' else 'none'
  matrix.append(dict(model=name,display_name=LABELS[name],active_modalities='+'.join(contract['active_modalities']),contextualization=placement,scene_raster_cnn=bool(contract['scene_rasters']),type_specific_pooling=name!='RM',dimension=256,parameters=count,origin=origin))
  registry.append(dict(model_id=name,display_name=LABELS[name],origin=origin,historical_model=ALIASES.get(name),checkpoint=selected['checkpoint'],checkpoint_sha256=selected['sha256'],embedding=str(root/name/'embeddings.npy'),embedding_sha256=meta['sha256'],seed=selected['seed'],online_parameters_including_projection=count,contract=contract,contextualization_placement=placement,configuration=str(root/name/'effective_configuration.json'),configuration_sha256=sha(root/name/'effective_configuration.json'),resume_origin=selected.get('resume_origin')))
  del cp,model
 pd.DataFrame(summary).to_csv(root/'validation_summary.csv',index=False);pd.DataFrame(duplicates).to_csv(root/'analysis/duplicate_summary.csv',index=False);pd.DataFrame(matrix).to_csv(root/'model_configuration_matrix.csv',index=False)
 save_json(root/'model_registry.json',dict(encoder_factory='ablation10_models.encoder',models=registry,display_names=LABELS,aliases=ALIASES,scene_ids=str(root/'scene_ids.csv'),scene_ids_sha256=sha(root/'scene_ids.csv')),True)
 files += [root/'validation_summary.csv',root/'analysis/duplicate_summary.csv',root/'model_registry.json',root/'model_configuration_matrix.csv']
 figure_manifest=Path(figures(root));files.append(figure_manifest)
 now=datetime.datetime.now(ZoneInfo('Asia/Seoul'));path=ROOT/'reports'/f'{now:%Y%m%d_%H%M}_ablation10_training_evaluation.md'
 text=f'''# Ten-model training and evaluation

Purpose / input prompt: stop the eight-model workflow, preserve its state, add semantic-first contextualization with and without the FM scene raster branch, train/resume compatible runs, compare ten models over the same 9,000 scenes, and upgrade the Inspector. Created {now.isoformat()}.

Inputs and source authority: {root}/inputs.json binds full training-source hashes, configuration, parent five-model manifests and the exact interrupted checkpoint. Environment and final source snapshot are recorded separately. The dissertation §§3.2–3.5 primitives and blueprint were reviewed; this user-authorized separate design extends the manuscript's historical ablation plan. The manuscript and existing model definitions are unchanged; selected d=d_c=256 settings are preserved.

## Interruption and reuse

The original ablation8 elastic launcher was interrupted with SIGINT; its two ranks and R/crew parent job exited. Inspector PID 1594067 and Cloudflare PID 1578555 remained running. VM-all completed 88 logged training epochs, but epoch 85 was the latest complete resumable state. All 17 original checkpoints and logs remain preserved in {c['interrupted_study']}; its frozen runtime supports the original resume commands documented in reports/20261119_0317_ablation8_interruption_audit.md. The ten-model migration restored epoch 85's optimizer, both rank RNG states, EMA, queue, scheduler, best checkpoint and patience, replaying from epoch 86 without changing configuration ID or seed. A selected earlier checkpoint can legitimately remain in the original eight-model directory. VM-geographic and VM-semantic-context had only completed smoke tests; their unchanged planned configuration IDs/seeds are retained. Five compatible historical checkpoints, embeddings and both precomputed Top-10 rankings are reused, without retraining or re-inference.

## New architecture

Safe IDs vm_all_semantic_context and fm_semantic_context map to VM-all-context(1/2) and FM-context(1/2). At entity resolution: type-aware semantic/environmental fusion → unchanged SN/CNT/WIT/INT/CON relation-aware Transformer → type-aware fusion of exactly contextual semantic/environmental, relative position and intrinsic geometry → unchanged type-specific pooling. Geographic encodings bypass the Transformer; no pooled or raw semantic/environmental shortcut enters final fusion. FM adds the unchanged LC/DEM scene CNNs and established final scene-fusion form. Both models train end to end. Four original modality mask assignments, missing-geometry availability for POIs and existing learned-token/gating behavior are retained.

## Protocol and interpretation

Same 2,421 training / 1,000 validation / 9,000 evaluation scenes, fixed K=8 augmentation banks, two GPU ranks × batch 16, 76 updates/epoch, maximum 200 epochs, validation every five epochs, patience four, unchanged symmetric InfoNCE, geographically filtered negatives, FIFO queue, EMA=.999, optimization schedule and checkpoint-selection criteria. Seeds and parameter counts are in validation_summary.csv. Embeddings are normalized selected online scene representations before the contrastive head, with no inference augmentation or masking.

Standard retrieval excludes self. Non-local additionally excludes EPSG:5186 center distance <2,000 m. All models share the exact scene IDs, gallery and eligibility; ranks are 1-based, descending saved float32 cosine with ascending scene-ID ties. Duplicate scenes remain included. Exact duplicate diagnostics and affected-scene counts are in analysis/duplicate_summary.csv. Duplicate embeddings and rounded score ties can determine retrieval ranks via the deterministic tie rule.

The seven contrasts cover presence, placement and additional modalities. Changes are model B minus model A. Top-K overlap is intersection/K, not IoU. Descriptor comparisons use the existing 22 definitions and matched finite observations, with no combined similarity score. Representative results use the same six descriptor-defined query strata selected without retrieval-dependent cherry-picking. These are descriptive similarity-pattern comparisons, not ground-truth semantic accuracy or isolated causal effects. Parameter counts and single configuration-derived seeds differ. Semantic-first contextualization is a tested hypothesis, not an assumed improvement; the relation graph intentionally supplies geographic context. Semantic/environmental attributes may themselves contain geometry-derived quantities.

## Selected checkpoints and validation

| Model | Origin | Selected epoch | Epochs in this study | Validation loss | MRR | Parameters | Seed |
|---|---|---:|---:|---:|---:|---:|---:|
'''
 for row in summary:text+=f"| {row['display_name']} | {row['origin']} | {row['completed_epoch']} | {row['training_epochs_this_study']} | {row['validation_retrieval_loss']:.6f} | {row['MRR']:.6f} | {row['parameters']} | {row['seed']} |\n"
 text+='\n## Targeted comparisons\n\n| Contrast | Setting | A | B | Rank-1 agreement | Top-5 overlap | Top-10 overlap | Mean distance change (m) |\n|---|---|---|---|---:|---:|---:|---:|\n'
 for row in pd.read_csv(root/'analysis/targeted_comparisons.csv').to_dict('records'):
  text+=f"| {row['contrast']} | {row['setting']} | {row['label_a']} | {row['label_b']} | {row['rank1_agreement']:.4f} | {row['top5_overlap']:.4f} | {row['top10_overlap']:.4f} | {row['distance_change_mean_m']:.2f} |\n"
 text+=f'''\n## Reproduction and validation

Run `Rscript scripts/run_ablation10.R` from {ROOT}. Individual stages: `python scripts/ablation10.py prepare`, `smoke --model SAFE_ID`, `train --model SAFE_ID`, `infer --model SAFE_ID`, `analyze`, `report`. Existing completion receipts make stages resumable; do not mutate bound training source/configuration. Safe original eight-model commands use the frozen runtime and must not run concurrently with the migrated workflow. GPU locks protect both devices.

Architecture/legacy regression checks, syntax and targets validation, real-data GPU smokes, complete train/resume, strict checkpoint loading, finiteness/normalization, shared IDs and payload hashes were checked. All checkpoints, effective configurations, training logs, validation histories, selected epochs, embeddings and retrieval/descriptor outputs remain under their documented external paths. Figure manifest: {figure_manifest}. Inspector browser validation, independent all-population QC and final deployment are documented in the final technical report; this training/evaluation receipt alone does not certify deployment.
'''
 with path.open('x') as f:f.write(text)
 save_json(root/'completion.json',dict(status='PASS',scope='training_and_evaluation',models=list(NAMES),display_names=LABELS,report=str(path),time=stamp(),outputs=[dict(path=str(p),sha256=sha(p)) for p in files]),True)
 return str(root/'completion.json')
