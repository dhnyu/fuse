"""Real raw/prepared producer invalidation and independent-process resume pilot."""
import copy,json,os,subprocess,tempfile,time
from pathlib import Path
import yaml

def source_change_test():
    import shutil,sys
    repository=Path(__file__).resolve().parents[2]
    sys.path.insert(0,str(repository/'python'))
    from canonical_identity import local_sources
    work=Path(tempfile.mkdtemp(prefix='source_test_',dir='/mnt/hdd002/dhnyu/fusedata/refactoring/phase2'))
    clone=work/'checkout';clone.mkdir()
    files=local_sources(['canonical_training','canonical_inference','canonical_pipeline'])+['_targets.R','R/canonical_pipeline.R','R/canonical_producers.R','R/scene_index_support.R','R/vector_observations.R','targets/canonical_producers.R']
    for name in files:
        target=clone/name;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(repository/name,target)
    shutil.copytree(repository/'config',clone/'config')
    cfg=yaml.safe_load((clone/'config/producer_pilot.yml').read_text())
    cfg['output_root']=str(work/'outputs');cfg['training'].update(epochs=1,updates_per_epoch=1,validation_scenes=8)
    config=work/'pilot.yml';config.write_text(yaml.safe_dump(cfg))
    env=dict(os.environ,FUSE_PROFILE='train',FUSE_PRODUCER_CONFIG=str(config))
    command='targets::tar_make(names=producer_checkpoint,store="store",use_crew=FALSE);jsonlite::write_json(targets::tar_read(producer_checkpoint,store="store"),"paths.json");jsonlite::write_json(targets::tar_meta(fields=c(name,time),store="store"),"meta.json",dataframe="rows")'
    def build(label):
        start=time.monotonic();p=subprocess.run(['Rscript','-e',command],cwd=clone,env=env,capture_output=True,text=True)
        (work/(label+'.log')).write_text(p.stdout+p.stderr)
        if p.returncode:raise RuntimeError(p.stderr[-2000:])
        return dict(paths=json.loads((clone/'paths.json').read_text()),meta={r['name']:r.get('time') for r in json.loads((clone/'meta.json').read_text())},wall_seconds=time.monotonic()-start)
    before=build('initial');path=clone/'python/model_families.py';path.write_text(path.read_text()+'\n# isolated model-source invalidation probe\n');after=build('model_source_change')
    assert before['paths'][0]!=after['paths'][0]
    executed=sorted(k for k,v in after['meta'].items() if before['meta'].get(k)!=v)
    assert 'producer_checkpoint' in executed
    result=dict(test='python_model_source_change',status='PASS',before=before['paths'],after=after['paths'],executed=executed,reused=sorted(set(after['meta'])-set(executed)),wall_seconds=after['wall_seconds'],scope='actual training in copied local import closure; original source untouched')
    (work/'results.json').write_text(json.dumps(result,indent=2));print(work);print(json.dumps(result,indent=2))

def bank_reference_check(receipt_path):
    import tarfile,io
    import pyarrow as pa,pyarrow.parquet as pq,pyarrow.compute as pc
    repository=Path(__file__).resolve().parents[2]
    receipt=json.loads(Path(receipt_path).read_text())
    cfg=yaml.safe_load((repository/'config/producer_pilot.yml').read_text())
    plan=Path(cfg['augmentation']['plan']);spec=json.loads(plan.read_text())
    reference=next(v for p in plan.parent.glob('spec-*.json') if (v:=json.loads(p.read_text()))['parent_tar']==spec['parent_tar'] and v['profile']['profile_id']==receipt['binding']['profile']['profile_id'])
    folder=Path(reference['output_directory']);manifest=json.loads((folder/'branch_manifest.json').read_text());archive=folder/manifest['payload']['filename']
    tables=[]
    with tarfile.open(archive) as t:
        names=t.getnames();candidate=pq.read_table(pa.BufferReader(t.extractfile(next(n for n in names if Path(n).name=='candidates.parquet')).read()))
        ids=candidate.filter(pc.and_(pc.is_in(candidate['scene_id'],value_set=pa.array(receipt['binding']['scene_ids'])),pc.less(candidate['master_view_id'],receipt['binding']['views'])))['candidate_id']
        for item in receipt['result']['files']:
            path=Path(item['path']);name=next(n for n in names if Path(n).name==path.name)
            old=pq.read_table(pa.BufferReader(t.extractfile(name).read()));old=old.filter(pc.is_in(old['candidate_id'],value_set=ids));new=pq.read_table(path)
            assert old.equals(new),path.name
            tables.append(dict(table=path.name,rows=len(new),exact=True))
    print(json.dumps(dict(status='PASS',tables=tables,reference=str(archive)),indent=2))


def compare_resume_states(resumed, uninterrupted):
    import torch,numpy as np,sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'python'))
    from training_support import state_content_digest
    checks={}
    for rank in (0,1):
        x=torch.load(Path(resumed).parent/f'rank{rank}.pt',map_location='cpu',weights_only=False)
        y=torch.load(Path(uninterrupted).parent/f'rank{rank}.pt',map_location='cpu',weights_only=False)
        c={n:state_content_digest(x[n])==state_content_digest(y[n]) for n in ('online','target','optimizer','queue')}
        c['progress']=x['epoch']==y['epoch'] and x['update']==y['update']
        c['torch_rng']=torch.equal(x['rng']['torch'],y['rng']['torch']);c['cuda_rng']=torch.equal(x['rng']['cuda'],y['rng']['cuda'])
        c['python_rng']=x['rng']['python']==y['rng']['python']
        c['numpy_rng']=all(np.array_equal(a,b) if isinstance(a,np.ndarray) else a==b for a,b in zip(x['rng']['numpy'],y['rng']['numpy']))
        assert all(c.values()),(rank,c)
        checks[str(rank)]=c
    return checks


