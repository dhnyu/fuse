"""Execute real canonical targets in a disposable checkout subset and external store."""
import json, os, shutil, subprocess, tempfile, time
from pathlib import Path
import yaml
root=Path(__file__).resolve().parents[2]
work=Path(tempfile.mkdtemp(prefix='fuse-canonical-incremental-'))
for name in ['R','targets','config','python']:(work/name).mkdir()
for name in ['_targets.R','R/canonical_pipeline.R','targets/canonical_research.R','config/thesis_pipeline.yml','R/canonical_producers.R','R/scene_index_support.R','R/vector_observations.R']:
    shutil.copy2(root/name,work/name)
for p in (root/'python').glob('canonical_*.py'):shutil.copy2(p,work/'python'/p.name)
cfg=yaml.safe_load((work/'config/thesis_pipeline.yml').read_text());cfg['output_root']=str(work/'outputs')
def save(): (work/'config/thesis_pipeline.yml').write_text(yaml.safe_dump(cfg))
save(); results=[]
command='''jsonlite::write_json(tryCatch(targets::tar_outdated(store="store"),error=function(e) character()),"outdated.json"); targets::tar_make(names=thesis_retrieval,store="store",use_crew=FALSE); jsonlite::write_json(targets::tar_meta(fields=c(name,time),store="store"),"meta.json",dataframe="rows"); jsonlite::write_json(targets::tar_read(thesis_retrieval,store="store"),"paths.json")'''
previous={}
def run(name,expected):
    global previous
    start=time.monotonic()
    completed=subprocess.run(['Rscript','-e',command],cwd=work,capture_output=True,text=True)
    (work/(name+'.log')).write_text(completed.stdout+completed.stderr)
    if completed.returncode: raise RuntimeError(name+': '+completed.stderr[-2000:])
    current={r['name']:r.get('time') for r in json.loads((work/'meta.json').read_text())}
    changed=sorted(k for k,v in current.items() if previous.get(k)!=v)
    payload=[k for k in changed if k.startswith(('thesis_checkpoints_','thesis_retrieval_','thesis_legacy_inputs_'))]
    ok=expected(payload)
    results.append(dict(test=name,expected=expected.__doc__,observed_outdated=json.loads((work/'outdated.json').read_text()),executed=changed,payload_executed=payload,reused=sorted(set(current)-set(changed)),wall_seconds=time.monotonic()-start,status='PASS' if ok else 'FAIL'))
    previous=current
    if not ok:raise AssertionError(results[-1])

def initial(x):
    """Ten checkpoint adoption and ten retrieval branches execute."""
    return sum(k.startswith('thesis_checkpoints_') for k in x)==10 and sum(k.startswith('thesis_retrieval_') and k!='thesis_retrieval_config' for k in x)==10

def unchanged(x):
    """No payload target executes; configuration probe may run."""
    return not x

def evaluation(x):
    """Ten retrieval branches execute, no checkpoint/input branches."""
    return sum(k.startswith('thesis_retrieval_') and k!='thesis_retrieval_config' for k in x)==10 and not any(k.startswith(('thesis_checkpoints_','thesis_legacy_inputs_')) for k in x)

try:
    run('initial',initial);run('no_change',unchanged)
    cfg['retrieval']['nonlocal_m']=2500;save();run('evaluation_only',evaluation)
    p=work/'python/canonical_evaluation.py';p.write_text(p.read_text()+'\n# isolated source-change test\n');run('python_evaluation_source',evaluation)
    receipt=Path(json.loads((work/'paths.json').read_text())[0]);receipt.unlink()
    def missing(x):
        """Only the producer of the removed test receipt executes."""
        return len(x)==1 and x[0].startswith('thesis_retrieval_')
    run('missing_artifact',missing)
    original=p.read_text();p.write_text('raise RuntimeError("intentional isolated failure")\n'+original)
    start=time.monotonic()
    failed=subprocess.run(['Rscript','-e',command],cwd=work,capture_output=True,text=True)
    (work/'failure.log').write_text(failed.stdout+failed.stderr)
    results.append(dict(test='failure_propagation',status='PASS' if failed.returncode else 'FAIL',exit_status=failed.returncode,wall_seconds=time.monotonic()-start))
    assert failed.returncode != 0
    p.write_text(original)
    run('failure_recovery',lambda x: not any(k.startswith('thesis_checkpoints_') for k in x))
    cfg['scientific']['ema_momentum']=.990;save()
    bad=subprocess.run(['Rscript','-e',command],cwd=work,capture_output=True,text=True)
    (work/'legacy_mismatch.log').write_text(bad.stdout+bad.stderr)
    results.append(dict(test='changed_scientific_legacy_reuse_rejected',status='PASS' if bad.returncode else 'FAIL',exit_status=bad.returncode,scope='reject adoption; fresh training invalidation not implemented'))
    assert bad.returncode != 0
finally:
    (work/'results.json').write_text(json.dumps(results,indent=2))
    print(work)
    print(json.dumps(results,indent=2))
