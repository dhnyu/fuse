"""Five information configurations authorized 2026-11-16.

Dissertation 3.2–3.4: reuse active modality, heterogeneous relation, aggregation,
raster CNN and final projection equations. User specification replaces old A/B
comparison matrix; FM and A5 parameter ordering and forward paths are preserved.
"""
import copy
import torch
from torch import nn
import torch.nn.functional as F
from model_families import SceneEncoder, FamilyContract, FAMILY_REGISTRY
from scene_model import RasterCNN, projected_block
from training_family_inputs import (project, projected_collate, family_encoder_batch,
                                   family_modality_assignments, assemble_family_batch)
from training_support import scene_numeric_id

NAMES = ('FM', 'VM', 'RM', 'VM-semantic', 'VM-geographic')
CONTRACTS = {
 'VM': FamilyContract('VM', ('relative','geometry','semantic','environmental'), False, 'heterogeneous', ('B','R','P','LC','DEM')),
 'VM-semantic': FamilyContract('VM-semantic', ('semantic','environmental'), False, 'none', ('B','R','P','LC','DEM')),
 'VM-geographic': FamilyContract('VM-geographic', ('relative','geometry'), False, 'heterogeneous', ('B','R','P')),
}
# Opt-in registry extension: importing this module never changes old contracts.
FAMILY_REGISTRY.update(CONTRACTS)

class RasterEncoder(nn.Module):
    """Only FM's LC/DEM CNNs; no vector rasterization, entity or relation modules."""
    def __init__(self, config):
        super().__init__();d=config['model']['d'];drop=config['model']['dropout']
        self.landcover_embedding=nn.Embedding(24,16)
        self.landcover_cnn=RasterCNN(16);self.dem_cnn=RasterCNN(1)
        self.landcover_projection=projected_block(64,2*d,d,drop,True)
        self.dem_projection=projected_block(64,2*d,d,drop,True)
        self.scene_fusion=projected_block(2*d,2*d,d,drop,True)
        self.contrastive_projection=nn.Sequential(nn.Linear(d,2*d),nn.LayerNorm(2*d),nn.GELU(),nn.Linear(2*d,d))
    def forward(self,batch,geometry=None,ds_raster=None,assignments=None):
        if set(batch)!={'scene_ids','rasters'} or any(x is not None for x in (geometry,ds_raster,assignments)):
            raise ValueError('RM encoder accepts only scene identity and LC/DEM rasters')
        r=batch['rasters'];fraction=r['landcover_class_fraction']
        lc=torch.einsum('bchw,cd->bdhw',fraction,self.landcover_embedding.weight[:22])
        valid=r['landcover_valid_mask'].bool();mask=r['landcover_intentional_mask'].bool()
        if torch.any(valid&mask):raise ValueError('LC mask/support overlap')
        lc=torch.where(valid[:,None],lc,self.landcover_embedding.weight[22][None,:,None,None])
        lc=torch.where(mask[:,None],self.landcover_embedding.weight[23][None,:,None,None],lc)
        scene=self.scene_fusion(torch.cat((self.landcover_projection(self.landcover_cnn(lc)),self.dem_projection(self.dem_cnn(r['dem_standardized_mean'][:,None]))),1))
        return {'scene_embedding':scene,'contrastive_embedding':F.normalize(self.contrastive_projection(scene),dim=1)}

class EntityEncoder(SceneEncoder):
    def forward(self,batch,geometry=None,ds_raster=None,assignments=None):
        if self.contract.name=='VM-semantic':
            if 'relative_position_m' in batch['entities'] or geometry is not None or batch['edges']['edge_index'].numel():
                raise ValueError('VM-semantic forbids spatial encoder inputs')
        return super().forward(batch,geometry,ds_raster,assignments)

def encoder(config,vocab,name):
    if name not in NAMES:raise ValueError(name)
    return RasterEncoder(config) if name=='RM' else EntityEncoder(config,vocab,name)

class MomentumModel(nn.Module):
    def __init__(self,config,vocab,name):
        super().__init__();self.online=encoder(config,vocab,name);self.target=copy.deepcopy(self.online)
        self.target.requires_grad_(False);self.target.eval()
    @torch.no_grad()
    def update_target(self,coefficient):
        for target,online in zip(self.target.parameters(),self.online.parameters(),strict=True):target.mul_(coefficient).add_(online,alpha=1-coefficient)
        for target,online in zip(self.target.buffers(),self.online.buffers(),strict=True):target.copy_(online)

def encoder_input(batch,name):
    if name=='RM':return {k:batch[k] for k in ('scene_ids','rasters')}
    b=family_encoder_batch(batch)
    # Geographic metadata belongs to loss, never encoder input.
    for k in ('scene_center_5186','scene_numeric_ids','family_projection','view_ids','resources','scene_ptr'):
        b.pop(k,None)
    if name=='VM-semantic':b['entities'].pop('relative_position_m',None)
    return b

def assemble(values,records):
    name=values['family']
    if name!='RM':
        b,g,_=assemble_family_batch(values,records);return b,g
    samples=[values['scene_centers'].attach(values['data'].sample(*r),'training' if r[0]=='training' else 'validation') for r in records]
    # Whitelist: vectors cannot reach RM's batch, even via metadata.
    b={'scene_ids':[s['scene_id'] for s in samples],
       'scene_center_5186':torch.stack([s['scene_center_5186'] for s in samples]).float(),
       'scene_numeric_ids':torch.tensor([scene_numeric_id(s['scene_id']) for s in samples]),
       'rasters':{k:torch.stack([s['rasters'][k] for s in samples]) for k in samples[0]['rasters']}}
    return b,None

def mask(batch,name,config,epoch,role,rank):
    return None if name=='RM' else family_modality_assignments(batch,config,epoch,role,rank)[1]

def original_batch(sample,name,vocabulary):
    if name=='RM':return {'scene_ids':[sample['scene_id']],'rasters':{k:v[None] for k,v in sample['rasters'].items()}},None
    s,m=project(sample,name);b=projected_collate([(s,m)],vocabulary);b['family_name']=name
    c=FAMILY_REGISTRY[name];offset=0;b['environment']={}
    for src,w in [('LC',23),('DEM',3)]:
        if 'environmental' in c.modalities and src in c.retained_sources:
            b['environment'][src]=b['entities']['object_raster'][:,offset:offset+w];offset+=w
    return b,m
