#!/usr/bin/env python3
"""Read-only figure refinement; thesis §3, scene construction / semantic attributes.
Reuses the existing renderer and accepted P3 observations. No targets changes.
One CPU worker; output must be a new directory external to Git.
"""
import argparse, json, sqlite3, tarfile, tempfile, subprocess
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
import shapely
from shapely.ops import transform
from pyproj import Transformer
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from PIL import Image, ImageDraw
from render_scene_publication_maps import SID, ROOT, CORE, sha, write, subset, read_tar, vectors

PREVIOUS=Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/scene_publication')/SID/'20261029_six_maps_600dpi'
LABELS=['Residential area','Industrial area','Commercial area','Culture and sports recreation area','Transportation area','Public facilities area','Paddy','Upland','Greenhouse','Orchard','Other cultivation lands','Deciduous forest','Coniferous forest','Mixed forests','Natural grassland','Artificial grassland','Inland wetland','Coastal wetland','Natural barren','Artificial barrens','Inland water','Marine water']
BLUE='#0072ff'

def canonical(kind,rows):
    layer,idcol={'B':('buildings','building_feature_id'),'R':('links','LINK_ID'),'P':('points','NF_ID')}[kind]
    with sqlite3.connect(f'file:{CORE}/korea_{kind}.gpkg?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        srs=db.execute('SELECT srs_id FROM gpkg_geometry_columns WHERE table_name=?',(layer,)).fetchone()[0]
        wkt=db.execute('SELECT definition FROM gpkg_spatial_ref_sys WHERE srs_id=?',(srs,)).fetchone()[0]
        trans=Transformer.from_crs(wkt,5186,always_xy=True)
        result=[]
        for row in rows:
            found=db.execute(f'SELECT * FROM {layer} WHERE {idcol}=?',(row['source_entity_id'],)).fetchall()
            assert len(found)==1
            a=dict(found[0]);blob=a.pop('geom');envelope=(blob[3]>>1)&7
            geom=shapely.from_wkb(blob[8+{0:0,1:32,2:48,3:48,4:64}[envelope]:])
            geom=transform(trans.transform,geom)
            err=geom.hausdorff_distance(shapely.from_wkb(row['source_geometry_wkb']))
            assert err<1e-5,(kind,row['source_entity_id'],err)
            fields={'B':['A9','A11','A14'],'R':['ROAD_RANK','LANES','ROAD_TYPE'],'P':['POI_CL_DC',*[f'CLASS_L{i}_{s}' for i in range(1,7) for s in ['CODE','LABEL','STATE']]]}[kind]
            assert all(a[f]==row[f] for f in fields)
            result.append((a,err))
        return result

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',required=True,type=Path);out=ap.parse_args().output.resolve()
    assert not out.exists() and str(out).startswith('/mnt/hdd002/dhnyu/fusedata/')
    old={str(p):sha(p) for p in PREVIOUS.rglob('*') if p.is_file()}
    meta=json.loads((PREVIOUS/'validation.json').read_text());source=Path(meta['accepted_source'])
    assert sha(source)==meta['accepted_sha256'];bounds=meta['scene_bounds'];box=shapely.box(*bounds)
    inputs=[CORE/f'korea_{k}.gpkg' for k in 'BRP'];stats={str(p):(p.stat().st_size,p.stat().st_mtime_ns) for p in inputs}
    scene={};rows={};attrs={};errors={};selection={}
    with tarfile.open(source) as tar:
        for kind,name in [('B','building'),('R','road'),('P','poi')]:
            rows[kind]=subset(read_tar(tar,f'vector/{name}_observed.parquet')).to_pylist()
            scene[kind]=shapely.from_wkb([r['observed_geometry'] for r in rows[kind]])
            assert all(shapely.is_valid(scene[kind])) and all(shapely.covered_by(scene[kind],box))
            verified=canonical(kind,rows[kind]);attrs[kind]=[v[0] for v in verified];errors[kind]=max(v[1] for v in verified)
            assert sha_bytes(rows[kind])==meta['vector_checks'][kind]['observed_wkb_sha256']
    # Deterministic selection: maximum visible area/length/isolation; ID ascending ties.
    eligible=[i for i,a in enumerate(attrs['B']) if a['A16'] is not None and a['A16']>0 and a['A9'] and a['A11'] and box.buffer(-5).covers(scene['B'][i])]
    selection['B']=min(eligible,key=lambda i:(-scene['B'][i].area,rows['B'][i]['source_entity_id']))
    selection['R']=min(range(len(rows['R'])),key=lambda i:(-scene['R'][i].length,rows['R'][i]['source_entity_id']))
    distances=np.array([[g.distance(h) if i!=j else np.inf for j,h in enumerate(scene['P'])] for i,g in enumerate(scene['P'])]).min(axis=1)
    eligible=[i for i,a in enumerate(attrs['P']) if a['CLASS_L3_STATE']=='VALUE' and a['CLASS_L4_STATE']=='VALUE' and box.buffer(-5).covers(scene['P'][i])]
    selection['P']=min(eligible,key=lambda i:(-distances[i],rows['P'][i]['source_entity_id']))
    b,r,p=[attrs[k][selection[k]] for k in 'BRP']
    # Exact mappings checked against the snapshot's authoritative source codebooks.
    assert (b['A8'],b['A9'],b['A10'],b['A11'])==('10000','교육연구시설','21','철근콘크리트구조')
    cb=json.loads((ROOT/'config/codebooks/spatial_categories.json').read_text())
    for field,code,label in [('A9',b['A8'],b['A9']),('A11',b['A10'],b['A11'])]:
        assert any(e['attribute']==field and code in e['source_codes'] and e['source_label']==label for e in cb['entries'])
    assert r['ROAD_RANK']=='104' and r['LANES']>0
    assert (p['POI_CL_DC'],p['CLASS_L3_LABEL'],p['CLASS_L4_LABEL'],p['POI_NM'])==('203104060000','기타정보서비스업','무료와이파이정보','무료와이파이')
    with sqlite3.connect(f'file:{CORE}/korea_P.gpkg?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        lookup=dict(db.execute('SELECT * FROM category_lookup WHERE POI_CL_DC=?',(p['POI_CL_DC'],)).fetchone())
        assert all(p[f]==lookup[g] for f,g in [('CLASS_L3_CODE','SCLASDC_CD'),('CLASS_L3_LABEL','SCLASDC'),('CLASS_L4_CODE','DCLASDC_CD'),('CLASS_L4_LABEL','DCLASDC')])
    text={'B':f"Building\n\nUse: Education and research\nStructure: Reinforced concrete\nHeight: {b['A16']:g} m",'R':f"Road\n\nClass: Special/metropolitan\n           city road\nLanes: {r['LANES']}",'P':'Point of Interest\n\nCategory: Other information services\nSubcategory: Free Wi-Fi information\nName: Free Wi-Fi'}
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':8,'pdf.fonttype':42})
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.entity_figures_',dir=out.parent) as tmp:
        stage=Path(tmp);checks={};selected={}
        for kind,name in [('B','scene_buildings'),('R','scene_roads'),('P','scene_pois')]:
            fig=plt.figure(figsize=(6.9,4),facecolor='white');ax=fig.add_axes([.06/6.9,.015,3.88/6.9,.97])
            ax.set(xlim=(bounds[0],bounds[2]),ylim=(bounds[1],bounds[3]),aspect='equal',xticks=[],yticks=[],facecolor='#fafafa')
            for spine in ax.spines.values():spine.set_color('#777777');spine.set_linewidth(.45)
            vectors(ax,scene[kind],kind)
            if kind=='P':
                ax.collections[-1].set_sizes([32]);ax.collections[-1].set_linewidths([.5])
                assert np.allclose(ax.collections[-1].get_offsets(),[[g.x,g.y] for g in scene[kind]])
            i=selection[kind];g=scene[kind][i]
            if kind=='B':
                start=len(ax.patches);vectors(ax,[g],kind)
                for patch in ax.patches[start:]:patch.set_facecolor(BLUE);patch.set_edgecolor('#004080');patch.set_linewidth(.65)
                anchor=g.representative_point()
            elif kind=='R':
                # White casing distinguishes one blue source link from the original blue roads.
                vectors(ax,[g],kind);ax.collections[-1].set_color('white');ax.collections[-1].set_linewidth(3.2)
                vectors(ax,[g],kind);ax.collections[-1].set_color(BLUE);ax.collections[-1].set_linewidth(2.1)
                anchor=g.interpolate(.5,normalized=True)
            else:
                ax.scatter([g.x],[g.y],s=32,c=BLUE,edgecolors='white',linewidths=.5,zorder=10)
                anchor=g
            note=ax.annotate(text[kind],xy=(anchor.x,anchor.y),xycoords='data',xytext=(4.18/6.9,.50),textcoords=fig.transFigure,
                va='center',ha='left',fontsize=8,linespacing=1.55,color='#222222',
                bbox=dict(boxstyle='round,pad=.6',fc='white',ec='#aaaaaa',lw=.6),
                arrowprops=dict(arrowstyle='-',color='#6385a4',lw=.65,connectionstyle='angle,angleA=180,angleB=90,rad=6'),annotation_clip=False)
            fig.canvas.draw();renderer=fig.canvas.get_renderer();bb=note.get_bbox_patch().get_window_extent(renderer)
            assert bb.x0>ax.get_window_extent().x1 and bb.x1<fig.bbox.x1 and bb.y0>0 and bb.y1<fig.bbox.y1
            physical=ax.get_window_extent().transformed(fig.dpi_scale_trans.inverted())
            assert np.allclose([physical.width,physical.height],[3.88,3.88])
            save(fig,stage,name,600);checks[kind]={'count':len(scene[kind]),'highlighted_entity_count':1,'map_frame_inches':[physical.width,physical.height],'canonical_geometry_max_error_m':errors[kind],'observed_wkb_sha256':sha_bytes(rows[kind]),'annotation_outside_frame':True}
            selected[kind]={'source_entity_id':rows[kind][i]['source_entity_id'],'local_entity_id':rows[kind][i]['local_entity_id'],'is_clipped':rows[kind][i]['is_clipped'],'canonical_attributes':{k:v for k,v in attrs[kind][i].items() if k not in ['fid']},'display_text':text[kind],'anchor_xy':[anchor.x,anchor.y]}
        palette=json.loads((ROOT/'config/retrieval_lc_official_palette.json').read_text())['rows'];assert len(palette)==len(LABELS)==22
        legend_checks={}
        for name,rs in [('legend_landcover',[r for r in palette if r['internal'] in meta['scene_lc_classes']]),('legend_landcover_all22',palette)]:
            fig,ax=plt.subplots(figsize=(4,max(1.1,len(rs)*.23)));ax.axis('off')
            handles=[Patch(facecolor=r['hex'],edgecolor='#777',lw=.3,label=f"{r['official']}  {LABELS[r['internal']-1]}") for r in rs]
            leg=ax.legend(handles=handles,loc='center',frameon=False,ncol=1,fontsize=8)
            fig.canvas.draw();renderer=fig.canvas.get_renderer();boxes=[t.get_window_extent(renderer) for t in leg.get_texts()]
            assert all(fig.bbox.contains(bb.x0,bb.y0) and fig.bbox.contains(bb.x1,bb.y1) for bb in boxes)
            assert all(not a.overlaps(b) for i,a in enumerate(boxes) for b in boxes[i+1:])
            for h,r in zip(handles,rs):assert np.allclose(np.array(h.get_facecolor()[:3])*255,r['rgb'])
            save(fig,stage,name,300)
            # Verify exact interior swatch RGB survives the exported PNG.
            pixels=np.array(Image.open(stage/f'{name}.png').convert('RGB'))
            assert all(np.any(np.all(pixels==r['rgb'],axis=2)) for r in rs)
            legend_checks[name]=[dict(r,english=LABELS[r['internal']-1]) for r in rs]
        sheet=Image.new('RGB',(1800,1940),'white');draw=ImageDraw.Draw(sheet)
        names=['scene_buildings','scene_roads','scene_pois','legend_landcover','legend_landcover_all22']
        # 150 px/in PDF previews preserve publication sizing and reserve nonoverlapping rows.
        for i,name in enumerate(names):
            im=Image.open(stage/f'{name}_preview.png').convert('RGB')
            if i<3:
                im.thumbnail((1050,610));xy=(10,i*640+25)
            else:
                im.thumbnail((710,700));xy=(1080,25 if i==3 else 730)
            sheet.paste(im,xy);draw.text((xy[0]+8,xy[1]-17),name,fill='black')
        sheet.save(stage/'contact_sheet.png')
        assert all(sha(p)==h for p,h in old.items());assert sha(source)==meta['accepted_sha256']
        assert stats=={str(p):(p.stat().st_size,p.stat().st_mtime_ns) for p in inputs}
        write(stage/'validation.json',{'status':'AUTOMATED_PASS_VISUAL_REVIEW_PENDING','scene_id':SID,'created_at':datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),'scene_bounds':bounds,'crs':'EPSG:5186','previous':str(PREVIOUS),'previous_sha256':old,'accepted_source':str(source),'accepted_sha256':meta['accepted_sha256'],'selected':selected,'maps':checks,'legends':legend_checks,'marker':{'original_area_pt2':8,'updated_area_pt2':32,'original_edge_pt':.25,'updated_edge_pt':.5,'diameter_ratio':2},'source_size_mtime_unchanged':True,'selection_rules':{'B':'Largest observed area among valid buildings wholly inside 5m inset with positive source height and use/structure; ID ascending tie.','R':'Longest observed valid scene segment; ID ascending tie.','P':'Largest nearest-neighbor distance among valid POIs inside 5m inset with L3/L4 VALUE; ID ascending tie.'},'scripts':{str(Path(__file__).resolve()):sha(__file__),str(ROOT/'scripts/render_scene_publication_maps.py'):sha(ROOT/'scripts/render_scene_publication_maps.py')},'files':{p.name:sha(p) for p in stage.iterdir() if p.is_file()}})
        stage.rename(out)
    print(json.dumps({'output':str(out),'selected':{k:v['source_entity_id'] for k,v in selected.items()}},indent=2))

def sha_bytes(rows):
    import hashlib
    return hashlib.sha256(b''.join(r['observed_geometry'] for r in rows)).hexdigest()

def save(fig,stage,name,dpi):
    fig.savefig(stage/f'{name}.pdf',dpi=dpi,metadata={'CreationDate':None,'ModDate':None});fig.savefig(stage/f'{name}.png',dpi=dpi);plt.close(fig)
    subprocess.run(['pdftoppm','-singlefile','-png','-r','150',str(stage/f'{name}.pdf'),str(stage/f'{name}_preview')],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    print('Rendered '+name,flush=True)

if __name__=='__main__':main()
