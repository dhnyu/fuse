import copy,sys,types,subprocess
import pytest,torch
from test_training_family_encoder import config,vocabulary,batch
from test_training_family_projection import fixture,CONFIG
from ablation5_models import *
from training_family_inputs import project,projected_collate

def inputs(name):
    b,g,_=batch('FM' if name=='RM' else name)
    return b,g if name in ('FM','VM','VM-geographic') else None

@pytest.mark.parametrize('name',NAMES)
def test_contract_forward_backward(name):
    b,g=inputs(name);m=encoder(config(),vocabulary(),name)
    a=mask(b,name,CONFIG,1,0,0)
    out=m(encoder_input(b,name),g,None,a)
    assert out['scene_embedding'].shape==(1,64)
    assert torch.isfinite(out['scene_embedding']).all()
    loss=out['scene_embedding'].square().mean()+out['contrastive_embedding'][:,0].sum();loss.backward()
    assert all(x.grad is not None and torch.isfinite(x.grad).all() for x in m.parameters())
    assert hasattr(m,'relation_layers') == (name in ('FM','VM','VM-geographic'))
    assert hasattr(m,'landcover_cnn') == (name in ('FM','RM'))
    assert hasattr(m,'position_encoder') == (name in ('FM','VM','VM-geographic'))
    assert hasattr(m,'object_raster_encoder') == (name in ('FM','VM','VM-semantic'))
    if name!='RM':
        weights=out['modality_weights'];assert torch.allclose(weights.sum(1),torch.ones_like(weights[:,0]))
        if 'geometry' in m.contract.modalities:
            assert (weights[2,m.contract.modalities.index('geometry')]==0).all()
    else:assert a is None

@pytest.mark.parametrize('name',['RM','VM-semantic','VM-geographic','VM'])
def test_disabled_input_invariance(name):
    b,g=inputs(name);m=encoder(config(),vocabulary(),name).eval()
    x=encoder_input(b,name)
    with torch.no_grad():a=m(x,g)['scene_embedding']
    changed=copy.deepcopy(b)
    if name=='RM':
        changed['entities']={'relative_position_m':torch.full((99,2),float('nan'))};changed['edges']='forbidden';changed['geometry']='forbidden'
    else:
        changed['scene_center_5186']=torch.full((1,2),float('nan'))
        if name=='VM-semantic':changed['entities']['relative_position_m'].fill_(float('nan'))
        if name in ('VM-geographic',):
            for k in list(changed['entities']):
                if k.startswith(('building_','road_','poi_')):changed['entities'][k].fill_(1 if changed['entities'][k].dtype==torch.uint8 else -9999)
        changed['topology']={'poison':'excluded'}
    with torch.no_grad():z=m(encoder_input(changed,name),g)['scene_embedding']
    assert torch.equal(a,z)

def test_rm_rejects_vector_path():
    b,g=inputs('RM');b['entities']={}
    with pytest.raises(ValueError):encoder(config(),vocabulary(),'RM')(b)

def test_fm_vm_legacy_equivalence():
    source=subprocess.check_output(['git','show','851efd0c94120ff250f34502fceba73a45080281:python/model_families.py'],text=True)
    module=types.ModuleType('ablation5_legacy_reference');sys.modules[module.__name__]=module;exec(compile(source,'legacy_model_families.py','exec'),module.__dict__)
    for name,old in [('FM','FM'),('VM','A5')]:
        torch.manual_seed(19);a=module.SceneEncoder(config(),vocabulary(),old).eval()
        torch.manual_seed(19);b=encoder(config(),vocabulary(),name).eval()
        assert a.state_dict().keys()==b.state_dict().keys()
        assert all(torch.equal(v,b.state_dict()[k]) for k,v in a.state_dict().items())
        batch_new,g=inputs(name);batch_old=copy.deepcopy(batch_new);batch_old['family_name']=old
        for meta in batch_old['family_projection']:meta['family']=old
        with torch.no_grad():
            assert torch.equal(a(family_encoder_batch(batch_old),g)['scene_embedding'],b(encoder_input(batch_new,name),g)['scene_embedding'])

@pytest.mark.parametrize('name',['VM-semantic','VM-geographic','RM'])
@pytest.mark.parametrize('types',[(),(2,)])
def test_empty_and_poi_only(name,types):
    b,g,_=batch('FM' if name=='RM' else name,types)
    if name!='VM-geographic':g=None
    model=encoder(config(),vocabulary(),name).eval()
    with torch.no_grad():o=model(encoder_input(b,name),g)['scene_embedding']
    assert torch.isfinite(o).all() and o.shape==(1,64)

def test_ranking_eligibility_and_tie_order():
    import numpy as np
    from ablation10_analysis import top_indices,overlap
    x=np.ones((6,3),dtype=np.float32)/np.sqrt(3)
    xy=np.array([[0,0],[1,0],[2000,0],[4000,0],[6000,0],[8000,0]])
    ranked=top_indices(x,xy,k=2)
    assert ranked['standard'][0][0].tolist()==[1,2]
    assert ranked['nonlocal'][0][0].tolist()==[2,3]
    assert (ranked['nonlocal'][2]>=2000).all()
    assert overlap(np.array([[1,2]]),np.array([[2,3]]),2)==.5
