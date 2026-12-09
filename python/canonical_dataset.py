"""Dissertation 3.1–3.5 / Appendices A,C: independent releases in existing P3 layout.
Numerical/P4 resources are fitted on training only. Semantic vocabulary is an
explicit frozen domain taxonomy; unseen categories fail the existing hard-OOV contract.
"""
import copy,io,json,os,shutil,tempfile,tarfile
from pathlib import Path
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import torch,yaml,zarr
from canonical_identity import identity,sha,publish
from canonical_prepared import roots
import augmentation_bank as p4


def verify_receipt(path):
    j=json.loads(Path(path).read_text())
    if j['status']!='complete':raise ValueError('Incomplete upstream dataset artifact')
    for f in j['result'].get('files',[]):
        if sha(f['path'])!=f['sha256']:raise ValueError('Dataset artifact checksum mismatch: '+f['path'])
    return j


def accept(request):
    cfg=request['config'];export=json.loads(Path(request['export']).read_text());base=Path(export['root'])
    if export['status']!='complete':raise ValueError('Incomplete geographic observations')
    rows=export['scenes'];width=cfg['width_m']
    allowed={'dataset_id','width_m','crs','study_area','centers','sampling','geometry_normalization_m','geometry','vocabulary_policy'}
    if set(cfg)-allowed:raise ValueError('Unknown dataset configuration')
    if cfg['sampling']['strategy']!='explicit_centers':raise ValueError('Only explicit scene centers/splits are implemented')
    if set(cfg.get('geometry',{}))-{'radial_frequencies','angular_orientations','minimum_radial_frequency','maximum_radial_frequency'}:raise ValueError('Unknown geometry setting')
    if cfg['crs']!=5186 or width not in (250,500):raise ValueError('Unsupported CRS/window')
    centers=[(r['xmin']+width/2,r['ymin']+width/2) for r in rows]
    if len(set(centers))!=len(rows) or len(set(r['scene_id'] for r in rows))!=len(rows):raise ValueError('Duplicate scene center/identity across splits')
    split={r['scene_id']:r['split'] for r in rows};counts={k:list(split.values()).count(k) for k in ('training','validation','evaluation')}
    if counts['training']<32 or counts['validation']<2 or counts['evaluation']<3:raise ValueError('Insufficient independent release splits')
    if set(split.values())!={'training','validation','evaluation'}:raise ValueError('Invalid split labels')
    pins={str(p):sha(p) for p in sorted(base.rglob('*')) if p.is_file()}
    binding=dict(schema='P3-bounded-release-v1',geographic_inputs=pins,dataset=cfg,source=request.get('implementation'))
    rid='dataset_'+identity(binding)[:24];root=Path(request['output_root'])/'datasets'/identity(binding)
    archive=root/'shards'/'release'/'scenes.tar';archive.parent.mkdir(parents=True,exist_ok=True)
    if not archive.exists():
        with tempfile.TemporaryDirectory(prefix='p3-',dir=root) as temporary:
            stage=Path(temporary)
            for name in ('vector','relations','topology'):
                shutil.copytree(base/name,stage/name,copy_function=os.link)
            (stage/'raster').mkdir()
            for name in ('scene_raster_index.parquet','object_raster_context.parquet'):os.link(base/'raster'/name,stage/'raster'/name)
            specs=[('scene_landcover.zarr', [('class_fraction','lc_composition',(22,100,100),'f4'),('valid_support_ratio','lc_valid_support_ratio',(100,100),'f4'),('valid_mask','lc_valid_mask',(100,100),'u1')]),('scene_dem.zarr',[('raw_mean_m','dem_value',(17,17),'f4'),('valid_support_ratio','dem_valid_support_ratio',(17,17),'f4'),('valid_mask','dem_valid_mask',(17,17),'u1')])]
            for group_name,arrays in specs:
                group=zarr.open_group(str(stage/'raster'/group_name),mode='w',zarr_format=2)
                for name,source,shape,dtype in arrays:
                    values=np.stack([np.fromfile(base/'raster'/f'raw_{i}'/(source+'.bin'),dtype=dtype).reshape(shape) for i in range(len(rows))])
                    group.create_array(name,data=values,chunks=(1,)+shape,overwrite=False)
            temp=archive.with_suffix('.stage.tar');p4.deterministic_tar(stage,temp);temp.replace(archive)
    # Decode each scene using the original reader before publishing acceptance.
    index=[dict(scene_id=r['scene_id'],cache_id=rid,branch_id='release',payload_filename='scenes.tar',payload_sha256=sha(archive),split=r['split'],center=[(r['xmin']+r['xmax'])/2,(r['ymin']+r['ymax'])/2],bounds=[r[k] for k in ('xmin','ymin','xmax','ymax')]) for r in rows]
    overlaps={}
    for a in ('training','validation','evaluation'):
        for b in ('training','validation','evaluation'):
            if a>=b:continue
            aa=[r for r in index if r['split']==a];bb=[r for r in index if r['split']==b]
            overlaps[a+'_'+b]=sum(abs(x['center'][0]-y['center'][0])<width and abs(x['center'][1]-y['center'][1])<width for x in aa for y in bb)
    result=dict(split_overlap_pairs=overlaps,spatial_independence_claimed=False,dataset_id=rid,root=str(root),index=index,split_counts=counts,archive=str(archive),files=[dict(path=str(archive),sha256=sha(archive))],source_policy='verified preprocessed B/R/P/LC/DEM; new observations, not a prepared-cache subset',width_m=width,geometry_normalization_m=cfg['geometry_normalization_m'],geometry_config=dict(normalization_length_m=cfg['geometry_normalization_m'],**cfg.get('geometry',{})),vocabulary_policy=cfg['vocabulary_policy'])
    from retrieval_originals import OriginalReader
    with OriginalReader(DatasetCatalog(result)) as reader:
        for sid in reader.ordered_ids(split):
            s=reader.read(sid)
            if s['split']!=split[sid] or len(s['entities'])!=len(s['contexts']):raise ValueError('P3 decoded contract mismatch')
            if s['rasters']['landcover_class_fraction'].shape!=(22,100,100):raise ValueError('Raster contract mismatch')
    return publish(request['output_root'],'dataset_acceptance',binding,result)


