"""Fresh dataset boundary: corrupt/incomplete/cross-scene tensors fail closed."""
import json
import sys
from pathlib import Path
import pytest
import torch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'python'))
from canonical_identity import sha
from canonical_prepared import FreshPreparedData,compare


def fixture_manifest(tmp_path):
    entries=[]
    for i in range(32):
        for v in range(2):
            p=tmp_path/f'{i}-{v}.pt';torch.save(dict(scene_id=str(i),view_id=f'new-{i}-{v}',split='training'),p)
            entries.append(dict(role='training',scene_id=str(i),view=v,view_id=f'new-{i}-{v}',path=str(p),sha256=sha(p)))
    j=dict(status='complete',result=dict(entries=entries,training_ids=[str(i) for i in range(32)],validation_ids=[]))
    p=tmp_path/'manifest.json';p.write_text(json.dumps(j));return p,j


def test_reads_new_view_and_records_consumption(tmp_path):
    path,_=fixture_manifest(tmp_path);data=FreshPreparedData(path)
    assert data.sample('training','3',1)['view_id']=='new-3-1'
    assert data.accesses[-1]['scene_id']=='3'
    assert data.views['3']==(0,1)


def test_corruption_fails_before_training(tmp_path):
    path,j=fixture_manifest(tmp_path);Path(j['result']['entries'][0]['path']).write_bytes(b'corrupt')
    with pytest.raises(ValueError,match='checksum'):FreshPreparedData(path)


def test_incomplete_manifest_is_never_reused(tmp_path):
    path,j=fixture_manifest(tmp_path);j['status']='incomplete';path.write_text(json.dumps(j))
    with pytest.raises(ValueError,match='Incomplete'):FreshPreparedData(path)


def test_duplicate_logical_identity_rejected(tmp_path):
    path,j=fixture_manifest(tmp_path);j['result']['entries'].append(j['result']['entries'][0]);path.write_text(json.dumps(j))
    with pytest.raises(ValueError,match='Duplicate'):FreshPreparedData(path)


def test_exact_regression_detects_mask_and_value_changes():
    a=dict(value=torch.tensor([1.]),mask=torch.tensor([True]))
    compare(a,dict(value=torch.tensor([1.]),mask=torch.tensor([True])))
    with pytest.raises(ValueError):compare(a,dict(value=torch.tensor([1.]),mask=torch.tensor([False])))
    with pytest.raises(ValueError):compare(a,dict(value=torch.tensor([1.00001]),mask=torch.tensor([True])))


def test_wrong_scene_payload_fails_at_consumption(tmp_path):
    path,j=fixture_manifest(tmp_path);entry=j['result']['entries'][0]
    torch.save(dict(scene_id='other',view_id=entry['view_id'],split='training'),entry['path'])
    entry['sha256']=sha(entry['path']);path.write_text(json.dumps(j))
    data=FreshPreparedData(path)
    with pytest.raises(ValueError,match='identity'):data.sample('training','0',0)


def test_mutated_payload_after_open_is_rechecked(tmp_path):
    path,j=fixture_manifest(tmp_path);data=FreshPreparedData(path)
    Path(j['result']['entries'][0]['path']).write_bytes(b'changed after validation')
    with pytest.raises(ValueError,match='consumption'):data.sample('training','0',0)
