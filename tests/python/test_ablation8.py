import copy
import pytest,torch
import ablation5_models as old
import ablation8_models as a
from test_training_family_encoder import config,vocabulary,batch
from test_training_family_projection import CONFIG

def inputs(name,types=(0,1,2,0)):
 return batch('FM' if name=='RM' else a.family(name),types)[:2]
@pytest.mark.parametrize('name',a.NAMES)
def test_forward_backward_and_paths(name,monkeypatch):
 b,g=inputs(name);g=None if name=='RM' else g
 m=a.encoder(config(),vocabulary(),name);calls=[]
 import model_families
 original=model_families.deterministic_relation_layer
 def tracked(*args,**kwargs):
  calls.append(True);return original(*args,**kwargs)
 monkeypatch.setattr(model_families,'deterministic_relation_layer',tracked)
 out=m(a.encoder_input(b,name),g,None,a.mask(b,name,CONFIG,1,0,0))
 assert out['scene_embedding'].shape==(1,64)
 (out['scene_embedding'].square().mean()+out['contrastive_embedding'][:,0].sum()).backward()
 assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in m.parameters())
 contextual=name=='FM' or name.endswith('-context')
 assert bool(calls)==contextual
 assert hasattr(m,'relation_layers')==contextual
 if name!='RM':
  c=a.CONTRACTS[name];assert hasattr(m,'position_encoder')==('relative' in c.modalities)
  assert hasattr(m,'magnitude_encoder')==('geometry' in c.modalities)
  assert torch.allclose(out['modality_weights'].sum(1),torch.ones_like(out['modality_weights'][:,0]))
  assert len(m.pool)==3 if hasattr(m,'pool') else True
@pytest.mark.parametrize('name,legacy',list(a.ALIASES.items()))
def test_five_unchanged(name,legacy):
 torch.manual_seed(91);m=old.encoder(config(),vocabulary(),legacy).eval()
 torch.manual_seed(91);n=a.encoder(config(),vocabulary(),name).eval()
 assert m.state_dict().keys()==n.state_dict().keys()
 assert all(torch.equal(v,n.state_dict()[k]) for k,v in m.state_dict().items())
 b,g=inputs(name);bo,go=batch('FM' if legacy=='RM' else legacy)[:2]
 if name=='RM':g=go=None
 with torch.no_grad():assert torch.equal(m(old.encoder_input(bo,legacy),go)['scene_embedding'],n(a.encoder_input(b,name),g)['scene_embedding'])
 assert old.CONTRACTS['VM-geographic'].relation=='heterogeneous'
@pytest.mark.parametrize('name',a.NEW)
@pytest.mark.parametrize('types',[(),(2,)])
def test_empty_poi(name,types):
 b,g=inputs(name,types)
 with torch.no_grad():assert torch.isfinite(a.encoder(config(),vocabulary(),name)(a.encoder_input(b,name),g)['scene_embedding']).all()
def test_semantic_context_graph_and_no_embedding_leakage():
 b,g=inputs('VM-semantic-context');f,_=batch('FM')[:2]
 assert g is None
 for k in b['edges']:assert torch.equal(b['edges'][k],f['edges'][k])
 m=a.encoder(config(),vocabulary(),'VM-semantic-context').eval()
 x=a.encoder_input(b,'VM-semantic-context');assert 'relative_position_m' not in x['entities']
 with torch.no_grad():z=m(x)['scene_embedding']
 changed=copy.deepcopy(b);changed['entities']['relative_position_m'].fill_(float('nan'))
 with torch.no_grad():assert torch.equal(z,m(a.encoder_input(changed,'VM-semantic-context'))['scene_embedding'])
 changed=copy.deepcopy(x);changed['edges']['relation_mask'].zero_()
 with torch.no_grad():assert not torch.equal(z,m(changed)['scene_embedding'])
@pytest.mark.parametrize('name',['VM-all','VM-geographic'])
def test_no_relations(name):
 b,g=inputs(name);assert b['edges']['edge_index'].numel()==0
 m=a.encoder(config(),vocabulary(),name)
 assert not any('relation' in n for n,p in m.named_parameters())

@pytest.mark.parametrize('name',a.NEW)
def test_aggregation_masking_and_momentum(name):
 b,g=inputs(name);model=a.MomentumModel(config(),vocabulary(),name)
 online=model.online;types=b['entities']['entity_type'];values=torch.arange(4*64).reshape(4,64).float()/100
 got=online._pool(values,types,b['entity_scene_index'],1)
 assert got.shape==(1,3,64)
 for t in range(3):
  rows=types==t;scores=online.pool(values[rows]).squeeze(-1)
  expected=(torch.softmax(scores,0)[:,None]*values[rows]).sum(0)
  assert torch.allclose(got[0,t],expected)
 assignment=a.mask(b,name,CONFIG,1,0,0)
 chosen=assignment>=0
 active=[('relative','geometry','semantic','environmental').index(m) for m in a.CONTRACTS[name].modalities]
 assert b['entities']['modality_available'][chosen,torch.tensor(active)[assignment[chosen]]].all()
 result=online(a.encoder_input(b,name),g,None,assignment)
 # Established masking substitutes learned tokens; it does not disable gates.
 unavailable=~b['entities']['modality_available'][:,active].bool()
 assert (result['modality_weights'][unavailable]==0).all()
 result['contrastive_embedding'][:,0].sum().backward()
 assert all(p.grad is None and not p.requires_grad for p in model.target.parameters())
 before={n:p.clone() for n,p in model.target.named_parameters()}
 with torch.no_grad():
  for p in model.online.parameters():p.add_(.1)
 model.update_target(.999)
 for n,p in model.target.named_parameters():assert torch.allclose(p,before[n]*.999+dict(model.online.named_parameters())[n]*.001)

@pytest.mark.parametrize('name',['VM-all','VM-geographic','VM-semantic-context'])
def test_inactive_inputs_do_not_change_output(name):
 b,g=inputs(name);m=a.encoder(config(),vocabulary(),name).eval()
 with torch.no_grad():z=m(a.encoder_input(b,name),g)['scene_embedding']
 poisoned=copy.deepcopy(b);poisoned['scene_center_5186']=torch.full((1,2),float('nan'));poisoned['topology']={'poison':True}
 if name=='VM-geographic':
  for k in poisoned['entities']:
   if k.startswith(('building_','road_','poi_')) and not k.endswith('row_index'):
    poisoned['entities'][k].fill_(float('nan') if poisoned['entities'][k].is_floating_point() else 255 if poisoned['entities'][k].dtype==torch.uint8 else -9999)
 if name=='VM-semantic-context':poisoned['entities']['relative_position_m'].fill_(float('nan'))
 with torch.no_grad():assert torch.equal(z,m(a.encoder_input(poisoned,name),g)['scene_embedding'])
