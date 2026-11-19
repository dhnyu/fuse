import copy
import pytest,torch
import ablation8_models as old
import ablation10_models as a
from test_training_family_encoder import config,vocabulary,batch
from test_training_family_projection import CONFIG

def inputs(name,types=(0,1,2,0)):
 return batch('FM' if name=='RM' else a.family(name),types)[:2]
@pytest.mark.parametrize('name',a.NEW)
def test_new_end_to_end(name,monkeypatch):
 b,g=inputs(name);m=a.encoder(config(),vocabulary(),name);events=[]
 original=m.contextualize_semantics
 def context(x,edges):events.append(('relation',x.shape));return original(x,edges)
 monkeypatch.setattr(m,'contextualize_semantics',context)
 m.entity_norm.register_forward_hook(lambda *args:events.append(('semantic_fusion',None)))
 m.final_entity_norm.register_forward_hook(lambda *args:events.append(('final_fusion',None)))
 pool=m._pool
 def pooled(*args):events.append(('pool',args[0].shape));return pool(*args)
 monkeypatch.setattr(m,'_pool',pooled)
 assignments=a.mask(b,name,CONFIG,1,0,0)
 out=m(a.encoder_input(b,name),g,None,assignments)
 assert list(out['modalities'])==['relative','geometry','semantic','environmental']
 assert [x[0] for x in events]==['semantic_fusion','relation','final_fusion','pool']
 assert events[1][1]==(4,64) and events[3][1]==(4,64)
 assert out['scene_embedding'].shape==(1,64) and torch.isfinite(out['scene_embedding']).all()
 assert out['final_values'].shape==(4,3,64)
 assert torch.equal(out['final_values'][:,0],out['semantic_context'])
 assert (out['final_weights'][b['entities']['entity_type']==2,2]==0).all()
 assert torch.allclose(out['final_weights'].sum(1),torch.ones(4,64))
 (out['scene_embedding'].square().mean()+out['contrastive_embedding'][:,0].sum()).backward()
 assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in m.parameters())
 assert hasattr(m,'landcover_cnn')==(name=='fm_semantic_context')

@pytest.mark.parametrize('name',a.NEW)
def test_geography_bypasses_relation_and_has_final_gradients(name):
 b,g=inputs(name);m=a.encoder(config(),vocabulary(),name).eval();x=a.encoder_input(b,name)
 out=m(x,g);context=out['semantic_context']
 assert torch.autograd.grad(context.square().sum(),out['modalities']['relative'],allow_unused=True,retain_graph=True)[0] is None
 assert torch.autograd.grad(context.square().sum(),out['modalities']['geometry'],allow_unused=True,retain_graph=True)[0] is None
 for key in ('semantic','environmental'):
  grad=torch.autograd.grad(context.square().sum(),out['modalities'][key],retain_graph=True)[0];assert torch.isfinite(grad).all() and grad.abs().sum()>0
 for key in ('relative','geometry'):
  grad=torch.autograd.grad(out['scene_embedding'].square().sum(),out['modalities'][key],retain_graph=True)[0];assert torch.isfinite(grad).all() and grad.abs().sum()>0
 changed=copy.deepcopy(x);changed['entities']['relative_position_m']+=100
 changed_g=tuple(t+torch.randn_like(t) for t in g)
 with torch.no_grad():other=m(changed,changed_g)
 assert torch.equal(context,other['semantic_context'])
 assert not torch.equal(out['entity'],other['entity'])
 assert not torch.equal(out['scene_embedding'],other['scene_embedding'])

@pytest.mark.parametrize('name',a.NEW)
def test_graph_preserved_and_effective(name):
 b,g=inputs(name);reference,_=batch('FM')[:2]
 for k in b['edges']:assert torch.equal(b['edges'][k],reference['edges'][k])
 m=a.encoder(config(),vocabulary(),name).eval();x=a.encoder_input(b,name)
 with torch.no_grad():z=m(x,g)
 changed=copy.deepcopy(x);changed['edges']['relation_mask'].zero_()
 with torch.no_grad():other=m(changed,g)
 assert not torch.equal(z['semantic_context'],other['semantic_context'])

