"""Decode the actual existing 24-byte native Inspector ranking contract."""
import hashlib,json,sys
from pathlib import Path
import numpy as np
root=Path(sys.argv[1]);cfg=json.loads((root/'comparison.json').read_text());receipt=json.loads((root/'build_receipt.json').read_text())
assert cfg['count']==9000 and cfg['record_bytes']==24 and len(cfg['models'])==10
assert receipt['validated_retrieval_rows']==1800000
layout=np.dtype({'names':['candidate','flags','cosine','distance','duplicate_eligible'],'formats':['<u2','<u2','<f4','<f8','<u2'],'offsets':[0,2,4,8,16],'itemsize':24})
rows=0
for mode in ('standard','nonlocal'):
 assert len(cfg['shards'][mode])==90
 for shard in cfg['shards'][mode]:
  data=(root/shard['path']).read_bytes();assert hashlib.sha256(data).hexdigest()==shard['sha256']
  values=np.frombuffer(data,dtype=layout).reshape(100,10,10)
  assert ((values['candidate']>=1)&(values['candidate']<=9000)).all()
  assert np.isfinite(values['cosine']).all() and np.isfinite(values['distance']).all()
  assert (values['cosine'][:,:,:-1]>=values['cosine'][:,:,1:]).all()
  if mode=='nonlocal':assert (values['distance']>=2000).all()
  rows+=values.size
assert rows==1800000
result=dict(status='PASS',native_ranking_rows_decoded=rows,record_bytes=24,models=10,queries=9000,server_started=False,browser_test='NOT RUN',schema='existing Composite C ten-model native ranking bundle')
(root.parent/'native_contract_validation.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result))
