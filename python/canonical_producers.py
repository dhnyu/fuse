"""Actual bounded P4 producer using the unchanged accepted augmentation kernel."""
import json,tempfile
from pathlib import Path
import pyarrow as pa
import pyarrow.parquet as pq
import yaml
from canonical_identity import sha,identity,publish
import augmentation_bank as p4


def bank(request):
    p4.initialize_worker()
    cfg=request['config']; aug=cfg['augmentation']
    spec=json.loads(Path(aug['plan']).read_text())
    if sha(spec['parent_tar'])!=spec['parent_tar_sha256']:raise ValueError('P3 checksum mismatch')
    profile=next(p for p in yaml.safe_load(Path('config/p4_deterministic_augmentation.yml').read_text())['profiles'] if p['profile_id']==aug['profile'])
    if not 1<=aug['views']<=16 or aug['scenes']<1:raise ValueError('Invalid bounded augmentation budget')
    binding=dict(parent=sha(spec['parent_tar']),resources=sha(spec['resources_path']),profile=profile,views=aug['views'],scene_ids=spec['scene_ids'][:aug['scenes']],sources=request.get('implementation'))
    if request.get('observations'):
        original=json.loads(Path(request['observations']).read_text())
        if binding['scene_ids']!=original['result']['training_ids']:raise ValueError('Bank selection differs from observations')
        binding['observations']=sha(request['observations'])
    root=Path(cfg['output_root'])/'augmentation'/identity(binding);root.mkdir(parents=True,exist_ok=True)
    resources=json.loads(Path(spec['resources_path']).read_text());resources.update(cache_id=spec['cache_id'],implementation_hash=spec['implementation_hash'])
    collected={key:[] for key in p4.PARQUET_SCHEMAS}
    with tempfile.TemporaryDirectory(prefix='fuse-p4-') as tmp:
        p4.extract_parent(Path(spec['parent_tar']),Path(tmp));tables=p4.read_scene_tables(Path(tmp))
        for sid in binding['scene_ids']:
            scene=p4.scene_data(tables,sid)
            for view in range(aug['views']):
                result=p4.augment_scene(scene,profile,resources,view)
                # Same original kernel, repeated same seed: independent regeneration.
                repeated=p4.augment_scene(scene,profile,resources,view) if request.get('regenerate',True) else result
                for key,schema in p4.PARQUET_SCHEMAS.items():
                    left=pa.Table.from_pylist(result[key],schema=schema)
                    right=pa.Table.from_pylist(repeated[key],schema=schema)
                    if not left.equals(right):raise ValueError('Non-deterministic bank '+key)
                    collected[key].extend(result[key])
    paths=[]
    for key,schema in p4.PARQUET_SCHEMAS.items():
        path=root/(key+'.parquet');table=pa.Table.from_pylist(collected[key],schema=schema)
        if not path.exists():
            stage=root/(key+'.stage.parquet');pq.write_table(table,stage,compression='zstd');stage.rename(path)
        elif not pq.read_table(path).equals(table):raise ValueError('Bank payload collision')
        paths.append(dict(path=str(path),sha256=sha(path),rows=len(table)))
    return publish(cfg['output_root'],'bank',binding,dict(files=paths,candidates=len(collected['candidates']),scope='actual P3 parent subset; fresh view generation with frozen training resources',same_seed_regeneration=request.get('regenerate',True)))


def descriptors(request):
    """Independent 22-descriptor regeneration from accepted geographic observations."""
    import s11_descriptors as d
    cfg=request['config'];count=cfg['descriptors']['scenes']
    authority=cfg['descriptors']
    for source,checksum in authority['sources'].items():
        if sha(source)!=checksum:raise ValueError('Current descriptor authority changed: '+source)
    # Current Appendix C is explicitly pinned. Historical source-path locks are
    # retained as lineage; observation/contract hashes remain fully enforced.
    context=d.configuration(verify_dissertation=False)
    _,lock,execution=context
    gallery=d.read_json(lock['parents']['gallery']['path'])['body']['rows']
    index=d.p3_index(context);ids=sorted(r['scene_id'] for r in gallery)[:count]
    if request.get('observations'):
        ids=json.loads(Path(request['observations']).read_text())['result']['evaluation_ids']
    groups={}
    for sid in ids:
        row=index[sid];path=str(Path(execution['p3_root'])/'shards'/row['branch_id']/row['payload_filename'])
        group=groups.setdefault(path,dict(path=path,sha256=row['payload_sha256'],scene_ids=[]));group['scene_ids'].append(sid)
    binding=dict(scene_ids=ids,parents={p:spec['sha256'] for p,spec in groups.items()},sources=request.get('implementation'),current_authority=authority,historical_authority=lock['dissertation_commit'])
    records=[]
    for spec in groups.values():
        with tempfile.TemporaryDirectory(prefix='fuse-descriptors-') as tmp:records.extend(d.extract_records(spec,tmp,context))
    if any(len(r['descriptors'])!=22 for r in records):raise ValueError('Descriptor count mismatch')
    import numpy as np
    baseline=Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/s11_representation/df3b397b64b6aeebde547b2e/descriptor_acceptance/accepted/descriptors.parquet')
    reference={r['scene_id']:r for r in pq.read_table(baseline,filters=[('scene_id','in',ids)]).to_pylist()}
    maximum=0.;exact=0;comparisons=0
    for record in records:
        for name,value in record['descriptors'].items():
            actual=value['value'];expected=reference[record['scene_id']][name];comparisons+=1
            if actual is None or expected is None:
                if actual is not None or expected is not None:raise ValueError('Descriptor null mismatch')
                exact+=1;continue
            a=np.asarray(actual);b=np.asarray(expected)
            delta=float(np.max(np.abs(a-b)));maximum=max(maximum,delta)
            exact+=int(np.array_equal(a,b))
            if not np.allclose(a,b,atol=1e-12,rtol=0):raise ValueError('Descriptor mismatch '+name)
    binding['reference_sha256']=sha(baseline)
    return publish(cfg['output_root'],'descriptors',binding,dict(records=records,regression=dict(comparisons=comparisons,exact=exact,max_absolute_difference=maximum,atol=1e-12,rtol=0),scope='original evaluation observations; no checkpoint/training dependencies'))
