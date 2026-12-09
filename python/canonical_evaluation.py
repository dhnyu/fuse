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
    if not 0<cfg['query_count']<=len(ids) or not 0<cfg['top_k']<len(ids):raise ValueError('Invalid query count or Top-K')
    rows = []; standard_rows=[]
    for i in range(min(cfg['query_count'], len(ids))):
        if i % 128 == 0:
            block = x[i:min(i+128,len(ids))] @ x.T
        scores = block[i % 128].copy()
        standard=np.arange(len(ids))!=i
        standard_candidates=np.flatnonzero(standard)
        standard_order=np.lexsort((np.asarray(ids)[standard_candidates],-scores[standard_candidates]))[:cfg['top_k']]
        standard_rows.append(dict(query=ids[i],scene_ids=[ids[j] for j in standard_candidates[standard_order]],scores=scores[standard_candidates[standard_order]].tolist()))
        eligible = np.linalg.norm(centers-centers[i], axis=1) >= cfg['nonlocal_m']
        eligible[i] = False
        candidates = np.flatnonzero(eligible)
        if len(candidates)<cfg['top_k']:raise ValueError('Insufficient eligible non-local candidates')
        order = np.lexsort((np.asarray(ids)[candidates], -scores[candidates]))[:cfg['top_k']]
        rows.append(dict(query=ids[i], scene_ids=[ids[j] for j in candidates[order]], scores=scores[candidates[order]].tolist()))
    validation = 'not baseline configuration'
    if cfg['nonlocal_m']==2000 and cfg['top_k']==10 and request.get('validate_reference',True):
        name=adopted['binding']['model']
        reference=pd.read_parquet(Path(result['scene_ids']).parent/'analysis'/f'{name}_nonlocal_top10.parquet')
        for row in rows:
            expected=reference[reference.query_scene_id==row['query']].sort_values('rank').candidate_scene_id.tolist()
            if row['scene_ids']!=expected:
                raise ValueError('Historical retrieval ranking mismatch: '+name+' '+row['query'])
        validation='exact historical nonlocal Top-10 scene IDs'
    binding = dict(parent=sha(request['adopted']), retrieval=cfg, source=sha(__file__))
    return publish(request['output_root'], 'retrieval', binding, dict(rows=rows,standard_rows=standard_rows,validation=validation))


def outputs(request):
    """Small pilot score figure and ranked CSV; does not manage Inspector service."""
    import csv,html
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from canonical_identity import identity
    source=json.loads(Path(request['retrieval']).read_text());rows=source['result']['rows']
    binding=dict(retrieval=sha(request['retrieval']),visualization=request['visualization'],sources=request.get('implementation'))
    root=Path(request['output_root'])/'outputs'/identity(binding);root.mkdir(parents=True,exist_ok=True)
    table=root/'retrieval.csv'
    with table.open('w',newline='') as f:
        writer=csv.writer(f);writer.writerow(['query','rank','scene_id','score'])
        for row in rows:
            for rank,(sid,score) in enumerate(zip(row['scene_ids'],row['scores']),1):writer.writerow([row['query'],rank,sid,score])
    fig,ax=plt.subplots();palette=plt.get_cmap(request['visualization']['palette'])
    for i,row in enumerate(rows):ax.plot(range(1,len(row['scores'])+1),row['scores'],color=palette(i/max(1,len(rows)-1)))
    ax.set(xlabel='Retrieval rank',ylabel='Cosine similarity',title='Prepared-data pilot; original scenes')
    fig.savefig(root/'retrieval.png');plt.close(fig)
    (root/'index.html').write_text('<!doctype html><meta charset="utf-8"><title>FUSE pilot</title><h1>Prepared-data pilot retrieval</h1><img src="retrieval.png" alt="cosine similarity by rank"><p><a href="retrieval.csv">Ranked results CSV</a></p>')
    return publish(request['output_root'],'outputs',binding,dict(scope='pilot diagnostic outputs, not dissertation MC1–MC8 or existing Inspector bundle',files=[dict(path=str(p),sha256=sha(p)) for p in (table,root/'retrieval.png',root/'index.html')]))
