import json
from pathlib import Path
import pytest
from canonical_identity import publish, effective, adopt


def test_immutable_publish(tmp_path):
    a=publish(tmp_path,'train',{'seed':1},{'loss':1})
    assert publish(tmp_path,'train',{'seed':1},{'loss':1})==a
    assert publish(tmp_path,'train',{'seed':2},{'loss':1})!=a
    with pytest.raises(RuntimeError,match='collision'):
        publish(tmp_path,'train',{'seed':1},{'loss':2})


def test_failed_run_has_no_receipt(tmp_path):
    with pytest.raises(ValueError):
        publish(tmp_path,'train',{'seed':1},{'loss':float('nan')})
    assert not list(tmp_path.rglob('receipt.json'))


def test_legacy_config_mismatch_rejected(tmp_path):
    model=tmp_path/'FM';model.mkdir()
    (model/'effective_configuration.json').write_text(json.dumps({'routed':{'scientific':{'d':128}}}))
    with pytest.raises(ValueError,match='configuration mismatch'):
        adopt({'config':{'study_root':str(tmp_path),'scientific':{'d':256}},'model':'FM'})


def test_parent_config_is_explicit(tmp_path):
    model=tmp_path/'FM';model.mkdir()
    (model/'effective_configuration.json').write_text(json.dumps({'parent_configuration':{'routed':{'scientific':{'d':256}}}}))
    assert effective(tmp_path,'FM')['scientific']['d']==256
