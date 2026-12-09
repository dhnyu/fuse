import hashlib, json, os, sys
from pathlib import Path
from canonical_identity import sha, publish

def retrieval(request):
    import numpy as np
    import pandas as pd
    adopted = json.loads(Path(request['adopted']).read_text())
    result = adopted['result']
    x = np.load(result['embeddings'], allow_pickle=False)
    ids = pd.read_csv(result['scene_ids']).scene_id.astype(str).tolist()
    cfg = request['retrieval']
    # Full immutable gallery, bounded deterministic query subset. Non-local
    # eligibility uses original EPSG:5186 scene centers from accepted S10.
    centers = pd.read_csv(result['scene_ids'])[['center_x','center_y']].to_numpy()
    rows = []
    for i in range(min(cfg['query_count'], len(ids))):
        if i % 128 == 0:
            block = x[i:min(i+128,len(ids))] @ x.T
        scores = block[i % 128].copy()
        eligible = np.linalg.norm(centers-centers[i], axis=1) >= cfg['nonlocal_m']
        eligible[i] = False
        candidates = np.flatnonzero(eligible)
        order = np.lexsort((np.asarray(ids)[candidates], -scores[candidates]))[:cfg['top_k']]
        rows.append(dict(query=ids[i], scene_ids=[ids[j] for j in candidates[order]], scores=scores[candidates[order]].tolist()))
    validation = 'not baseline configuration'
    if cfg['nonlocal_m']==2000 and cfg['top_k']==10:
        name=adopted['binding']['model']
        reference=pd.read_parquet(Path(result['scene_ids']).parent/'analysis'/f'{name}_nonlocal_top10.parquet')
        for row in rows:
            expected=reference[reference.query_scene_id==row['query']].sort_values('rank').candidate_scene_id.tolist()
            if row['scene_ids']!=expected:
                raise ValueError('Historical retrieval ranking mismatch: '+name+' '+row['query'])
        validation='exact historical nonlocal Top-10 scene IDs'
    binding = dict(parent=sha(request['adopted']), retrieval=cfg, source=sha(__file__))
    return publish(request['output_root'], 'retrieval', binding, dict(rows=rows,validation=validation))
