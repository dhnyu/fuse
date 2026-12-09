"""Same-input ranking microbenchmark; no claim about full pipeline speedup."""
import json,time,resource,sys
from pathlib import Path
import numpy as np,pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'python'))
from ablation10_analysis import top_indices
root=Path('/mnt/hdd002/dhnyu/fusedata/experiments/ablation10_20261119')
x=np.load(root/'FM/embeddings.npy')[:128];xy=pd.read_csv(root/'scene_ids.csv')[['center_x','center_y']].to_numpy()[:128]
start=time.perf_counter();old=top_indices(x,xy)['nonlocal'][0];baseline=time.perf_counter()-start
start=time.perf_counter();scores=x@x.T;new=[]
for i in range(len(x)):
    eligible=np.linalg.norm(xy-xy[i],axis=1)>=2000;eligible[i]=False
    candidates=np.flatnonzero(eligible)
    order=np.lexsort((candidates,-scores[i,candidates]))[:10]
    new.append(candidates[order])
elapsed=time.perf_counter()-start
assert np.array_equal(old,np.asarray(new))
print(json.dumps(dict(scene_count=128,dimension=256,baseline_seconds=baseline,canonical_core_seconds=elapsed,exact_rank_match=True,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,scope='ranking core; historical function also computes standard ranks; times not equal-work pipeline speedup',io='inputs read once before timing',gpu='none',output_bytes=np.asarray(new).nbytes),indent=2))