@pytest.mark.parametrize('name',a.NEW)
@pytest.mark.parametrize('types',[(),(2,)])
def test_missing_entities_and_geometry(name,types):
 b,g=inputs(name,types);m=a.encoder(config(),vocabulary(),name).eval()
 with torch.no_grad():out=m(a.encoder_input(b,name),g)
 assert out['scene_embedding'].shape==(1,64) and torch.isfinite(out['scene_embedding']).all()

@pytest.mark.parametrize('name',old.NAMES)
def test_eight_definitions_unchanged(name):
 torch.manual_seed(14);m=old.encoder(config(),vocabulary(),name).eval()
 torch.manual_seed(14);n=a.encoder(config(),vocabulary(),name).eval()
 assert m.state_dict().keys()==n.state_dict().keys()
 assert all(torch.equal(v,n.state_dict()[k]) for k,v in m.state_dict().items())
 b,g=inputs(name);g=None if name=='RM' else g
 with torch.no_grad():assert torch.equal(m(old.encoder_input(b,name),g)['scene_embedding'],n(a.encoder_input(b,name),g)['scene_embedding'])

def test_full_vs_semantic_first_placement(monkeypatch):
 import model_families
 full=old.encoder(config(),vocabulary(),'VM-all-context').eval();new=a.encoder(config(),vocabulary(),'vm_all_semantic_context').eval()
 new.load_state_dict(full.state_dict(),strict=False)
 bf,g=inputs('VM-all-context');bn,_=inputs('vm_all_semantic_context')
 captured=[];original=model_families.deterministic_relation_layer
 def tracked(layer,h,*args):captured.append(h.detach().clone());return original(layer,h,*args)
 monkeypatch.setattr(model_families,'deterministic_relation_layer',tracked)
 with torch.no_grad():zf=full(old.encoder_input(bf,'VM-all-context'),g)['scene_embedding'];zn=new(a.encoder_input(bn,'vm_all_semantic_context'),g)
 assert not torch.equal(captured[0],zn['semantic_initial']) and not torch.equal(zf,zn['scene_embedding'])
 original_input=captured[0];captured.clear();bf['entities']['relative_position_m']+=100
 with torch.no_grad():full(old.encoder_input(bf,'VM-all-context'),g)
 assert not torch.equal(original_input,captured[0])

def test_new_models_entity_branches_identical():
 vm=a.encoder(config(),vocabulary(),'vm_all_semantic_context').eval();fm=a.encoder(config(),vocabulary(),'fm_semantic_context').eval()
 state=fm.state_dict();state.update({k:v for k,v in vm.state_dict().items() if k in state and state[k].shape==v.shape});fm.load_state_dict(state)
 bv,g=inputs('vm_all_semantic_context');bf,_=inputs('fm_semantic_context')
 with torch.no_grad():v=vm(a.encoder_input(bv,'vm_all_semantic_context'),g);f=fm(a.encoder_input(bf,'fm_semantic_context'),g)
 assert torch.equal(v['entity'],f['entity']) and torch.equal(v['semantic_context'],f['semantic_context'])
 assert vm.scene_fusion[0].in_features==3*64 and fm.scene_fusion[0].in_features==5*64
 assert '/' not in a.NEW[0] and '/' not in a.NEW[1]
 assert a.LABELS[a.NEW[0]]=='VM-all-context(1/2)' and a.LABELS[a.NEW[1]]=='FM-context(1/2)'

def test_registry_and_added_parameter_counts():
 import yaml
 from pathlib import Path
 cfg=yaml.safe_load(Path('config/ablation10.yml').read_text())
 assert cfg['models']==list(a.NAMES) and len(set(a.NAMES))==10
 assert set(cfg['training_order'])==set(a.NEW+a.RESUME)
 for new,base in [('vm_all_semantic_context','VM-all-context'),('fm_semantic_context','FM')]:
  m=a.encoder(config(),vocabulary(),new);b=old.encoder(config(),vocabulary(),base)
  assert sum(p.numel() for p in m.parameters())-sum(p.numel() for p in b.parameters())==sum(p.numel() for p in m.context_gate.parameters())+sum(p.numel() for p in m.final_entity_norm.parameters())
