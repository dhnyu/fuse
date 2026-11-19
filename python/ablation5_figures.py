"""Publication figures from full ORIGINAL observations, never model inputs."""
import json
from pathlib import Path
import numpy as np,pandas as pd,torch,yaml,shapely
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap,BoundaryNorm
from matplotlib.patches import Patch,PathPatch
from matplotlib.path import Path as MPath
from matplotlib.collections import LineCollection
from ablation5_runtime import ROOT,config,save_json,sha,parameters,stamp
from ablation5_models import NAMES

def draw_vectors(ax,rows):
 for typ in ('B','R','P'):
  geoms=[shapely.from_wkb(r['observed_geometry']) for r in rows if r['entity_type']==typ]
  if typ=='B':
   for geom in geoms:
    for poly in (geom.geoms if geom.geom_type=='MultiPolygon' else [geom]):
     vertices=[];codes=[]
     poly=shapely.geometry.polygon.orient(poly)
     for ring in [poly.exterior,*poly.interiors]:
      a=np.asarray(ring.coords);vertices.extend(a);codes.extend([MPath.MOVETO]+[MPath.LINETO]*(len(a)-2)+[MPath.CLOSEPOLY])
     ax.add_patch(PathPatch(MPath(vertices,codes),facecolor='#777777',edgecolor='#444444',lw=.15))
  elif typ=='R':
   lines=[np.asarray(x.coords) for g in geoms for x in (g.geoms if g.geom_type=='MultiLineString' else [g])]
   ax.add_collection(LineCollection(lines,colors='#2166ac',linewidths=.5))
  elif geoms:ax.scatter([g.x for g in geoms],[g.y for g in geoms],s=.8,c='#b2182b',linewidths=0)

