"""targets-callable bounded stages for the user-authorized five-model study."""
import contextlib,fcntl,json,os,subprocess,sys,time
from pathlib import Path
import numpy as np,pandas as pd,torch,yaml
from ablation8_runtime import ROOT,config,save_json,sha,sources,parameters,check_sources,stamp
from ablation8_models import NAMES

@contextlib.contextmanager
def gpu_locks():
 with contextlib.ExitStack() as stack:
  for i in (0,1):
   p=Path('/mnt/hdd002/dhnyu/fusedata/runtime/gpu_locks')/f'gpu{i}.lock'
   f=stack.enter_context(p.open('a+'));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
  yield


def write_component_contracts(out):
 from ablation8_models import CONTRACTS
 from model_families import family_contract
 for name in NAMES:
  if name=='RM':
   value=dict(model=name,entity_sources=[],active_modalities=[],relation='none',scene_rasters=['LC','DEM'],entity_environmental_sources=[])
  else:
   f=CONTRACTS[name]
   value=dict(model=name,entity_sources=[v for v in f.retained_sources if v in ('B','R','P')],active_modalities=list(f.modalities),relation=f.relation,scene_rasters=['LC','DEM'] if f.scene_raster else [],entity_environmental_sources=['LC','DEM'] if 'environmental' in f.modalities else [])
  value.update(scene_dimension=256,contrastive_dimension=256,masking='none' if name=='RM' else 'retained_and_available_modalities_only')
  dest=out/name/'component_contract.json'
  if dest.exists():assert json.loads(dest.read_text())==value
  else:save_json(dest,value,True)

def prepare():
 from ablation8_models import ALIASES,NEW
 c=config();out=Path(c['output_root']);out.mkdir(parents=True,exist_ok=True)
 p=out/'inputs.json'
 if p.exists():check_sources();return str(p)
 parent=Path(c['parent_study'])
 assert json.loads((parent/'final_verification.json').read_text())['status']=='PASS'
 idx=pd.read_csv(parent/'scene_ids.csv');assert len(idx)==idx.scene_id.nunique()==9000
 write_component_contracts(out)
 import shutil
 shutil.copyfile(parent/'scene_ids.csv',out/'scene_ids.csv')
 provenance={}
 for name,old in ALIASES.items():
  src=parent/old;dest=out/name;dest.mkdir(exist_ok=True)
  selected=json.loads((src/'selected.json').read_text());meta=json.loads((src/'embeddings.json').read_text())
  assert sha(selected['checkpoint'])==selected['sha256']
  assert sha(src/'embeddings.npy')==meta['sha256']
  assert sha(parent/'scene_ids.csv')==meta['scene_ids_sha256']
  (dest/'embeddings.npy').symlink_to(src/'embeddings.npy')
  save_json(dest/'selected.json',dict(selected,model=name,mode='verified_parent_reuse',historical_model=old,parent_selected=str(src/'selected.json'),parent_selected_sha256=sha(src/'selected.json')),True)
  save_json(dest/'embeddings.json',dict(meta,model=name,path=str(dest/'embeddings.npy'),scene_ids=str(out/'scene_ids.csv'),parent_manifest=str(src/'embeddings.json')),True)
  save_json(dest/'effective_configuration.json',dict(model=name,historical_model=old,parent_configuration=json.loads((src/'effective_configuration.json').read_text()),parent_configuration_sha256=sha(src/'effective_configuration.json')),True)
  provenance[name]={str(src/f):sha(src/f) for f in ('selected.json','embeddings.json','effective_configuration.json')}
 for name in NEW:
  r,roots,reuse=parameters(name);save_json(out/name/'effective_configuration.json',dict(name=name,routed=r,reuse=None),True)
 for key in ('acceptance.json','production_cache_manifest.json','canonical_cache_plan.json'):
  assert sha(Path(c['prepared_cache'])/key)==sha(Path(c['canonical_cache'])/key)
 save_json(p,dict(time=stamp(),config=c,parent_provenance=provenance,sources=sources(),user_authority='2026-11-19 eight-model extension; immutable five-model reuse'),True)
 return str(p)

