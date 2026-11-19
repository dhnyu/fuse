"""One-scene, presentation-only figures; never selects or compares other scenes.

Dissertation: methodology/01-scene-construction.typ (def-spatial-scene, W/c/L_W),
methodology/05-scene-embedding.typ (eq:landcover-scene-cell-embedding; DEM grid),
results/01-experimental-setup.typ (Seoul, EPSG:5186, 500 m window).
Only display colours, line widths, and layout change; no scientific input edits.
"""
from pathlib import Path
import copy, hashlib, json, re, subprocess, datetime, xml.etree.ElementTree as ET
import numpy as np
import torch
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle, ConnectionPatch
from PIL import Image

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
BASE = Path('/mnt/hdd002/dhnyu/fusedata')
VIEW = BASE/'retrieval_data/reduced/s10_all_model_viewers/viewer_models_ca8e9bba52741dd6a0ff563b'
SID = 'scn_068144ef07b5a87228d748ab'
INPUT = BASE/'retrieval_data/reduced/s10/s10gen_a24b979d4c1557387cbbec35/original_inputs'/f'{SID}.pt'
NS = '{http://www.w3.org/2000/svg}'
ET.register_namespace('', NS[1:-1])
INK, MUTED, ACCENT = '#283f49', '#6c7c81', '#b95840'
BUILDING, ROAD, POI = '#637883', '#235b6b', '#963d64'
plt.rcParams.update({'font.family':'DejaVu Sans', 'font.size':13, 'text.color':INK,
                     'axes.edgecolor':INK, 'savefig.facecolor':'white'})
torch.set_num_threads(1)

def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(name, value):
    (OUT/name).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n')

paths = [INPUT,VIEW/'index.json',VIEW/'palette.json'] + [VIEW/f/f'{SID}.json' for f in ['summaries','details','lc']]
paths += sorted((BASE/'koreaadmin').glob('bnd_sido_00_2025_2Q.*'))
paths += sorted((BASE/'koreaadmin').glob('bnd_sigungu_00_2025_2Q.*'))
before = {str(p):sha(p) for p in paths if p.is_file()}
summary, details, lcmeta = [read(VIEW/f/f'{SID}.json') for f in ['summaries','details','lc']]
idx = read(VIEW/'index.json')
rows = [dict(zip(idx['columns'],r)) for r in idx['rows'] if SID in r]
assert len(rows)==1
row = rows[0]
for folder,key in [('summaries','summary_sha256'),('details','detail_sha256'),('lc','lc_sha256')]:
    assert sha(VIEW/folder/f'{SID}.json')==row[key]
sample = torch.load(INPUT,map_location='cpu',weights_only=False)
assert sample['scene_id']==summary['scene_id']==details['scene_id']==lcmeta['scene_id']==SID
assert sha(INPUT)==lcmeta['original_input_sha256']==details['thematic']['binding']['original_input_sha256']
assert sample['view_id']=='original'
assert details['thematic']['binding']['frame_m']==500
center=sample['scene_center_5186'].numpy()
assert np.allclose(center,summary['center'],rtol=0,atol=1e-8)
counts={k:int((sample['entities']['entity_type']==i).sum()) for i,k in enumerate(['building','road','poi'])}
assert counts==summary['counts']=={'building':90,'road':20,'poi':51}
spatial=read(OUT/'spatial_validation.json')
assert spatial['scene_id']==SID and spatial['area_m2']==250000

# Retain every accepted SVG geometry; modify display attributes only.
svg=ET.fromstring(summary['svg'])
assert svg.get('viewBox')=='0 0 500 500'
group=svg.find(NS+'g')
assert group.get('transform')=='translate(0 500) scale(1 -1)'
assert len(group)==161
def geometry_signature(g):
    return [(n.tag,{k:v for k,v in n.attrib.items() if k in ['d','points','cx','cy','transform']}) for n in g.iter()]
signature=geometry_signature(group)
styled=copy.deepcopy(group)
for i,node in enumerate(styled):
    kind=int(sample['entities']['entity_type'][i])
    colors={v for n in node.iter() for k,v in n.attrib.items() if k in ['fill','stroke']}
    assert ['#667085','#e4a11b','#c83e63'][kind] in colors
    # Coordinates in accepted SVG must lie inside the actual observation frame.
    for n in node.iter():
        if 'd' in n.attrib:
            coords=np.array([float(x) for x in re.findall(r'[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?',n.get('d'))])
            assert coords.min()>=-0.001 and coords.max()<=500.001
        if 'cx' in n.attrib:
            assert 0<=float(n.get('cx'))<=500 and 0<=float(n.get('cy'))<=500
        n.set('opacity','1')
        if n.tag==NS+'g': continue
        if kind==0:
            n.set('fill',BUILDING);n.set('fill-opacity','.55');n.set('stroke',BUILDING);n.set('stroke-width','.75')
        elif kind==1:
            n.set('fill','none');n.set('stroke',ROAD);n.set('stroke-width','1.9');n.set('stroke-linejoin','round')
        else:
            n.set('fill',POI);n.set('stroke','#ffffff');n.set('stroke-width','.7')
            if n.tag==NS+'circle':n.set('r','2.4')
