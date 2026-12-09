"""Thesis 3.2–3.5: bounded adapter from actual P3 observations and fresh P4 deltas.

The official training population/resources stay frozen: this is a subset of the
same release, not a newly sampled dataset or a fitted preprocessing contract.
Validation queries retain their accepted P5 provenance. No training tensor is
read from the historical prepared cache.
"""
import json
from pathlib import Path
import pyarrow.parquet as pq
import torch
import yaml
from canonical_identity import sha, identity, publish


def roots():
    return yaml.safe_load(Path('config/training_controller.yml').read_text())['roots']


class ObservationCatalog:
    def __init__(self):
        self.root = Path(roots()['p3'])
        indices = list((self.root/'index').glob('*/scene_to_shard.parquet'))
        if len(indices) != 1: raise ValueError('Ambiguous P3 index')
        self.index_path = indices[0]
        self.p3_by_scene = {r['scene_id']:r for r in pq.read_table(self.index_path).to_pylist()}
        self.checked = set()

    def p3_tar(self, sid):
        row = self.p3_by_scene[sid]
        path = self.root/'shards'/row['branch_id']/row['payload_filename']
        if path not in self.checked:
            if sha(path) != row['payload_sha256']: raise ValueError('P3 checksum mismatch')
            self.checked.add(path)
        return path, dict(row)


def observations(request):
    from retrieval_originals import OriginalReader
    cfg=request['config']; spec=json.loads(Path(cfg['augmentation']['plan']).read_text())
    count=cfg['augmentation']['scenes']
    if not 32 <= count <= len(spec['scene_ids']): raise ValueError('DDP requires >=32 distinct parent training scenes')
    if cfg['scene']['width_m'] != 500: raise ValueError('Accepted P3 observations have fixed 500 m windows; geographic rebuild required')
    ids=spec['scene_ids'][:count]
    population=validation_data().validation_scenes
    if not 2<=cfg['training']['validation_scenes']<=len(population):raise ValueError('Invalid fixed validation subset')
    val=population[:cfg['training']['validation_scenes']]
    cat=ObservationCatalog(); records=[]
    import tarfile,io
    with tarfile.open(cat.p3_tar(ids[0])[0]) as archive:
        rows=pq.read_table(io.BytesIO(archive.extractfile('raster/scene_raster_index.parquet').read())).to_pylist()
    evaluation=sorted(r['scene_id'] for r in rows if r['split']=='evaluation')[:cfg.get('evaluation_scenes',6)]
    if len(evaluation)!=cfg.get('evaluation_scenes',6):raise ValueError('Insufficient evaluation observations')
    with OriginalReader(cat) as reader:
        for sid in ids+val+evaluation:
            scene=reader.read(sid)
            expected='training' if sid in ids else 'validation' if sid in val else 'evaluation'
            if scene['split'] != expected: raise ValueError('Original split mismatch')
            if [scene['bounds'][2]-scene['bounds'][0],scene['bounds'][3]-scene['bounds'][1]] != [500,500]: raise ValueError('Window contract')
            records.append(dict(scene_id=sid,split=expected,center=list(scene['center']),parent=scene['parent'],entity_counts={t:sum(e['entity_type']==t for e in scene['entities']) for t in ('B','R','P')},raster_shapes={k:list(v.shape) for k,v in scene['rasters'].items()}))
    pins={str(cat.index_path):sha(cat.index_path),str(Path(cfg['augmentation']['plan'])):sha(cfg['augmentation']['plan'])}
    for sid in ids+val+evaluation:
        path,row=cat.p3_tar(sid);pins[str(path)]=row['payload_sha256']
    return publish(cfg['output_root'],'observations',dict(inputs=pins,training_ids=ids,validation_ids=val,evaluation_ids=evaluation,sources=request.get('implementation')),dict(records=records,training_ids=ids,validation_ids=val,evaluation_ids=evaluation,scope='accepted multimodal P3 geographic observations; no raw-source reconstruction'))


