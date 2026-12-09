"""Isolated ten-model lifecycle; preserves established 3.5 objective/selection.

Inputs immutable P1/P3/P4/P5/prepared tensors. Outputs only study root. Two GPU
ranks, one thread/rank; no old scientific authority is rewritten or bypassed.
"""
import copy,datetime,hashlib,json,os,random,time
from pathlib import Path
import numpy as np,pandas as pd,torch,yaml
import torch.distributed as dist
from torch.nn.parallel import DistributedDataParallel as DDP
from ablation10_models import NAMES,encoder,MomentumModel,assemble,mask,encoder_input
from model_data import build_vocabulary,validate_vocabulary_contract
from training_prepared_cache import ProductionPreparedData
from training_runtime_inputs import SceneCenterIndex
from training_geometry_cache import GeometryCacheReader
from training_configuration import materialize_hyperparameter_configuration,ExactScheduler
from training_worker import configure_process,selected_pair,all_gather_tensor,retrieval_rank_diagnostics
from training_support import empty_queue,enqueue,local_infonce_sum,to_device,state_content_digest
from rotating_padding_sampler import rotating_padding_state,logical_groups
from training_finalization import evaluate_selection_candidate,qualifies_patience_reset
ROOT=Path(__file__).resolve().parents[1]

def config():return yaml.safe_load((ROOT/'config/ablation10.yml').read_text())
def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for x in iter(lambda:f.read(8<<20),b''):h.update(x)
 return h.hexdigest()
def save_json(path,value,exclusive=False):
 path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
 if exclusive and path.exists():raise FileExistsError(path)
 tmp=path.with_name(path.name+f'.{os.getpid()}.tmp');tmp.write_text(json.dumps(value,indent=2,allow_nan=False)+'\n');os.replace(tmp,path)
def stamp():return datetime.datetime.now().astimezone().isoformat()
def sources():
 # Include transitive implementation modules; never include model/data payloads.
 paths=sorted(p for p in (ROOT/'python').glob('*.py') if not p.name.startswith(('ablation10_analysis','ablation10_pipeline','ablation10_figures')))+[ROOT/'config/ablation10.yml',ROOT/'config/model_inputs.yml',ROOT/'config/training.yml']
 return {str(p.relative_to(ROOT)):sha(p) for p in paths}
def check_sources():
 p=Path(config()['output_root'])/'inputs.json';j=json.loads(p.read_text())
 if j['sources']!=sources():raise RuntimeError('implementation changed after study binding; use a new study root')
 return j

def parameters(name):
 c=config();s10=Path(c['s10_root']);j=json.loads((s10/'model_manifest.json').read_text())['body']
 old=c['reuse'].get(name);record=next(x for x in j['models'] if x['configuration_id']==(old or 'cmp_FM'))
 row=copy.deepcopy(record['scientific_configuration']['content'])
 if old is None:row.update(configuration_id=c.get('configuration_ids',{}).get(name,c['new_configuration_prefix']+name),model_family=name)
 routed=materialize_hyperparameter_configuration(row,yaml.safe_load((ROOT/'config/training.yml').read_text()),yaml.safe_load((ROOT/'config/model_inputs.yml').read_text()))
 assert routed['model']['model']['d']==routed['model']['model']['d_c']==256
 return routed,j['roots'],record if old else None

def load_values(name, verify_payloads=False):
 c=config();r,roots,reuse=parameters(name);cache=Path(c['prepared_cache']);base=yaml.safe_load((ROOT/'config/training.yml').read_text())
 data=ProductionPreparedData(cache,'main_1.0x',8,verify_payloads=verify_payloads)
 vocab=build_vocabulary(roots['categories'])
 return dict(family=name,config=r['training'],model_config=r['model'],data=data,
             scene_centers=SceneCenterIndex.from_current_contract(base,c['canonical_cache']),
             vocabulary=vocab,vocabulary_sizes=validate_vocabulary_contract(vocab),
             geometry_cache=GeometryCacheReader(cache/'geometry/geometry_cache_manifest.json',4*1024**3) if name in ('FM','VM-all','VM-all-context','VM-geographic','VM-geographic-context','vm_all_semantic_context','fm_semantic_context') else None,
             reuse=reuse)

def initialize(name):
 v=load_values(name);rank=int(os.environ['LOCAL_RANK']);device=configure_process(v['config'],rank)
 dist.init_process_group('nccl',device_id=device,timeout=datetime.timedelta(minutes=20))
 model=MomentumModel(v['model_config'],v['vocabulary_sizes'],name).to(device)
 return v,rank,device,model

