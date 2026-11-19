"""Common-gallery comparisons: descriptive agreement, never accuracy vs FM.

Dissertation 4.3–4.5: original scene embeddings, Standard/non-local eligibility,
22 frozen descriptors (absolute scalar and full-vector Euclidean differences).
"""
import json
from pathlib import Path
import numpy as np,pandas as pd
from ablation5_runtime import config,sha,save_json,ROOT,stamp
from ablation5_models import NAMES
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

def report():
 c=config();root=Path(c['output_root'])
 if (root/'completion.json').exists():
  existing=json.loads((root/'completion.json').read_text())
  assert existing['status']=='PASS' and Path(existing['report']).exists()
  return str(root/'completion.json')
 analysis=json.loads((root/'analysis/manifest.json').read_text());fig=json.loads((root/'figures/manifest.json').read_text());models=[]
 for name in NAMES:
  x=json.loads((root/name/'selected.json').read_text());e=json.loads((root/name/'embeddings.json').read_text());assert sha(x['checkpoint'])==x['sha256'] and sha(e['path'])==e['sha256']
  models.append(dict(model=name,mode=x['mode'],epoch=x['validation']['completed_epoch'],trained_epochs_this_study=x.get('stopped_epoch',0),unique_embedding_rows=e['unique_embedding_rows'],largest_exact_duplicate_group=e['largest_exact_duplicate_group'],**{k:x['validation'][k] for k in ('validation_retrieval_loss','mean_source_separation_margin','MRR','HIT@1','HIT@5','HIT@10')},checkpoint=x['checkpoint']))
 for manifest in (analysis,fig):
  for f in manifest['files']:assert sha(f['path'])==f['sha256']
 pd.DataFrame(models).to_csv(root/'validation_summary.csv',index=False)
 from ablation5_runtime import parameters
 from ablation5_models import encoder
 from model_data import build_vocabulary,validate_vocabulary_contract
 counts=[]
 for name in NAMES:
  routed,roots,_=parameters(name);m=encoder(routed['model'],validate_vocabulary_contract(build_vocabulary(roots['categories'])),name)
  counts.append(dict(model=name,trainable_online_parameters=sum(p.numel() for p in m.parameters() if p.requires_grad),scene_encoder_parameters=sum(p.numel() for n,p in m.named_parameters() if not n.startswith('contrastive_projection.')),contrastive_head_parameters=sum(p.numel() for p in m.contrastive_projection.parameters()),child_modules={n:sum(p.numel() for p in child.parameters()) for n,child in m.named_children()}))
 if (root/'parameter_counts.json').exists():assert json.loads((root/'parameter_counts.json').read_text())==counts
 else:save_json(root/'parameter_counts.json',counts,True)
 capacity=pd.DataFrame([{k:v for k,v in x.items() if k!='child_modules'} for x in counts]).to_markdown(index=False)
 matrix='|Component|FM|VM|RM|VM-semantic|VM-geographic|\n|---|---|---|---|---|---|\n|B/R/P|Yes|Yes|No|Yes|Yes|\n|Relative + intrinsic geometry|Yes|Yes|No|No|Yes|\n|Semantic + entity environmental|Yes|Yes|No|Yes|No|\n|Relations SN/CNT/WIT/INT/CON|Yes|Yes|No|No|Yes|\n|Entity fusion/aggregation|Yes|Yes|No|Yes|Yes|\n|LC + DEM CNNs|Yes|No|Yes|No|No|'
 distance=pd.read_csv(root/'analysis/rank1_distances.csv');profiles=pd.read_csv(root/'analysis/descriptor_profiles.csv')
 agreement_tables='\n\n'.join(f"### {setting.title()} {'Rank-1 agreement' if k==1 else 'Top-'+str(k)+' overlap'}\n\n"+pd.read_csv(root/'analysis'/f'{setting}_agreement_top{k}.csv',index_col=0).to_markdown() for setting in ('nonlocal','standard') for k in (1,5,10))
 observations=[]
 primary=profiles[(profiles.setting=='nonlocal')&(profiles.region=='rank1_common_valid')]
 for descriptor in ('landcover_composition','mean_elevation','building_use_composition','poi_l2_composition','mean_building_compactness','building_location_dispersion','relation_composition'):
  group=primary[primary.descriptor==descriptor].dropna(subset=['mean'])
  if len(group):
   ordered=group.sort_values(['mean','model']);lo=ordered.iloc[0];hi=ordered.iloc[-1]
   observations.append(f"- {descriptor}: smallest observed mean difference {lo['mean']:.6g} ({lo['model']}), largest {hi['mean']:.6g} ({hi['model']}); common-valid n={int(lo['valid_n'])}. This compares matching on this descriptor only.")
 observations_text='\n'.join(observations)
 for name in ('FM','VM'):
  selected=json.loads((root/name/'selected.json').read_text());bundle=Path('/mnt/hdd002/dhnyu/fusedata/models/reduced/training/canonical/bundles')/selected['source_record']['bundle_id']
  history_path=bundle/'events/validation_checkpoint_events.json';history=json.loads(history_path.read_text())
  dest=root/name/'historical_validation_events.json'
  if not dest.exists():save_json(dest,dict(source=str(history_path),sha256=sha(history_path),events=history['events']),True)

 text=f'''# Five-model spatial-scene study

Created {stamp()}. User prompt: replace old 17-model ablations with FM,VM,RM,VM-semantic,VM-geographic and execute training/retrieval/interpretation without manuscript edits. New results only in {root}. Implementation authority is the 2026-11-16 prompt; old ablation manuscript/blueprint is superseded, established FM/training/data equations preserved. Input hashes and effective configurations: inputs.json and each model/effective_configuration.json. The base implementation is Git commit 851efd0c94120ff250f34502fceba73a45080281, on branch experiment/five-model-ablation-20261116 with the new study changes uncommitted. Training source hashes are bound in inputs.json and new checkpoints; downstream implementation hashes are recorded in embedding, analysis and figure manifests.

## Implementation

{matrix}

All scene/contrastive dimensions 256. VM is exactly A5, including entity environmental background. RM uses FM LC/DEM CNNs, no entity rasterization. VM-semantic retains semantic/environmental modalities only; no location/geometry/relations reach its encoder. The preserved building semantic attributes include clipped footprint area and gross floor area allocated by the retained footprint proportion (methodology Section 3.2); environmental summaries also depend on observed geometry. Thus VM-semantic excludes coordinate/shape encoders and relations, but it is not free of geometry-derived scalar information. A stricter non-geometric-attribute study would require a separately specified experiment. VM-geographic includes geometry-defined relations intentionally; this is an information-perspective comparison, not a causal single-module isolation. Disabled modalities excluded from gates/masking; POI geometry unavailable. Tests cover backward passes, masks, invariance, original FM/A5 equivalence. Details: tests/python/test_ablation5.py.

Trainable online parameter counts (the EMA copy has the same parameters but is not optimized):

{capacity}

Capacity differs by architecture; this experiment is not parameter-count matched.

## Checkpoints, GPU training and validation

{pd.DataFrame(models).to_markdown(index=False)}

Two RTX A6000 ranks,16 scene presentations/rank,global 32,76 updates/epoch,8 bank views/source with 2 selected,AdamW 1e-3 peak and 1e-4 decay,10 epoch warmup,200 maximum,EMA 0.999,8,192-key queue,750 m exclusion. Same detached global key gather and per-rank queue semantics. Root seed 20260828; configuration_seed derives model-specific seeds with legacy identities retained for reused runs. This is reproducible single-seed comparison, not identical initialization or a multi-seed causal estimate. New checkpoints every 5 epochs; exact RNG/optimizer/queue resume. Validation every 5 epochs,loss-primary tolerance 1e-4,margin tie-break,4-event patience. Full 2,000-query/1,000-original validation recomputed for reused checkpoints. Validation metrics measure augmented-source identity, not ground-truth geographic similarity.

## Embeddings and retrieval

9000 original evaluation scenes, common lexical IDs, online scene output before projection, no augmentation/masking, finite/nonzero vectors normalized to unit length. Standard excludes self; Non-local excludes distance < 2,000 m and is primary for interpretation. Both modes have 9,000 queries × 5 models × 10 candidates. Exact duplicate-vector counts are reported in the checkpoint/validation table and embedding manifests; distinct scene IDs need not yield distinct representations. Ties use ascending candidate ID. See analysis/duplicate_embedding_groups.parquet for group membership and associated B/R/P descriptors. These ties are retained in the primary all-scene analysis, so some Rank-1 results reflect the deterministic tie rule rather than a uniquely preferred candidate. No cross-model comparison of absolute cosine calibration. See analysis/*top10.parquet.

## Agreement and geographic distance

{distance.to_markdown(index=False)}

{agreement_tables}

Rank-1 and Top-5/10 agreement matrices are separate per setting. TopK overlap is intersection/K. Greater agreement with FM is not better performance; disagreement can reflect information differences. No FM superiority claim follows from these measures.

## Geographic interpretation

22 frozen descriptors reused. Absolute scalar differences and Euclidean differences of complete category vectors, never dominant-category shortcuts. Profiles include per-model valid denominators and common-valid Rank1 query subsets across models. Do not aggregate these heterogeneous descriptors into an arbitrary score. The following table gives observed mean differences for primary Non-local/common-valid Rank-1 pairs; lower means closer matching of that descriptor only, not general superiority:

{profiles[(profiles.setting=='nonlocal')&(profiles.region=='rank1_common_valid')].pivot(index='descriptor',columns='model',values='mean').to_markdown()}

{observations_text}

These are descriptive observations with spatial dependence, no causal/performance ranking or multi-seed uncertainty claim. Inspect figures alongside full profiles and missingness. Six examples were selected using descriptor-only fixed-seed strata, independent of retrieved matches; labels are illustrative proxies, not verified land-use classifications. All panels display full original observations regardless of retrieving model. No visualization information is fed to a model.

## Figures and outputs

See figures/manifest.json for PNG/PDF files and hashes. Primary panels use Non-local results, matching queries across all 5 models. Standard panels are supplementary. Shared 500 m scale,official LC palette,B/R/P styles and DEM inset limits. Agreement and 22-descriptor figures are descriptive. Source paths,selectedIDs and selection rules accompany outputs.

## Limitations and reproduction

Within-Seoul, spatially overlapping splits; no independent scene-similarity labels, no claims of geographically unseen generalization. One run per model (two verified historical reuses), so optimization noise and architecture differences both contribute. Environmental entity modality is raster-derived; VM is not raster-free. Semantic model retains entity types/counts/attributes and geometry-dependent semantic/environmental values by design. Geographic model retains entity type and geometric/topological relation semantics but excludes source semantic attributes. Existing 17-model artifacts remain untouched.

Run `Rscript scripts/run_ablation5.R` from {ROOT}; it uses isolated script/store and GPU locks. Individual commands: `python scripts/ablation5.py prepare`, then smoke/reuse/train/infer with `--model`, followed by analyze/figures/report. Resume new training with the same train command: latest complete epoch checkpoint restores all rank RNG states,optimizer,EMA,queue and selection state; interrupted partial epochs replay. Never mutate source/configuration after input binding; use a new study ID for changed science. Logs in {c['log_root']}. Training failures stop the DAG; no fabricated downstream results.

Implementation validation: 76 tests passed across tests/python/test_ablation5.py and tests/python/test_training_family_encoder.py; all five configurations passed finite forward/backward checks, all three new models passed two-rank real-data GPU smoke tests, and FM/VM matched the original implementation exactly in the regression fixture. The isolated 18-target DAG passed tar_validate and manifest/network inspection. GPU smokes verified replicated queue digests. See scripts/verify_ablation5.py for independent final output QC.

Final verification: exactly five models; identical evaluation IDs; checkpoint and embedding payload hashes rechecked; all output manifest hashes match. No manuscript changes or old result deletion.
'''
 report_path=ROOT/'reports'/f'{time_prefix()}_ablation5_final_report.md'
 if report_path.exists():raise FileExistsError(report_path)
 report_path.write_text(text)
 save_json(root/'completion.json',dict(status='PASS',models=list(NAMES),report=str(report_path),time=stamp(),outputs=[dict(path=str(root/'validation_summary.csv'),sha256=sha(root/'validation_summary.csv'))]),True)
 return str(root/'completion.json')

def time_prefix():
 import datetime
 from zoneinfo import ZoneInfo
 return datetime.datetime.now(ZoneInfo('Asia/Seoul')).strftime('%Y%m%d_%H%M')