assert geometry_signature(styled)==signature
overlay=ET.Element(NS+'svg',{'viewBox':'0 0 500 500','width':'1800','height':'1800'})
overlay.append(styled)
ET.ElementTree(overlay).write(OUT/'vectors.svg',encoding='utf-8',xml_declaration=True)
subprocess.run(['rsvg-convert','-o',str(OUT/'vectors.png'),str(OUT/'vectors.svg')],check=True)
vector=np.array(Image.open(OUT/'vectors.png'))
assert vector.shape==(1800,1800,4)

# Fraction-weighted display colours preserve mixed-cell information (not argmax).
rasters=sample['rasters']
fraction=rasters['landcover_class_fraction'].numpy()
valid=rasters['landcover_valid_mask'].numpy().astype(bool)
dem=rasters['dem_standardized_mean'].numpy()
dem_valid=rasters['dem_valid_mask'].numpy().astype(bool)
assert fraction.shape==(22,100,100) and dem.shape==(17,17)
assert valid.all() and dem_valid.all()
assert np.allclose(fraction.sum(axis=0),1,atol=2e-6)
palette=read(VIEW/'palette.json')['rows']
rgb=np.array([x['rgb'] for x in sorted(palette,key=lambda x:x['internal'])])/255
lc=np.einsum('chw,cd->hwd',fraction,rgb)
lc=np.clip(.50*lc+.50,0,1)  # white mixture is display-only, not data processing
np.savez_compressed(OUT/'selected_scene_rasters.npz',landcover_fraction=fraction,
                    landcover_valid=valid,dem_standardized=dem,dem_valid=dem_valid)

def frame(ax,color=ACCENT,width=1.6):
    ax.set_xlim(0,500);ax.set_ylim(0,500);ax.set_aspect('equal')
    ax.set_xticks([]);ax.set_yticks([])
    for spine in ax.spines.values():spine.set_color(color);spine.set_linewidth(width)

def scene(ax):
    ax.imshow(lc,origin='upper',extent=[0,500,0,500],interpolation='nearest')
    ax.imshow(vector,origin='upper',extent=[0,500,0,500],interpolation='antialiased')
    frame(ax)

def north(ax,x=.96,y=.96):
    ax.annotate('N',xy=(x,y),xytext=(x,y-.11),xycoords='axes fraction',ha='center',va='center',
                fontsize=12,color=INK,arrowprops={'arrowstyle':'-|>','color':INK,'lw':1.2})

def scalebar(ax,x,y,length,label):
    ax.plot([x,x+length],[y,y],color=INK,lw=2.2,clip_on=False)
    for xx in [x,x+length]:ax.plot([xx,xx],[y-length*.025,y+length*.025],color=INK,lw=1.2,clip_on=False)
    ax.text(x+length/2,y+length*.09,label,ha='center',va='bottom',fontsize=11)

def polygons(path):
    for f in read(path)['features']:
        g=f['geometry'];parts=g['coordinates'] if g['type']=='MultiPolygon' else [g['coordinates']]
        for poly in parts:
            yield np.asarray(poly[0])

fig=plt.figure(figsize=(16,9),facecolor='white')
ax=fig.add_axes([.035,.085,.64,.85])
allxy=[]
for xy in polygons(OUT/'seoul_boundary.geojson'):
    allxy.append(xy);ax.add_patch(Polygon(xy,facecolor='#eff3f2',edgecolor='#70878a',lw=1.35))
for xy in polygons(OUT/'seoul_districts.geojson'):
    ax.plot(xy[:,0],xy[:,1],color='#c4d0cf',lw=.6)
xy=np.vstack(allxy);low=xy.min(0);high=xy.max(0)
ax.set_xlim(low[0]-1600,high[0]+1600);ax.set_ylim(low[1]-2100,high[1]+1500)
ax.set_aspect('equal');ax.axis('off')
x0,y0=center-250
ax.add_patch(Rectangle((x0,y0),500,500,facecolor=ACCENT,edgecolor=ACCENT,lw=1.5,zorder=5))
ax.text(low[0]+200,high[1]-700,'SEOUL',fontsize=18,color=INK,fontweight='medium')
scalebar(ax,low[0]+1000,low[1]+400,5000,'5 km')
north(ax,.93,.97)
inset=fig.add_axes([.725,.30,.245,.4355556])
scene(inset)
fig.add_artist(ConnectionPatch(xyA=(center[0]+250,center[1]),coordsA=ax.transData,
                xyB=(0,.5),coordsB=inset.transAxes,color=ACCENT,lw=1.25,zorder=1))