def validation(model,v,device,rank,epoch,limit=None):
 model.eval();scenes=v['data'].validation_scenes
 if limit:scenes=scenes[:limit]
 records=[('validation_query',s,i) for s in scenes for i in (0,1)]+[('validation_gallery',s,None) for s in scenes]
 local=list(enumerate(records))[rank::2];vectors=[];indices=[]
 with torch.inference_mode():
  for start in range(0,len(local),8):
   sel=local[start:start+8];b,g=assemble(v,[r for _,r in sel]);x=to_device(encoder_input(b,v['family']),device)
   g=None if g is None else tuple(t.to(device) for t in g)
   z=model(x,g)['scene_embedding'];assert torch.isfinite(z).all() and (z.norm(dim=1)>0).all()
   vectors.append(torch.nn.functional.normalize(z,dim=1));indices.extend(i for i,_ in sel)
 z=all_gather_tensor(torch.cat(vectors));ix=all_gather_tensor(torch.tensor(indices,device=device));z=z[torch.argsort(ix)].cpu()
 assert sorted(ix.cpu().tolist())==list(range(len(records)))
 n=len(scenes);sim=z[:2*n]@z[2*n:].T;pos=torch.arange(n).repeat_interleave(2)
 loss=torch.nn.functional.cross_entropy(sim/v['config']['objective']['contrastive_temperature'],pos)
 positive=sim[torch.arange(2*n),pos];other=sim.clone();other[torch.arange(2*n),pos]=-torch.inf
 result=dict(completed_epoch=epoch,validation_retrieval_loss=float(loss),mean_source_separation_margin=float((positive-other.max(1).values).mean()),**retrieval_rank_diagnostics(sim,pos),query_count=2*n,gallery_count=n)
 model.train();return result

def update(ddp,model,v,optimizer,scheduler,queue,device,rank,epoch,batch_index):
 groups=logical_groups(rotating_padding_state(v['data'].training_scenes,v['config']['training']['root_seed'],epoch-1),32)
 local=groups[batch_index][rank*16:(rank+1)*16]
 pairs=[selected_pair(s,v['data'].views[s],v['config'],epoch) for s in local]
 optimizer.zero_grad(set_to_none=True);online=[];keys=[];meta=None
 for role in (0,1):
  b,g=assemble(v,[('training',s,p[role]) for s,p in zip(local,pairs)])
  a=mask(b,v['family'],v['config'],epoch,role,rank)
  x=to_device(encoder_input(b,v['family']),device);g=None if g is None else tuple(t.to(device) for t in g)
  online.append(ddp(x,g,None,None if a is None else a.to(device))['contrastive_embedding'])
  with torch.no_grad():keys.append(model.target(x,g)['contrastive_embedding'])
  if meta is None:meta=(b['scene_center_5186'].to(device),b['scene_numeric_ids'].to(device))
 gathered=all_gather_tensor(torch.stack(keys,1));centers=all_gather_tensor(meta[0]);ids=all_gather_tensor(meta[1])
 total,n=local_infonce_sum(*online,gathered[:,0],gathered[:,1],meta[0],centers,meta[1],ids,queue,v['config']['objective']['contrastive_temperature'],v['config']['objective']['negative_exclusion_distance_m'])
 count=torch.tensor(n,device=device);dist.all_reduce(count);loss=total*2/int(count)
 lr=scheduler.set_for_next_update();loss.backward()
 missing=[name for name,p in model.online.named_parameters() if p.grad is None]
 if missing:raise RuntimeError('unused trainable parameters: '+str(missing))
 norm=torch.nn.utils.clip_grad_norm_(model.online.parameters(),1.,error_if_nonfinite=True)
 if not torch.isfinite(loss):raise FloatingPointError('nonfinite loss')
 optimizer.step();scheduler.advance();model.update_target(v['config']['ema']['coefficient'])
 enqueue(queue,gathered.reshape(-1,256),ids[:,None].expand(-1,2).reshape(-1),centers[:,None,:].expand(-1,2,-1).reshape(-1,2))
 mean=loss.detach();dist.all_reduce(mean);mean/=2
 return dict(epoch=epoch,batch_index=batch_index,update=scheduler.completed_updates,loss=float(mean),learning_rate=lr,gradient_norm=float(norm),queue_count=int(queue['valid_count']))

def rng():return dict(python=random.getstate(),numpy=np.random.get_state(),torch=torch.get_rng_state(),cuda=torch.cuda.get_rng_state())
def restore_rng(r):
 random.setstate(r['python']);np.random.set_state(r['numpy']);torch.set_rng_state(r['torch']);torch.cuda.set_rng_state(r['cuda'])

