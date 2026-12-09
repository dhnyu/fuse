import copy,json
from pathlib import Path
import pytest
from canonical_training import training_binding


def test_training_configuration_is_strict():
    import yaml
    cfg=yaml.safe_load(Path('config/producer_pilot.yml').read_text())
    bad=copy.deepcopy(cfg);bad['training']['pooling']='unsupported'
    with pytest.raises(ValueError,match='Unsupported training'):training_binding({'config':bad})


def test_resume_budget_does_not_change_scientific_identity():
    import yaml
    cfg=yaml.safe_load(Path('config/producer_pilot.yml').read_text())
    a=training_binding({'config':cfg,'implementation':{'code':'pinned'}})
    cfg['training']['stop_after_epoch']=1
    assert training_binding({'config':cfg,'implementation':{'code':'pinned'}})==a
    cfg['training']['temperature']=.2
    assert training_binding({'config':cfg,'implementation':{'code':'pinned'}})!=a
