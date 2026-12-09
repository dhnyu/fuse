"""Independent-process resume of a genuinely new geographic release, both ranks."""
import copy,json,sys
from pathlib import Path
import torch,yaml
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'python'))
from canonical_training import train,training_binding
from canonical_identity import local_sources,sha,identity
root=Path(sys.argv[1]);root.mkdir(parents=True,exist_ok=True)
cfg=yaml.safe_load(Path(sys.argv[2]).read_text());cfg['training']['seed']+=41
prepared=Path(sys.argv[3]).read_text().strip()
sources={p:sha(p) for p in local_sources(['canonical_training'])}
request=dict(config=dict(output_root=str(root/'resumed'),training=cfg['training']),prepared=prepared,mode='train',implementation=sources)
request['config']['training']['stop_after_epoch']=1
try:train(request)
except RuntimeError as e:
 if 'stopped incomplete' not in str(e):raise
else:raise AssertionError('Expected deliberate incomplete stop')
binding=training_binding(request);run=root/'resumed'/'training'/identity(binding)
assert not (run/'selected.json').exists() and (run/'rank0.pt').exists()
request['mode']='resume';request['config']['training']['stop_after_epoch']=None
selected=train(request)
reference=copy.deepcopy(request);reference['mode']='train';reference['config']['output_root']=str(root/'reference');other=train(reference)
def equal(a,b):
 if isinstance(a,torch.Tensor):return a.dtype==b.dtype and torch.equal(a,b)
 if isinstance(a,dict):return set(a)==set(b) and all(equal(a[k],b[k]) for k in a)
 if isinstance(a,(list,tuple)):return len(a)==len(b) and all(equal(x,y) for x,y in zip(a,b))
 if hasattr(a,'dtype'):
  import numpy as np
  return np.array_equal(a,b)
 return a==b
checks=[]
for rank in (0,1):
 a=torch.load(Path(selected).parent/f'rank{rank}.pt',weights_only=False);b=torch.load(Path(other).parent/f'rank{rank}.pt',weights_only=False)
 for key in ('online','target','optimizer','scheduler_state','queue','rng','update','epoch','wait'):
  assert equal(a[key],b[key]),(rank,key);checks.append(dict(rank=rank,state=key,exact=True))
(root/'result.json').write_text(json.dumps(dict(status='PASS',checks=checks,selected=selected,reference=other,resume_boundary='complete epoch',mid_epoch_bitwise_guarantee=False),indent=2))