class DatasetCatalog:
    def __init__(self,result):
        self.result=result;self.roots={'p3':Path(result['root'])};self.p3_rows=result['index'];self.p3_by_scene={r['scene_id']:r for r in self.p3_rows}
        self.k8={r['scene_id']:[] for r in self.p3_rows if r['split']=='training'};self.checked=set()
    def _verify(self,path,checksum):
        if str(path) not in self.checked:
            if sha(path)!=checksum:raise ValueError('Release archive checksum mismatch')
            self.checked.add(str(path))
    def p3_tar(self,sid):
        r=self.p3_by_scene[sid];p=self.roots['p3']/'shards'/r['branch_id']/r['payload_filename'];self._verify(p,r['payload_sha256']);return p,r


def resources(request):
    from model_data import fit_training_preprocessing,build_vocabulary
    release=verify_receipt(request['release']);data=release['result'];cat=DatasetCatalog(data)
    category=roots()['categories']
    if data['vocabulary_policy']!='fixed_thesis_domain_hard_oov':raise ValueError('Unsupported vocabulary policy')
    build_vocabulary(category)
    binding=dict(release=sha(request['release']),training_ids=sorted(cat.k8),taxonomy={category:sha(category)},sources=request.get('implementation'))
    root=Path(request['output_root'])/'dataset_resources'/identity(binding);root.mkdir(parents=True,exist_ok=True)
    preprocessing=fit_training_preprocessing(cat)
    augmentation=p4.scan_resources([Path(data['archive'])],root/'augmentation_resources.stage.json',data['dataset_id'],sha(p4.__file__))
    if preprocessing['scene_count']!=len(cat.k8) or augmentation['training_scene_count']!=len(cat.k8):raise ValueError('Training fit population mismatch')
    files=[]
    for name,value in [('preprocessing.json',preprocessing),('augmentation_resources.json',augmentation)]:
        path=root/name
        if path.exists() and json.loads(path.read_text())!=value:raise ValueError('Resource collision')
        if not path.exists():
            temp=path.with_suffix('.stage.json');temp.write_text(json.dumps(value));temp.replace(path)
        files.append(dict(path=str(path),sha256=sha(path)))
    files.append(dict(path=category,sha256=sha(category)))
    return publish(request['output_root'],'training_resources',binding,dict(preprocessing=files[0]['path'],augmentation=files[1]['path'],categories=category,category_policy='fixed a-priori thesis domain taxonomy; no validation-fitted statistics; hard OOV failure',training_ids=sorted(cat.k8),files=files))