def launch(mode,name):
 check_sources();c=config();assert name in c['training_order'];out=Path(c['output_root'])/name;marker=out/('smoke.json' if mode=='smoke' else 'selected.json')
 if marker.exists():return str(marker)
 logroot=Path(c['log_root']);logroot.mkdir(parents=True,exist_ok=True)
 log=logroot/f'{time.time_ns()}_{name}_{mode}.log'
 env=os.environ.copy();env.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1',NCCL_P2P_DISABLE='1',NCCL_IB_DISABLE='1',CUDA_VISIBLE_DEVICES='0,1')
 with gpu_locks(),log.open('x') as f:
  command=[sys.executable,'-m','torch.distributed.run','--standalone','--nproc_per_node=2',str(ROOT/'scripts/ablation8_worker.py'),mode,name]
  save_json(out/'launcher.json',dict(command=command,log=str(log),started=stamp(),mode=mode))
  subprocess.run(command,cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT,check=True)
 assert marker.exists();return str(marker)

def infer(name):
 from ablation8_models import encoder,original_batch,encoder_input
 from training_support import to_device
 from model_data import build_vocabulary,validate_vocabulary_contract
 from retrieval_geometry import GeometryReader
 c=config();root=Path(c['output_root']);out=root/name;marker=out/'embeddings.json'
 if marker.exists():return str(marker)
 check_sources();selected=json.loads((out/'selected.json').read_text());assert sha(selected['checkpoint'])==selected['sha256']
 routed,roots,old=parameters(name);s10=Path(c['s10_root']);original=json.loads((s10/'original_inputs/manifest.json').read_text())
 scene_ids=pd.read_csv(root/'scene_ids.csv').scene_id.tolist();assert scene_ids==[r['scene_id'] for r in original['body']['samples']]
 vocab=build_vocabulary(roots['categories']);device=torch.device('cuda:0');torch.set_num_threads(1)
 os.environ['CUBLAS_WORKSPACE_CONFIG']=':4096:8';torch.use_deterministic_algorithms(True);torch.backends.cuda.matmul.allow_tf32=False;torch.backends.cudnn.allow_tf32=False;torch.backends.cudnn.benchmark=False
 gm=None
 if name in ('FM','VM-all','VM-all-context','VM-geographic','VM-geographic-context'):
  gm=GeometryReader(s10/'geometry_features/manifest.json',original,routed['model']['model']['geometry'],dict(device='cuda:0',inference_seed=20260916,batch_size=1))
 hashes={x['path']:x['sha256'] for x in original['files']}
 with gpu_locks(),torch.inference_mode():
  m=encoder(routed['model'],validate_vocabulary_contract(vocab),name).to(device);cp=torch.load(selected['checkpoint'],map_location='cpu',weights_only=False);m.load_state_dict(cp['online_model']);del cp;m.eval()
  vectors=[]
  for i,sid in enumerate(scene_ids):
   file=s10/'original_inputs'/f'{sid}.pt';assert sha(file)==hashes[file.name]
   sample=torch.load(file,map_location='cpu',weights_only=False);assert sample['scene_id']==sid and sample['view_id']=='original'
   b,meta=original_batch(sample,name,vocab);g=None if gm is None else tuple(x.to(device) for x in gm.get(sample))
   z=m(to_device(encoder_input(b,name),device),g)['scene_embedding'];assert z.shape==(1,256) and torch.isfinite(z).all() and z.norm()>0
   vectors.append(torch.nn.functional.normalize(z,dim=1).cpu().numpy()[0])
   if i%100==0:save_json(out/'inference_status.json',dict(completed=i,total=9000,time=stamp()))
 x=np.stack(vectors);assert x.shape==(9000,256);stage=out/'embeddings.stage.npy';np.save(stage,x);assert np.array_equal(np.load(stage),x);os.rename(stage,out/'embeddings.npy')
 unique_rows,counts=np.unique(x,axis=0,return_counts=True)
 if old:
  oldvec=np.load(s10/'embeddings'/old['configuration_id']/'vectors.npy');assert np.allclose(x,oldvec,atol=1e-6,rtol=1e-5)
 save_json(marker,dict(model=name,path=str(out/'embeddings.npy'),sha256=sha(out/'embeddings.npy'),scene_ids=str(root/'scene_ids.csv'),scene_ids_sha256=sha(root/'scene_ids.csv'),shape=list(x.shape),dtype=str(x.dtype),unique_embedding_rows=len(unique_rows),duplicate_rows_beyond_first=len(x)-len(unique_rows),largest_exact_duplicate_group=int(counts.max()),checkpoint=selected,implementation_sha256=sha(Path(__file__)),representation='normalized online scene_embedding before contrastive head',augmentation=False,masking=False,time=stamp()),True)
 return str(marker)