def figures():
 from retrieval_lineage import OriginalCatalog
 from retrieval_originals import OriginalReader
 c=config();root=Path(c['output_root']);out=root/'figures';out.mkdir(exist_ok=True);marker=out/'manifest.json'
 if marker.exists():return str(marker)
 analysis=root/'analysis';selection=json.loads((analysis/'query_selection.json').read_text())['queries'];files=[]
 plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'pdf.fonttype':42})
 def export(fig,name):
  for ext in ('png','pdf'):
   p=out/f'{name}.{ext}';fig.savefig(p,dpi=400,bbox_inches='tight');files.append(p)
  plt.close(fig)
 for setting in ('standard','nonlocal'):
  fig,axes=plt.subplots(1,3,figsize=(12,4))
  for ax,k in zip(axes,(1,5,10)):
   m=pd.read_csv(analysis/f'{setting}_agreement_top{k}.csv',index_col=0);im=ax.imshow(m,vmin=0,vmax=1,cmap='Blues')
   ax.set_xticks(range(5),NAMES,rotation=45,ha='right');ax.set_yticks(range(5),NAMES)
   for i in range(5):
    for j in range(5):ax.text(j,i,f'{m.iloc[i,j]:.2f}',ha='center',va='center',color='white' if m.iloc[i,j]>.6 else 'black')
   ax.set_title('Rank-1 agreement' if k==1 else f'Top-{k} overlap (intersection / {k})')
  fig.suptitle(setting.title()+' retrieval — descriptive agreement');fig.tight_layout();export(fig,f'{setting}_agreement')
 profiles=pd.read_csv(analysis/'descriptor_profiles.csv');a=profiles[(profiles.setting=='nonlocal')&(profiles.region=='rank1_common_valid')]
 fig,axes=plt.subplots(6,4,figsize=(15,17));colors=['#343434','#0072b2','#009e73','#d55e00','#cc79a7']
 for ax,(name,g) in zip(axes.ravel(),a.groupby('descriptor',sort=False)):
  g=g.set_index('model').loc[list(NAMES)];ax.bar(range(5),g['mean'],color=colors)
  ax.set_xticks(range(5),NAMES,rotation=65,ha='right',fontsize=6);ax.set_title(name.replace('_',' '),fontsize=8)
  ax.set_ylabel(g.units.iloc[0],fontsize=7);ax.text(.98,.95,f'n={g.valid_n.iloc[0]}',transform=ax.transAxes,ha='right',va='top',fontsize=6)
 for ax in axes.ravel()[len(a.descriptor.unique()):]:ax.set_visible(False)
 fig.suptitle('Non-local Rank-1 descriptor differences\nMeans over identical descriptor-valid query subsets; separate units, no aggregate score');fig.tight_layout(rect=(0,0,1,.96));export(fig,'nonlocal_descriptor_profiles')
 records={}
 for setting in ('standard','nonlocal'):
  for name in NAMES:
   z=pd.read_parquet(analysis/f'{name}_{setting}_top10.parquet');records[setting,name]=z[z['rank']==1].set_index('query_scene_id')
 needed={q['query_scene_id'] for q in selection}
 for q in selection:
  for setting in ('standard','nonlocal'):
   for name in NAMES:needed.add(records[setting,name].loc[q['query_scene_id'],'candidate_scene_id'])
 _,roots,_=parameters('FM');catalog=OriginalCatalog(roots,yaml.safe_load((ROOT/'config/training.yml').read_text()));scenes={}
 with OriginalReader(catalog) as reader:
  for sid in reader.ordered_ids(list(needed)):scenes[sid]=reader.read(sid)
 palette=json.loads((ROOT/'config/retrieval_lc_official_palette.json').read_text())['rows'];cmap=ListedColormap([r['hex'] for r in palette]);cmap.set_bad('white')
 norm=BoundaryNorm(np.arange(.5,23.5),22)
 for q in selection:
  sid=q['query_scene_id']
  for setting in ('nonlocal','standard'):
   fig,axes=plt.subplots(1,6,figsize=(18,3.7))
   items=[('Query',sid,None)]+[(name,records[setting,name].loc[sid,'candidate_scene_id'],records[setting,name].loc[sid,'geographic_distance_m']) for name in NAMES]
   for ax,(name,ident,distance) in zip(axes,items):
    s=scenes[ident];x0,y0,x1,y1=s['bounds'];r=s['rasters'];fraction=r['landcover_class_fraction'];lc=np.argmax(fraction,axis=0)+1
    lc=np.ma.masked_where(~r['landcover_valid_mask'].astype(bool),lc);ax.imshow(lc,extent=(x0,x1,y0,y1),origin='upper',cmap=cmap,norm=norm,interpolation='nearest')
    draw_vectors(ax,s['entities']);ax.set_xlim(x0,x1);ax.set_ylim(y0,y1);ax.set_aspect('equal');ax.set_xticks([]);ax.set_yticks([])
    ax.set_title(name,fontsize=10);ax.text(.5,-.04,ident,transform=ax.transAxes,ha='center',fontsize=5.5)
    if distance is not None:ax.text(.5,-.10,f'{distance/1000:.3f} km from query',transform=ax.transAxes,ha='center',fontsize=7)
    ax.plot([x0+20,x0+120],[y0+20,y0+20],color='black',lw=2);ax.text(x0+70,y0+30,'100 m',ha='center',fontsize=6)
    inset=ax.inset_axes([.76,.76,.22,.22]);dem=np.ma.masked_where(~r['dem_valid_mask'].astype(bool),r['dem_raw_mean']);inset.imshow(dem,cmap='terrain',vmin=-30,vmax=811,origin='upper');inset.set_xticks([]);inset.set_yticks([]);inset.set_title('DEM',fontsize=5)
   fig.suptitle(q['category'].replace('_',' ').title()+f' — {setting} Rank-1 retrieval',fontsize=12)
   fig.legend(handles=[Patch(color='#777777',label='Buildings'),Patch(color='#2166ac',label='Road links'),Patch(color='#b2182b',label='POIs')],loc='lower center',ncol=3,frameon=False)
   fig.subplots_adjust(bottom=.21,top=.85,wspace=.08);export(fig,f'{setting}_{q["category"]}')
 labels=['Residential','Industrial','Commercial','Cultural / sports / leisure','Transport','Public facilities','Rice paddy','Cropland','Greenhouse cultivation','Orchard','Other cultivation','Broadleaf forest','Conifer forest','Mixed forest','Natural grassland','Managed grassland','Inland wetland','Coastal wetland','Natural bare land','Artificial bare land','Inland water','Marine water']
 fig,ax=plt.subplots(figsize=(11,3.6));ax.axis('off');ax.legend(handles=[Patch(color=r['hex'],label=f"{r['official']} {name}") for r,name in zip(palette,labels)],loc='center',ncol=4,frameon=False,fontsize=8);ax.set_title('Shared land-cover legend and DEM inset scale')
 fig.subplots_adjust(bottom=.25)
 colorbar=fig.colorbar(plt.cm.ScalarMappable(norm=plt.Normalize(-30,811),cmap='terrain'),cax=fig.add_axes([.32,.12,.36,.035]),orientation='horizontal');colorbar.set_label('Elevation (m); fixed scale for every scene')
 export(fig,'shared_landcover_legend')
 save_json(marker,dict(time=stamp(),query_selection=str(analysis/'query_selection.json'),implementation_sha256=sha(Path(__file__)),source='accepted P3 originals; visualization always includes B/R/P, LC and DEM regardless of model',map_extent_m=[500,500],raster_display='argmax original LC class fractions; nearest-neighbor rendering; DEM inset uses original raw means',dem_limits_m=[-30,811],palette=str(ROOT/'config/retrieval_lc_official_palette.json'),files=[dict(path=str(f),sha256=sha(f)) for f in files]),True)
 return str(marker)