def augment(request):
    p4.initialize_worker();release=verify_receipt(request['release'])['result'];res=verify_receipt(request['resources'])['result']
    cfg=request['augmentation'];profile=next(p for p in yaml.safe_load(Path('config/p4_deterministic_augmentation.yml').read_text())['profiles'] if p['profile_id']==cfg['profile'])
    if not 2<=cfg['views']<=16:raise ValueError('Require 2..16 training views')
    binding=dict(release=sha(request['release']),resources=sha(request['resources']),augmentation=cfg,sources=request.get('implementation'))
    generated={k:[] for k in p4.PARQUET_SCHEMAS}
    with tempfile.TemporaryDirectory(prefix='release-p4-') as temporary:
        p4.extract_parent(Path(release['archive']),Path(temporary));tables=p4.read_scene_tables(Path(temporary));resources=json.loads(Path(res['augmentation']).read_text())
        for sid in res['training_ids']:
            for view in range(cfg['views']):
                result=p4.augment_scene(p4.scene_data(tables,sid),profile,resources,view)
                for k,rows in result.items():generated[k].extend(rows)
    root=Path(request['output_root'])/'release_bank'/identity(binding);root.mkdir(parents=True,exist_ok=True)
    files=[]
    for k,schema in p4.PARQUET_SCHEMAS.items():
        path=root/(k+'.parquet');table=pa.Table.from_pylist(generated[k],schema=schema)
        if path.exists():
            if not pq.read_table(path).equals(table):raise ValueError('Bank collision')
        else:
            temp=path.with_suffix('.stage.parquet');pq.write_table(table,temp,compression='zstd');temp.replace(path)
        files.append(dict(path=str(path),sha256=sha(path)))
    return publish(request['output_root'],'release_bank',binding,dict(files=files,candidates=len(generated['candidates']),training_ids=res['training_ids']))


def queries(request):
    import fixed_queries as p5
    p4.initialize_worker();release=verify_receipt(request['release'])['result'];res=verify_receipt(request['resources'])['result']
    cfg=dict(augmentation_contract_id='appendix-a-current-main',p4_accepted_augmenter_sha256=sha(p4.__file__),p3_cache_id=release['dataset_id'])
    profile=next(p for p in yaml.safe_load(Path('config/p4_deterministic_augmentation.yml').read_text())['profiles'] if p['profile_id']=='main_1.0x')
    binding=dict(release=sha(request['release']),resources=sha(request['resources']),fixed_profile=profile,sources=request.get('implementation'))
    root=Path(request['output_root'])/'release_queries'/identity(binding);root.mkdir(parents=True,exist_ok=True);records=[]
    with tempfile.TemporaryDirectory(prefix='release-p5-') as temporary:
        p4.extract_parent(Path(release['archive']),Path(temporary));tables=p4.read_scene_tables(Path(temporary));resources=json.loads(Path(res['augmentation']).read_text())
        for row in release['index']:
            if row['split']!='validation':continue
            for view in (0,1):
                q=p5.augment_query(p4.scene_data(tables,row['scene_id']),profile,resources,cfg,'validation-query','validation',view,'release',row['payload_sha256'])
                if q['queries'][0]['positive_scene_id']!=row['scene_id']:raise ValueError('Query positive identity mismatch')
                records.append(q)
    path=root/'fixed_queries.json';payload=json.dumps(records,allow_nan=False,default=lambda x:bytes(x).hex() if isinstance(x,(bytes,bytearray)) else x)
    if path.exists() and path.read_text()!=payload:raise ValueError('Fixed query collision')
    if not path.exists():path.write_text(payload)
    return publish(request['output_root'],'release_queries',binding,dict(files=[dict(path=str(path),sha256=sha(path))],queries=str(path),count=len(records),policy='P5 separate validation-query seed namespace; fixed Main independent of training intensity'))


