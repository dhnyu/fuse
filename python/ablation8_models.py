"""Eight-model extension: dissertation §§3.2–3.5, user design 2026-11-19.

Namespaced contracts preserve the five-model registry (especially historical
VM-geographic). Graph inputs remain spatial information independent of embeddings.
Fusion eq:type-aware-modality-weights and eq:entity-based-scene-representation
are unchanged; relation='none' instantiates and executes no relation layers.
"""
import copy
import torch
from torch import nn
from model_families import FamilyContract, FAMILY_REGISTRY, SceneEncoder
from ablation5_models import RasterEncoder
from training_family_inputs import (assemble_family_batch, family_encoder_batch,
    family_modality_assignments, project, projected_collate)
NAMES=('FM','RM','VM-all-context','VM-geographic-context','VM-semantic','VM-all','VM-geographic','VM-semantic-context')
NEW=('VM-all','VM-geographic','VM-semantic-context')
ALIASES={'FM':'FM','RM':'RM','VM-all-context':'VM','VM-geographic-context':'VM-geographic','VM-semantic':'VM-semantic'}
CONTRACTS={}
for name in NAMES:
    if name=='RM': continue
    modalities=(('relative','geometry') if 'geographic' in name else ('semantic','environmental') if 'semantic' in name else ('relative','geometry','semantic','environmental'))
    CONTRACTS[name]=FamilyContract('ablation8:'+name,modalities,name=='FM','heterogeneous' if name=='FM' or name.endswith('-context') else 'none',('B','R','P','LC','DEM') if 'environmental' in modalities else ('B','R','P'))
FAMILY_REGISTRY.update({c.name:c for c in CONTRACTS.values()})
def family(name):return CONTRACTS[name].name
class EntityEncoder(SceneEncoder):
    def forward(self,batch,geometry=None,ds_raster=None,assignments=None):
        if 'relative' not in self.contract.modalities and 'relative_position_m' in batch['entities']:
            raise ValueError('Inactive relative-position input')
        return super().forward(batch,geometry,ds_raster,assignments)
def encoder(config,vocab,name):
    if name not in NAMES:raise ValueError(name)
    return RasterEncoder(config) if name=='RM' else EntityEncoder(config,vocab,family(name))
class MomentumModel(nn.Module):
    def __init__(self,config,vocab,name):
        super().__init__();self.online=encoder(config,vocab,name);self.target=copy.deepcopy(self.online)
        self.target.requires_grad_(False);self.target.eval()
    @torch.no_grad()
    def update_target(self,coefficient):
        for t,o in zip(self.target.parameters(),self.online.parameters(),strict=True):t.mul_(coefficient).add_(o,alpha=1-coefficient)
        for t,o in zip(self.target.buffers(),self.online.buffers(),strict=True):t.copy_(o)
def encoder_input(batch,name):
    if name=='RM':return {k:batch[k] for k in ('scene_ids','rasters')}
    b=family_encoder_batch(batch)
    for k in ('scene_center_5186','scene_numeric_ids','family_projection','view_ids','resources','scene_ptr'):b.pop(k,None)
    if 'relative' not in CONTRACTS[name].modalities:b['entities'].pop('relative_position_m',None)
    return b
def assemble(values,records):
    if values['family']=='RM':
        from ablation5_models import assemble as old_assemble
        return old_assemble(values,records)
    v=dict(values,family=family(values['family']));b,g,_=assemble_family_batch(v,records);return b,g
def mask(batch,name,config,epoch,role,rank):
    return None if name=='RM' else family_modality_assignments(batch,config,epoch,role,rank)[1]
def original_batch(sample,name,vocabulary):
    if name=='RM':return {'scene_ids':[sample['scene_id']],'rasters':{k:v[None] for k,v in sample['rasters'].items()}},None
    s,m=project(sample,family(name));b=projected_collate([(s,m)],vocabulary);b['family_name']=family(name)
    c=CONTRACTS[name];offset=0;b['environment']={}
    for src,w in [('LC',23),('DEM',3)]:
        if 'environmental' in c.modalities and src in c.retained_sources:
            b['environment'][src]=b['entities']['object_raster'][:,offset:offset+w];offset+=w
    return b,m
