"""Independent native 24-byte decode -> canonical analysis rank index comparison."""
import json,sys
from pathlib import Path
import numpy as np,pandas as pd
rank_receipt=Path(sys.argv[1]);root=Path(sys.argv[2]);output=Path(sys.argv[3])
source=json.loads(rank_receipt.read_text())['result'];cfg=json.loads((root/'comparison.json').read_text());catalog=json.loads((root/'index.json').read_text());rows=[dict(zip(catalog['columns'],r)) for r in catalog['rows']];native_ids=[r['scene_id'] for r in rows]
# Canonical gallery is lexical scene-ID order; native UI retains its saved query order.
ids=sorted(native_ids);lookup={s:i for i,s in enumerate(ids)};native_to_canonical=np.array([lookup[s] for s in native_ids]);by={(r['model'],r['mode']):np.load(r['path']) for r in source['rankings']}
layout=np.dtype({'names':['candidate'],'formats':['<u2'],'offsets':[0],'itemsize':24});count=0
for mode in ('standard','nonlocal'):
 for chunk,shard in enumerate(cfg['shards'][mode]):
  values=np.fromfile(root/shard['path'],dtype=layout)['candidate'].reshape(100,len(cfg['models']),10)-1
  query=native_to_canonical[chunk*100:(chunk+1)*100]
  for i,model in enumerate(cfg['models']):
   assert np.array_equal(native_to_canonical[values[:,i,:]],by[model,mode][query]),(mode,chunk,model)
   count+=1000
assert count==1800000
output.write_text(json.dumps(dict(status='PASS',ranking_positions_exact=count,scope='full 10-model native Inspector vs canonical Standard/Non-local rankings'),indent=2))