def prepare_release(request):
    from model_data import tensorize_scene,apply_delta,build_vocabulary
    from retrieval_originals import OriginalReader
    from training_family_inputs import check_sample
    release=verify_receipt(request['release'])['result'];res=verify_receipt(request['resources'])['result'];bank=verify_receipt(request['bank'])['result'];fixed=verify_receipt(request['queries'])['result']
    binding=dict(release=sha(request['release']),resources=sha(request['resources']),bank=sha(request['bank']),queries=sha(request['queries']),sources=request.get('implementation'))
    root=Path(request['output_root'])/'release_prepared'/identity(binding);root.mkdir(parents=True,exist_ok=True)
    tables={Path(f['path']).stem:pq.read_table(f['path']) for f in bank['files']};candidates=tables['candidates'].to_pylist();qs=json.loads(Path(fixed['queries']).read_text())
    preprocessing=json.loads(Path(res['preprocessing']).read_text());vocab=build_vocabulary(res['categories']);entries=[]
    import pyarrow.compute as pc
    def save(scene,role,view,source):
        sample=tensorize_scene(scene,preprocessing,vocab);check_sample(sample)
        p=root/(identity(dict(role=role,scene=scene['scene_id'],view=view))+'.pt')
        if p.exists():
            from canonical_prepared import compare
            compare(torch.load(p,weights_only=False),sample)
        else:
            t=p.with_suffix('.stage.pt');torch.save(sample,t);t.replace(p)
        entries.append(dict(role=role,scene_id=scene['scene_id'],view=view,view_id=sample['view_id'],path=str(p),sha256=sha(p),source=source))
    with OriginalReader(DatasetCatalog(release)) as reader:
        for row in release['index']:
            sid=row['scene_id'];scene=reader.read(sid)
            if row['split']=='training':
                save(scene,'training_original',None,request['release'])
                for c in (x for x in candidates if x['scene_id']==sid):
                    delta={k:tables[k].filter(pc.equal(tables[k]['candidate_id'],c['candidate_id'])).to_pylist() for k in ('removals','geometry','attributes','context','raster','relation_delta','topology','absorption')}
                    save(apply_delta(scene,delta,c['candidate_id'],c['profile_id']),'training',c['master_view_id'],request['bank'])
            elif row['split']=='evaluation':save(scene,'evaluation_original',None,request['release'])
            else:
                save(scene,'validation_gallery',None,request['release'])
                for q in (q for q in qs if q['queries'][0]['scene_id']==sid):
                    meta=q['queries'][0];delta={k:q[k] for k in ('removals','geometry','attributes','context','raster','relation_delta','topology','absorption')}
                    for g in delta['geometry']:g['geometry_wkb']=bytes.fromhex(g['geometry_wkb'])
                    save(apply_delta(scene,delta,meta['query_id'],'main_1.0x',meta['query_index']),'validation_query',meta['query_index'],request['queries'])
    ids={split:[r['scene_id'] for r in release['index'] if r['split']==split] for split in ('training','validation','evaluation')}
    return publish(request['output_root'],'prepared_dataset',binding,dict(entries=entries,files=[dict(path=e['path'],sha256=e['sha256']) for e in entries],training_ids=ids['training'],validation_ids=ids['validation'],evaluation_ids=ids['evaluation'],dataset_release=request['release'],resources=request['resources'],bank=request['bank'],queries=request['queries'],centers=release['index'],geometry_normalization_m=release['geometry_normalization_m'],geometry_config=release['geometry_config'],resource_policy='new release: training-only fitted numerical and augmentation resources; frozen domain taxonomy'))