def worker(name,mode):
 binding=check_sources();c=config();root=Path(c['output_root'])/name;root.mkdir(parents=True,exist_ok=True)
 v,rank,device,model=initialize(name)
 try:
  if mode=='reuse':
   record=v['reuse'];assert record is not None and sha(record['payload'])==record['payload_sha256']
   cp=torch.load(record['payload'],map_location='cpu',weights_only=False);model.online.load_state_dict(cp['online_model'],strict=True)
   assert cp['configuration_identity']==record['scientific_configuration']['content_sha256']
   epoch=json.loads(Path(record['payload']).with_name('checkpoint_manifest.json').read_text())['completed_epoch']
   result=validation(model.online,v,device,rank,epoch)
   # Full original validation recomputed with the new explicit input boundary.
   previous=next(e for e in cp['validation_trace'] if e['completed_epoch']==epoch)
   for k in ('validation_retrieval_loss','mean_source_separation_margin','MRR','HIT@1','HIT@5','HIT@10'):
    if k in previous and abs(result[k]-previous[k])>1e-5:raise RuntimeError('reuse validation differs: '+k)
   if rank==0:save_json(root/'selected.json',dict(model=name,mode='verified_reuse',checkpoint=record['payload'],sha256=record['payload_sha256'],source_record=record,validation=result,seed=v['config']['training']['root_seed'],time=stamp()),True)
   return
  optimizer=torch.optim.AdamW(model.online.parameters(),lr=.001,weight_decay=v['config']['optimizer']['weight_decay'],betas=tuple(v['config']['optimizer']['betas']),eps=v['config']['optimizer']['eps'])
  scheduler=ExactScheduler(optimizer,.001);queue=empty_queue(device,8192,256)
  start=1;best=None;wait=0;history=[]
  if mode=='train':
   cps=sorted(root.glob('epoch_*.pt'))
   if cps:
    cp=torch.load(cps[-1],map_location='cpu',weights_only=False)
    if cp['source_binding']!=binding['sources']:
     origin=binding.get('resume_sources',{}).get(name)
     if not origin or sha(cps[-1])!=origin['checkpoint_sha256'] or cp['source_binding']!=origin['source_binding']:raise RuntimeError('resume code mismatch')
    if cp['config']!=v['config']:raise RuntimeError('resume training configuration changed')
    model.online.load_state_dict(cp['online_model']);model.target.load_state_dict(cp['ema_model']);optimizer.load_state_dict(cp['optimizer'])
    scheduler=ExactScheduler(optimizer,.001,cp['update']);queue=to_device(cp['queue'],device);best=cp['best'];wait=cp['patience'];history=cp['validation_history'];start=cp['epoch']+1;restore_rng(cp['rng'][rank])
  ddp=DDP(model.online,device_ids=[rank],find_unused_parameters=False,bucket_cap_mb=50)
  t0=time.monotonic()
  if mode=='smoke':
   trace=[update(ddp,model,v,optimizer,scheduler,queue,device,rank,1,i) for i in range(2)]
   result=validation(model.online,v,device,rank,1,limit=16)
   hashes=[None]*2;dist.all_gather_object(hashes,state_content_digest(queue));assert hashes[0]==hashes[1]
   if rank==0:save_json(root/'smoke.json',dict(status='PASS',trace=trace,validation=result,queue_synchronized=True,elapsed_seconds=time.monotonic()-t0,max_memory_bytes=torch.cuda.max_memory_allocated(),time=stamp()),True)
   return
  assert mode=='train' and (root/'smoke.json').exists()
  if wait<4:
   for epoch in range(start,201):
    for i in range(76):
     event=update(ddp,model,v,optimizer,scheduler,queue,device,rank,epoch,i)
     if rank==0:
      event.update(time=stamp(),elapsed_seconds=time.monotonic()-t0)
      with (root/'training.jsonl').open('a') as f:f.write(json.dumps(event)+'\n')
      if i%5==0:save_json(root/'status.json',dict(state='TRAINING',**event))
    if epoch%5:continue
    result=validation(model.online,v,device,rank,epoch);history.append(result)
    selected,_=evaluate_selection_candidate(result,best,1e-4);reset=qualifies_patience_reset(result,best,1e-4)
    wait=0 if reset else wait+1
    if selected:best=dict(result,checkpoint=str(root/f'epoch_{epoch:03d}.pt'))
    all_rng=[None]*2;dist.all_gather_object(all_rng,rng())
    if rank==0:
     dest=root/f'epoch_{epoch:03d}.pt';assert not dest.exists()
     cp=dict(online_model=model.online.state_dict(),ema_model=model.target.state_dict(),optimizer=optimizer.state_dict(),queue=queue,update=scheduler.completed_updates,epoch=epoch,best=best,patience=wait,validation_history=history,rng=all_rng,source_binding=binding['sources'],model=name,config=v['config'])
     tmp=dest.with_suffix('.stage');torch.save(cp,tmp);os.rename(tmp,dest)
     save_json(root/'validation_history.json',history);save_json(root/'status.json',dict(state='VALIDATED',epoch=epoch,patience=wait,best=best,time=stamp()))
    dist.barrier()
    if wait>=4:break
  assert best is not None
  if rank==0:
   save_json(root/'selected.json',dict(model=name,mode='new_training',checkpoint=best['checkpoint'],sha256=sha(best['checkpoint']),validation={k:v for k,v in best.items() if k!='checkpoint'},seed=v['config']['training']['root_seed'],stopped_epoch=history[-1]['completed_epoch'],resume_origin=binding.get('resume_sources',{}).get(name),time=stamp()),True)
   save_json(root/'status.json',dict(state='COMPLETE',selected=best,time=stamp()))
 finally:dist.destroy_process_group()