def prepare(request):
    from model_data import apply_delta,tensorize_scene,build_vocabulary
    from retrieval_originals import OriginalReader
    from training_family_inputs import check_sample
    original=json.loads(Path(request['observations']).read_text());bank=json.loads(Path(request['bank']).read_text())
    if bank['status']!='complete' or original['status']!='complete':raise ValueError('Incomplete producer')
    selected=original['result']; binding=dict(schema=1,observations=sha(request['observations']),bank=sha(request['bank']),sources=request.get('implementation'),resource_policy='frozen parent training resources; same release and split subset')
    r=roots();binding['resources']={r[k]:sha(r[k]) for k in ('categories','preprocessing')}
    legacy=validation_data(verify=True)
    cache=Path(yaml.safe_load(Path('config/ablation10.yml').read_text())['prepared_cache'])
    binding['fixed_validation']={str(cache/p):sha(cache/p) for p in ('acceptance.json','production_cache_manifest.json','canonical_cache_plan.json')}
    binding['validation_policy']='accepted fixed P5 query tensors only; original galleries freshly tensorized'
    tables={}
    for row in bank['result']['files']:
        if sha(row['path'])!=row['sha256']:raise ValueError('Fresh bank checksum mismatch')
        tables[Path(row['path']).stem]=pq.read_table(row['path'])
    candidates=tables['candidates'].to_pylist()
    if sorted(set(c['scene_id'] for c in candidates)) != sorted(selected['training_ids']):raise ValueError('Bank/original scene identity mismatch')
    root=Path(request['output_root'])/'prepared'/identity(binding);root.mkdir(parents=True,exist_ok=True)
    prep=json.loads(Path(r['preprocessing']).read_text());vocab=build_vocabulary(r['categories']);entries=[];regression=[]
    def save(sample,role,view,source):
        check_sample(sample)
        path=root/(identity(dict(role=role,scene=sample['scene_id'],view=view))+'.pt')
        if path.exists():
            compare(torch.load(path,weights_only=False),sample)
        else:
            stage=path.with_suffix('.stage.pt');torch.save(sample,stage);stage.replace(path)
        entries.append(dict(role=role,scene_id=sample['scene_id'],view=view,view_id=sample['view_id'],path=str(path),sha256=sha(path),source=source,entities=int(sample['entities']['local_entity_id'].numel())))
    cat=ObservationCatalog()
    import pyarrow.compute as pc
    with OriginalReader(cat) as reader:
        for sid in reader.ordered_ids(selected['training_ids']+selected['validation_ids']+selected['evaluation_ids']):
            scene=reader.read(sid);sample=tensorize_scene(scene,prep,vocab)
            if sid in selected['training_ids']:
                save(sample,'training_original',None,dict(observation=sha(request['observations'])))
                for candidate in (c for c in candidates if c['scene_id']==sid):
                    cid=candidate['candidate_id'];delta={key:tables[key].filter(pc.equal(tables[key]['candidate_id'],cid)).to_pylist() for key in ('removals','geometry','attributes','context','raster','relation_delta','topology','absorption')}
                    augmented=apply_delta(scene,delta,cid,candidate['profile_id'])
                    save(tensorize_scene(augmented,prep,vocab),'training',candidate['master_view_id'],dict(bank=sha(request['bank']),candidate_id=cid))
            elif sid in selected['evaluation_ids']:
                save(sample,'evaluation_original',None,dict(observation=sha(request['observations'])))
            else:
                compare(sample,legacy.sample('validation_gallery',sid,None))
                regression.append(dict(scene_id=sid,original_tensor_exact=True))
                save(sample,'validation_gallery',None,dict(observation=sha(request['observations'])))
                for view in (0,1):save(legacy.sample('validation_query',sid,view),'validation_query',view,dict(fixed_validation=binding['fixed_validation']))
    return publish(request['output_root'],'prepared_dataset',binding,dict(entries=entries,training_ids=selected['training_ids'],validation_ids=selected['validation_ids'],evaluation_ids=selected['evaluation_ids'],original_regression=regression,files=[dict(path=e['path'],sha256=e['sha256']) for e in entries],observations=request['observations'],bank=request['bank']))


