import json
from pathlib import Path
import pytest,torch
from training_configuration import ExactScheduler,training_learning_rate
from canonical_dataset import accept


def test_formal_scheduler_preserves_76_and_760():
    assert (2421+31)//32==76
    p=torch.nn.Parameter(torch.ones(1));opt=torch.optim.SGD([p],lr=.001)
    for update in (1,759,760,761,15200):
        scheduler=ExactScheduler(opt,.001,update-1)
        assert scheduler.set_for_next_update()==training_learning_rate(update,.001)
    assert training_learning_rate(760,.001)==.001


def test_new_dataset_schedule_and_resume_dimensions():
    p=torch.nn.Parameter(torch.ones(1));opt=torch.optim.SGD([p],lr=.001)
    a=ExactScheduler(opt,.001,steps_per_epoch=1,maximum_epochs=2,warmup_epochs=1)
    assert a.set_for_next_update()==.001
    a.advance();state=a.state_dict()
    b=ExactScheduler(opt,.001,steps_per_epoch=1,maximum_epochs=2,warmup_epochs=1);b.load_state_dict(state)
    assert b.set_for_next_update()==a.set_for_next_update()==0
    with pytest.raises(ValueError,match='dimensions'):ExactScheduler(opt,.001).load_state_dict(state)


def test_duplicate_centers_rejected_before_acceptance(tmp_path):
    p=tmp_path/'export.json';p.write_text(json.dumps(dict(status='complete',root=str(tmp_path),scenes=[dict(scene_id=str(i),xmin=0,ymin=0,split='training') for i in range(32)])))
    with pytest.raises(ValueError,match='Duplicate'):accept(dict(export=str(p),config=dict(width_m=500,crs=5186,sampling=dict(strategy='explicit_centers')),output_root=str(tmp_path)))
