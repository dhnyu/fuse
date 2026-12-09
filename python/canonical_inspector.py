"""Bounded releases -> the existing native S10 Inspector manifests and consumer.
Uses tools/retrieval_inspector/viewer.py without a service or production deployment.
"""
import importlib.util,json,shutil
from pathlib import Path
import numpy as np,pandas as pd,pyarrow as pa,pyarrow.parquet as pq
from canonical_identity import sha,identity,publish
from canonical_dataset import verify_receipt,DatasetCatalog
from retrieval_originals import OriginalReader
from retrieval_render import render_scene
from retrieval_artifacts import publish as native,load


def dataset_inspector(request):
    release=verify_receipt(request['release'])['result'];emb=verify_receipt(request['embeddings'])['result'];ranking=verify_receipt(request['retrieval'])['result'];data=pd.read_csv(emb['scene_ids']);ids=data.scene_id.tolist()
    binding=dict(release=sha(request['release']),embeddings=sha(request['embeddings']),retrieval=sha(request['retrieval']),descriptors=sha(request['descriptors']),sources=request.get('implementation'))
    root=Path(request['output_root'])/'inspector'/identity(binding);root.mkdir(parents=True,exist_ok=True)
    base=dict(generation_id='release_'+identity(binding)[:24],runtime_id=identity(binding),scope='noncanonical_smoke')
    gallery=native(root/'gallery.json','gallery',dict(base,rows=data.to_dict('records')))
    gallery_id=load(gallery)['artifact_id'];model=emb['model']
    models=native(root/'models.json','models',dict(base,models=[dict(group='COMPARISON',configuration_id=model,model_id=model)]))
    models_id=load(models)['artifact_id'];queries=native(root/'queries.json','queries',dict(base,gallery_manifest_id=gallery_id,top_k=len(ranking['rows'][0]['scene_ids']),nonlocal_minimum_m=request['retrieval_config']['nonlocal_m'],rows=[dict(scene_id=s,query_id=s,query_index=i+1) for i,s in enumerate(ids)]))
    query_id=load(queries)['artifact_id'];renders=[]
    with OriginalReader(DatasetCatalog(release)) as reader:
        for sid in ids:renders.append(render_scene(reader.read(sid),sha(request['release']),root/'renders',width_m=release['width_m']))
    render_manifest=native(root/'renders.json','renders',dict(base,scenes=renders),[r['path'] for r in renders])
    center={r.scene_id:np.array([r.center_x,r.center_y]) for r in data.itertuples()};ranking_paths=[];record_count=0
    for mode,key in [('standard','standard_rows'),('nonlocal','rows')]:
        rows=[]
        for row in ranking[key]:
            for rank,(sid,score) in enumerate(zip(row['scene_ids'],row['scores']),1):rows.append(dict(query_id=row['query'],model_id=model,retrieval_mode=mode,rank=rank,gallery_scene_id=sid,similarity=score,geographic_distance_m=float(np.linalg.norm(center[sid]-center[row['query']]))))
        path=root/(mode+'.parquet');table=pa.Table.from_pylist(rows)
        if not path.exists():pq.write_table(table,path)
        elif not pq.read_table(path).equals(table):raise ValueError('Inspector rank collision')
        record_count+=len(rows);ranking_paths.append(native(root/(mode+'.json'),'rankings',dict(base,query_manifest_id=query_id,model_manifest_id=models_id,gallery_manifest_id=gallery_id),[path]))
    # Use the existing native consumer, including its binding/hash/rank checks.
    spec=importlib.util.spec_from_file_location('native_s10_viewer','tools/retrieval_inspector/viewer.py');viewer=importlib.util.module_from_spec(spec);spec.loader.exec_module(viewer)
    pages=viewer.pages(queries,models,ranking_paths,render_manifest,root/'pages')
    shutil.copyfile(request['descriptors'],root/'descriptors.json')
    np.save(root/'embeddings.npy',np.load(emb['embeddings']))
    (root/'metadata.json').write_text(json.dumps(dict(model=model,dataset_id=release['dataset_id'],source_release=request['release'],landcover_and_dem_archive=release['archive'],legend=dict(B='#667085',R='#e4a11b',P='#c83e63'),window_m=release['width_m'])))
    files=[dict(path=str(p),sha256=sha(p)) for p in sorted(root.rglob('*')) if p.is_file()]
    return publish(request['output_root'],'inspector_bundle',binding,dict(files=files,index=str(root/'pages/index.html'),native_consumer='tools/retrieval_inspector/viewer.py.pages',scene_count=len(ids),ranking_records=record_count,scope='native S10 bounded Inspector; not the full 10-model Composite C publication UI',server_started=False))