import sys
if '--compare-resume' in sys.argv:
    i=sys.argv.index('--compare-resume');print(json.dumps(compare_resume_states(sys.argv[i+1],sys.argv[i+2]),indent=2));raise SystemExit
if '--bank-reference' in sys.argv:
    bank_reference_check(sys.argv[sys.argv.index('--bank-reference')+1]);raise SystemExit
if '--source-only' in sys.argv:
    source_change_test()
    raise SystemExit

root=Path(__file__).resolve().parents[2]
work=Path(tempfile.mkdtemp(prefix='integration_',dir='/mnt/hdd002/dhnyu/fusedata/refactoring/phase2'))
cfg=yaml.safe_load((root/'config/producer_pilot.yml').read_text());cfg['output_root']=str(work/'outputs')
path=work/'pilot.yml';store=str(work/'store');results=[]
code='''targets::tar_make(store=Sys.getenv("PILOT_STORE"),use_crew=FALSE);jsonlite::write_json(targets::tar_meta(fields=c(name,time),store=Sys.getenv("PILOT_STORE")),Sys.getenv("PILOT_META"),dataframe="rows");jsonlite::write_json(tryCatch(targets::tar_read(producer_bank,store=Sys.getenv("PILOT_STORE")),error=function(e) character()),Sys.getenv("PILOT_BANK"));jsonlite::write_json(tryCatch(targets::tar_read(producer_checkpoint,store=Sys.getenv("PILOT_STORE")),error=function(e) character()),Sys.getenv("PILOT_CHECKPOINT"))'''
previous={}
def run(label,profile,expected_failure=False):
    path.write_text(yaml.safe_dump(cfg));meta=work/'meta.json'
    env=dict(os.environ,FUSE_PROFILE=profile,FUSE_PRODUCER_CONFIG=str(path),PILOT_STORE=store,PILOT_META=str(meta),PILOT_BANK=str(work/'bank_paths.json'),PILOT_CHECKPOINT=str(work/'checkpoint_paths.json'))
    start=time.monotonic();p=subprocess.run(['Rscript','-e',code],cwd=root,env=env,capture_output=True,text=True)
    (work/(label+'.log')).write_text(p.stdout+p.stderr)
    result=dict(test=label,profile=profile,wall_seconds=time.monotonic()-start,exit_status=p.returncode,status='PASS' if bool(p.returncode)==expected_failure else 'FAIL')
    if not p.returncode:
        global previous
        current={r['name']:r.get('time') for r in json.loads(meta.read_text())}
        result['executed']=sorted(k for k,v in current.items() if previous.get(k)!=v)
        result['reused']=sorted(k for k,v in current.items() if previous.get(k)==v)
        previous=current
    results.append(result)
    if result['status']=='FAIL':raise RuntimeError(label+': '+p.stderr[-1200:])
    return result

def resume_check():
    cfg['training']['stop_after_epoch']=1
    run('independent_stop_after_checkpoint','train',True)
    cfg['training']['stop_after_epoch']=None
    run('independent_resume','resume');run('fresh_reuse','train')
    resumed=json.loads((work/'checkpoint_paths.json').read_text())[0]
    cfg['output_root']=str(work/'uninterrupted_outputs')
    run('uninterrupted_reference','train')
    uninterrupted=json.loads((work/'checkpoint_paths.json').read_text())[0]
    import torch,sys
    sys.path.insert(0,str(root/'python'))
    from training_support import state_content_digest
    def digest(path):
        receipt=json.loads(Path(path).read_text());return state_content_digest(torch.load(receipt['checkpoint'],map_location='cpu',weights_only=False)['online_model'])
    assert digest(resumed)==digest(uninterrupted)
    compare_resume_states(resumed,uninterrupted)
    results.append(dict(test='resume_vs_uninterrupted_weights',status='PASS',exact=True))

if '--resume-only' in sys.argv:
    try:resume_check()
    finally:
        (work/'results.json').write_text(json.dumps(results,indent=2));print(work);print(json.dumps(results,indent=2))
    raise SystemExit

try:
    run('raw_initial','raw-pilot');run('raw_no_change','raw-pilot')
    cfg['scene']['width_m']=250
    changed=run('window_size','raw-pilot')
    assert 'producer_scenes' in changed['executed'] and 'producer_geographic' not in changed['executed']
    cfg['scene']['width_m']=500
    run('bank_initial','augmentation-pilot')
    cfg['augmentation']['profile']='weak_0.5x';run('augmentation_profile','augmentation-pilot')
    bank_paths=json.loads((work/'bank_paths.json').read_text())
    Path(bank_paths[1]).unlink()
    recovered=run('missing_bank_payload','augmentation-pilot')
    assert 'producer_bank' in recovered['executed']
    resume_check()
    cfg['training']['temperature']=.2;run('training_temperature','train')
    cfg['visualization']['palette']='plasma'
    changed=run('palette_only','train')
    assert 'producer_outputs' in changed['executed'] and not {'producer_checkpoint','producer_embeddings','producer_retrieval'}&set(changed['executed'])
    cfg['training']['model']='VM-semantic-context';run('model_only','train')
finally:
    (work/'results.json').write_text(json.dumps(results,indent=2));print(work);print(json.dumps(results,indent=2))