def compare(a,b):
    """Exact decoded recursive tensor regression; no floating tolerance."""
    if isinstance(a,torch.Tensor):
        if a.dtype!=b.dtype or not torch.equal(a,b):raise ValueError('Prepared tensor mismatch')
    elif isinstance(a,dict):
        if set(a)!=set(b):raise ValueError('Prepared schema mismatch')
        for k in a:compare(a[k],b[k])
    elif isinstance(a,(list,tuple)):
        if len(a)!=len(b):raise ValueError('Prepared length mismatch')
        for x,y in zip(a,b):compare(x,y)
    elif a!=b:raise ValueError('Prepared value mismatch: '+str(a)[:80])


class FreshPreparedData:
    physical_training_role='training'
    def __init__(self,manifest):
        self.manifest=str(manifest);j=json.loads(Path(manifest).read_text())
        if j['status']!='complete':raise ValueError('Incomplete prepared dataset')
        self.result=j['result'];self.index={}
        for e in self.result['entries']:
            if sha(e['path'])!=e['sha256']:raise ValueError('Prepared payload checksum mismatch')
            key=(e['role'],e['scene_id'],e['view'])
            if key in self.index:raise ValueError('Duplicate prepared identity')
            self.index[key]=e
        self.training_scenes=self.result['training_ids'];self.validation_scenes=self.result['validation_ids']
        self.views={s:tuple(sorted(e['view'] for e in self.result['entries'] if e['role']=='training' and e['scene_id']==s)) for s in self.training_scenes}
        if len(self.training_scenes)<32 or any(len(v)<2 for v in self.views.values()):raise ValueError('Insufficient distinct training scenes/views')
        self.accesses=[]
    def sample(self,role,scene,view):
        row=self.index[(role,scene,view)]
        if sha(row['path'])!=row['sha256']:raise ValueError('Prepared payload checksum mismatch at consumption')
        sample=torch.load(row['path'],map_location='cpu',weights_only=False)
        expected_split='training' if role.startswith('training') else 'evaluation' if role=='evaluation_original' else 'validation'
        if sample['scene_id']!=scene or sample['view_id']!=row['view_id'] or sample['split']!=expected_split:raise ValueError('Prepared sample identity mismatch')
        self.accesses.append(dict(role=role,scene_id=scene,view=view,view_id=row['view_id'],sha256=row['sha256']))
        return sample


def input_files(cfg, stage="observations"):
    """File dependencies for subset originals and unchanged fixed validation."""
    r=roots();cat=ObservationCatalog();spec=json.loads(Path(cfg['augmentation']['plan']).read_text())
    data=validation_data()
    ids=spec['scene_ids'][:cfg['augmentation']['scenes']]+data.validation_scenes[:cfg['training']['validation_scenes']]
    files=[str(cat.index_path),cfg['augmentation']['plan']]
    files.extend(str(cat.p3_tar(s)[0]) for s in ids)
    if stage=='observations':return sorted(set(files))
    files=[r['categories'],r['preprocessing'],'config/training_controller.yml','config/ablation10.yml']
    cache=Path(yaml.safe_load(Path('config/ablation10.yml').read_text())['prepared_cache'])
    files.extend(str(cache/p) for p in ('acceptance.json','production_cache_manifest.json','canonical_cache_plan.json'))
    for sid in data.validation_scenes[:cfg['training']['validation_scenes']]:
        for role,view in [('validation_gallery',None),('validation_query',0),('validation_query',1)]:
            row=data.index[(role,sid,view)];files.append(str(cache/'prepared'/f"{int(row['global_index']):06d}.pt"))
    return sorted(set(files))


def validation_data(verify=False):
    from training_prepared_cache import ProductionPreparedData
    cache=yaml.safe_load(Path('config/ablation10.yml').read_text())['prepared_cache']
    return ProductionPreparedData(cache,'main_1.0x',8,verify_payloads=verify)
