"""Independent training-population, scale, split and lineage assertions for real pilots."""
import json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'python'))
from canonical_dataset import DatasetCatalog
from model_data import fit_training_preprocessing
from canonical_identity import sha
root=Path('/mnt/hdd002/dhnyu/fusedata/refactoring/phase4')
registry=json.loads((root/'registry.json').read_text());results={};resources={};releases={}
for label in ('500m','250m','split'):
    artifacts=registry[label]['artifacts']
    read=lambda n:json.loads(Path(artifacts[n][0]).read_text())['result']
    release=read('dataset_acceptance');resource=read('dataset_resources');releases[label]=release;resources[label]=resource
    groups={key:{r['scene_id'] for r in release['index'] if r['split']==key} for key in ('training','validation','evaluation')}
    assert not(groups['training']&groups['validation'] or groups['training']&groups['evaluation'] or groups['validation']&groups['evaluation'])
    assert set(resource['training_ids'])==groups['training']
    fitted=fit_training_preprocessing(DatasetCatalog(release))
    stored=json.loads(Path(resource['preprocessing']).read_text())
    assert fitted==stored, 'Independent training-only refit differs'
    assert fitted['scene_count']==32
    augmentation=json.loads(Path(resource['augmentation']).read_text())
    assert augmentation['training_scene_count']==32
    width=release['width_m']
    assert release['geometry_normalization_m']==width
    for r in release['index']:
        x0,y0,x1,y1=r['bounds'];assert abs((x1-x0)*(y1-y0)-width**2)<1e-8
    queries=read('dataset_queries')
    assert queries['count']==4
    query_rows=json.loads(Path(queries['queries']).read_text())
    positives=[q['queries'][0]['positive_scene_id'] for q in query_rows]
    assert set(positives)==groups['validation'] and all(positives.count(x)==2 for x in groups['validation'])
    consumed=0
    if label in ('500m','250m'):
        prepared=read('dataset_prepared')
        assert prepared['dataset_release']==artifacts['dataset_acceptance'][0]
        assert prepared['bank']==artifacts['dataset_bank'][0]
        checkpoint=json.loads(Path(artifacts['dataset_checkpoint'][0]).read_text())
        assert not checkpoint['legacy'] and checkpoint['binding']['prepared_dataset']==artifacts['dataset_prepared'][0]
        expected={(e['role'],e['scene_id'],e['view_id'],e['sha256']) for e in prepared['entries']}
        seen=set()
        for rank in (0,1):
            trace=json.loads((Path(artifacts['dataset_checkpoint'][0]).parent/f'input_trace_rank{rank}.json').read_text())
            for e in trace:
                assert (e['role'],e['scene_id'],e['view_id'],e['sha256']) in expected
                if e['role']=='training':
                    seen.add((e['scene_id'],e['view_id']));consumed+=1
        assert len(seen)==64
    results[label]=dict(status='PASS',scene_count=len(release['index']),splits={k:len(v) for k,v in groups.items()},training_only_refit_exact=True,training_view_reads=consumed,training_resource_sha256=sha(resource['preprocessing']),width_m=width,window_area_m2=width**2,landcover_cell_area_m2=(width/100)**2,geometry_normalization_m=release['geometry_normalization_m'],validation_queries=queries['count'],overlap_pairs=release['split_overlap_pairs'],spatial_independence_claimed=False)
assert {r['scene_id'] for r in releases['250m']['index']}=={r['scene_id'] for r in releases['split']['index']}
assert set(resources['250m']['training_ids'])!=set(resources['split']['training_ids'])
assert sha(resources['250m']['preprocessing'])!=sha(resources['split']['preprocessing'])
assert releases['500m']['dataset_id']!=releases['250m']['dataset_id']!=releases['split']['dataset_id']
results['split_change']=dict(status='PASS',same_scene_ids=True,changed_training_population=True,changed_training_statistics=True)
(root/'release_qc.json').write_text(json.dumps(results,indent=2))
print(json.dumps(results,indent=2))