fig.text(.725,.79,'500 m × 500 m',fontsize=21,color=INK)
fig.text(.725,.755,'spatial scene',fontsize=15,color=MUTED)
fig.text(.725,.248,'Cheongunhyoja-dong',fontsize=16)
fig.text(.725,.210,'Jongno-gu, Seoul',fontsize=13,color=MUTED)
fig.savefig(OUT/'figure_scene_study_area.png',dpi=200)
plt.close(fig)

fig=plt.figure(figsize=(16,9),facecolor='white')
ax=fig.add_axes([.075,.13,.4275,.76])
scene(ax)
# Dimension markings refer to the map frame, not the surrounding canvas.
ax.annotate('',xy=(0,521),xytext=(500,521),xycoords='data',annotation_clip=False,
            arrowprops={'arrowstyle':'|-|','lw':1.1,'color':MUTED})
ax.text(250,529,'500 m',ha='center',va='bottom',fontsize=15,clip_on=False)
ax.annotate('',xy=(-20,0),xytext=(-20,500),xycoords='data',annotation_clip=False,
            arrowprops={'arrowstyle':'|-|','lw':1.1,'color':MUTED})
ax.text(-31,250,'500 m',ha='right',va='center',rotation=90,fontsize=15,clip_on=False)
ax.text(0,-35,'N ↑',ha='left',va='center',fontsize=12,clip_on=False)
scalebar(ax,380,-35,100,'100 m')
fig.text(.585,.864,'500 m × 500 m',fontsize=24)
fig.text(.585,.818,'One spatial scene',fontsize=16,color=MUTED)
key=fig.add_axes([.585,.58,.36,.18]);key.set_xlim(0,1);key.set_ylim(0,1);key.axis('off')
for yy,label,count,kind in [(0.83,'Buildings',90,0),(.49,'Roads',20,1),(.15,'POIs',51,2)]:
    if kind==0:key.add_patch(Rectangle((.005,yy-.065),.055,.13,facecolor=BUILDING,alpha=.75))
    elif kind==1:key.plot([.005,.06],[yy,yy],color=ROAD,lw=3)
    else:key.plot(.032,yy,'o',color=POI,ms=8)
    key.text(.10,yy,label,va='center',fontsize=17)
    key.text(.82,yy,str(count),va='center',ha='right',fontsize=16,color=MUTED)
fig.text(.585,.511,'Environmental rasters',fontsize=15,color=INK)
lax=fig.add_axes([.585,.195,.16,.2844444])
lax.imshow(lc,origin='upper',extent=[0,500,0,500],interpolation='nearest');frame(lax,'#bdc9c8',.8)
dax=fig.add_axes([.79,.195,.16,.2844444])
dax.imshow(dem,origin='upper',extent=[0,500,0,500],interpolation='nearest',cmap='Greys',vmin=dem.min(),vmax=dem.max());frame(dax,'#bdc9c8',.8)
fig.text(.585,.156,'Land cover',fontsize=14)
fig.text(.585,.121,'100 × 100 cells',fontsize=11,color=MUTED)
fig.text(.79,.156,'DEM',fontsize=14)
fig.text(.79,.121,'17 × 17 cells · darker = higher',fontsize=10,color=MUTED)
fig.savefig(OUT/'figure_scene_example.png',dpi=200)
plt.close(fig)

assert all(sha(p)==h for p,h in before.items()),'Source changed'
outputs={}
for name in ['figure_scene_study_area.png','figure_scene_example.png']:
    p=OUT/name
    with Image.open(p) as im:
        assert im.size==(3200,1800) and im.getbbox()
        outputs[name]={'dimensions':list(im.size),'sha256':sha(p),'bytes':p.stat().st_size}
validation={'status':'PASS','created_at':datetime.datetime.now().astimezone().isoformat(),
 'scene_ids_used':[SID],'scene_center_5186':center.tolist(),'extent_5186':spatial['extent'],
 'window_m':[500,500],'area_m2':250000,'center_within_seoul':True,'counts':counts,
 'accepted_svg_geometry_unchanged':True,'vector_coordinates_inside_window':True,
 'original_input_and_viewer_hashes_verified':True,'source_files_unchanged':True,
 'landcover_shape':list(fraction.shape),'landcover_valid_cells':int(valid.sum()),
 'dem_shape':list(dem.shape),'dem_valid_cells':int(dem_valid.sum()),
 'dem_display':'scene-relative grayscale of training-standardized elevations; no metric elevation labels',
 'landcover_display':'official palette, fraction-weighted RGB, 50 percent white mixture; nearest-neighbour display',
 'outputs':outputs,'input_sha256':before,
 'git_commit':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()}
write('validation.json',validation)
print(json.dumps({k:v for k,v in validation.items() if k!='input_sha256'},ensure_ascii=False,indent=2))
