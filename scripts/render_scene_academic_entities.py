#!/usr/bin/env python3
"""Academic entity illustrations; thesis §3 scene construction and attributes.
Presentation only: reuse accepted observations and read-only canonical verification.
Keep the 3.88-inch square map; use a compact text footer, without cards/leaders.
"""
import argparse
import json
import sqlite3
import tarfile
import tempfile
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np
import shapely
from PIL import Image
from refine_scene_entity_annotations import canonical, sha_bytes, save
from render_scene_publication_maps import CORE, ROOT, SID, sha, write, subset, read_tar, vectors

PREVIOUS=Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/scene_publication')/SID/'20261029_english_entity_annotations_v2'
KOREAN_FONT=Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/scene_publication/20261030_figure_fonts/NanumGothic-Regular.ttf')
KOREAN_FONT_SHA='76f45ef4a6bcff344c837c95a7dcc26e017e38b5846d5ae0cdcb5b86be2e2d31'
BLUE='#377EB8'
MAP_IN=3.88
FIG_IN=(4,4.78)

def commercial_rank(a):
    labels=[a[f'CLASS_L{i}_LABEL'] or '' for i in range(3,6)]
    if labels[0]=='음식점업' and '주점' not in labels[1]: return 0
    if labels[2]=='카페' or '커피' in ''.join(labels): return 1
    if '소매' in ''.join(labels) and '편의점' not in ''.join(labels): return 2
    if '편의점' in ''.join(labels): return 3
    return None

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',required=True,type=Path)
    out=ap.parse_args().output.resolve()
    assert not out.exists() and out.is_relative_to(Path('/mnt/hdd002/dhnyu/fusedata'))
    old={str(p):sha(p) for p in PREVIOUS.rglob('*') if p.is_file()}
    meta=json.loads((PREVIOUS/'validation.json').read_text());source=Path(meta['accepted_source'])
    assert sha(source)==meta['accepted_sha256']
    bounds=meta['scene_bounds'];box=shapely.box(*bounds)
    inputs=[CORE/f'korea_{k}.gpkg' for k in 'BRP']
    stats={str(p):[p.stat().st_size,p.stat().st_mtime_ns] for p in inputs}
    rows={};scene={};attrs={};errors={};selected={}
    with tarfile.open(source) as tar:
        for k,n in [('B','building'),('R','road'),('P','poi')]:
            rows[k]=subset(read_tar(tar,f'vector/{n}_observed.parquet')).to_pylist()
            scene[k]=shapely.from_wkb([r['observed_geometry'] for r in rows[k]])
            assert all(shapely.is_valid(scene[k])) and all(shapely.covered_by(scene[k],box))
            assert sha_bytes(rows[k])==meta['maps'][k]['observed_wkb_sha256']
            verified=canonical(k,rows[k]);attrs[k]=[a for a,e in verified];errors[k]=max(e for a,e in verified)
    for k in 'BR':
        selected[k]=next(i for i,r in enumerate(rows[k]) if r['source_entity_id']==meta['selected'][k]['source_entity_id'])
        assert attrs[k][selected[k]]==dict(meta['selected'][k]['canonical_attributes'],fid=attrs[k][selected[k]]['fid'])
    # Prefer restaurants, then cafes, among visually separate commercial records.
    # 12m > 10.12m nominal marker diameter at the retained publication scale.
    candidates=[]
    for i,a in enumerate(attrs['P']):
        rank=commercial_rank(a)
        if rank is None: continue
        distance=min(scene['P'][i].distance(g) for j,g in enumerate(scene['P']) if j!=i)
        eligible=(distance>=12 and box.buffer(-6).covers(scene['P'][i]) and a['CLASS_L4_STATE']=='VALUE')
        candidates.append({'index':i,'source_entity_id':a['NF_ID'],'name':a['POI_NM'],'priority':rank,'nearest_m':distance,'eligible':eligible})
    eligible=[c for c in candidates if c['eligible']]
    assert eligible,'No isolated commercial candidate: inspect taxonomy before selecting fallback.'
    winner=min(eligible,key=lambda c:(c['priority'],-c['nearest_m'],c['source_entity_id']))
    selected['P']=winner['index'];b,r,p=[attrs[k][selected[k]] for k in 'BRP']
    assert (b['A8'],b['A9'],b['A10'],b['A11'],b['A16'])==('10000','교육연구시설','21','철근콘크리트구조',12.6)
    assert (r['ROAD_RANK'],r['LANES'])==('104',2)
    assert (p['POI_CL_DC'],p['CLASS_L4_LABEL'],p['CLASS_L5_LABEL'],p['POI_NM'])==('203091030100','비알코올음료점업','카페','케이제이')
    with sqlite3.connect(f'file:{CORE}/korea_P.gpkg?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        lookup=dict(db.execute('SELECT * FROM category_lookup WHERE POI_CL_DC=?',(p['POI_CL_DC'],)).fetchone())
        for field,raw in [('CLASS_L4_CODE','DCLASDC_CD'),('CLASS_L4_LABEL','DCLASDC'),('CLASS_L5_CODE','FCLASFC_CF'),('CLASS_L5_LABEL','DFCLASDC')]: assert p[field]==lookup[raw]
    cb=json.loads((ROOT/'config/codebooks/spatial_categories.json').read_text())
    for field,code,label in [('A9',b['A8'],b['A9']),('A11',b['A10'],b['A11'])]:
        assert any(e['attribute']==field and code in e['source_codes'] and e['source_label']==label for e in cb['entries'])
    texts={'B':['Building','Use: Education and research','Structure: Reinforced concrete',f"Height: {b['A16']:g} m"],
           'R':['Road','Class: Special/metropolitan city road',f"Lanes: {r['LANES']}"],
           'P':['Point of Interest','Category: Non-alcoholic beverage service','Subcategory: Cafe',f"Name: {p['POI_NM']}"]}
    assert sha(KOREAN_FONT)==KOREAN_FONT_SHA
    font_manager.fontManager.addfont(str(KOREAN_FONT))
    plt.rcParams.update({'font.family':['DejaVu Sans','NanumGothic'],'font.size':8,'pdf.fonttype':42,'ps.fonttype':42})
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.academic_entities_',dir=out.parent) as tmp:
        stage=Path(tmp);checks={};audit={}
        for k,name in [('B','scene_buildings'),('R','scene_roads'),('P','scene_pois')]:
            fig=plt.figure(figsize=FIG_IN,facecolor='white')
            ax=fig.add_axes([.06/4,.84/4.78,MAP_IN/4,MAP_IN/4.78])
            ax.set(xlim=(bounds[0],bounds[2]),ylim=(bounds[1],bounds[3]),aspect='equal',xticks=[],yticks=[],facecolor='white')
            for spine in ax.spines.values():spine.set_color('#aaaaaa');spine.set_linewidth(.35)
            vectors(ax,scene[k],k)
            if k=='B':
                for patch in ax.patches:patch.set_facecolor('#858585');patch.set_edgecolor('none');patch.set_linewidth(0)
            elif k=='R':ax.collections[-1].set_color('#8A8A8A');ax.collections[-1].set_linewidth(.8)
            else:
                ax.collections[-1].set_sizes([32]);ax.collections[-1].set_linewidths([.5])
                assert np.allclose(ax.collections[-1].get_offsets(),[[g.x,g.y] for g in scene[k]])
            i=selected[k];g=scene[k][i]
            if k=='B':
                start=len(ax.patches);vectors(ax,[g],k)
                for patch in ax.patches[start:]:patch.set_facecolor(BLUE);patch.set_edgecolor('none');patch.set_linewidth(0)
            elif k=='R':
                vectors(ax,[g],k);ax.collections[-1].set_color(BLUE);ax.collections[-1].set_linewidth(1.4)
            else:ax.scatter([g.x],[g.y],s=32,c=BLUE,edgecolors='white',linewidths=.5,zorder=10)
            # No leader is needed: there is exactly one muted-blue entity. The compact
            # footer avoids long lines across geographic features and never covers data.
            labels=[]
            for j,line in enumerate(texts[k]):
                labels.append(fig.text(.12/4,(.65-j*.155)/4.78,line,ha='left',va='baseline',fontsize=8.5 if j==0 else 8,
                                       fontweight='medium' if j==0 else 'normal',color='#333333'))
            fig.canvas.draw();renderer=fig.canvas.get_renderer()
            bb=[t.get_window_extent(renderer) for t in labels]
            assert all(fig.bbox.contains(b.x0,b.y0) and fig.bbox.contains(b.x1,b.y1) for b in bb)
            assert all(b.y1<ax.get_window_extent().y0 for b in bb)
            assert all(not a.overlaps(b) for j,a in enumerate(bb) for b in bb[j+1:])
            assert all(t.get_bbox_patch() is None for t in labels) and not ax.texts
            size=ax.get_window_extent().transformed(fig.dpi_scale_trans.inverted())
            assert np.allclose([size.width,size.height],[MAP_IN,MAP_IN])
            assert not any(a.get_rasterized() for a in [*ax.patches,*ax.collections])
            save(fig,stage,name,600)
            assert Image.open(stage/f'{name}.png').size==(2400,2868)
            audit[k]={'source_entity_id':rows[k][i]['source_entity_id'],'local_entity_id':rows[k][i]['local_entity_id'],'canonical_attributes':attrs[k][i],
                      'is_clipped':rows[k][i]['is_clipped'],'display_lines':texts[k],'selected_observed_wkb_hex':rows[k][i]['observed_geometry'].hex()}
            checks[k]={'count':len(rows[k]),'highlighted_entity_count':1,'canonical_geometry_max_error_m':errors[k],
                       'observed_wkb_sha256':sha_bytes(rows[k]),'extent':bounds,'map_frame_inches':[size.width,size.height],
                       'no_title_card_or_leader':True,'annotation_outside_map':True,'text_bounds_and_overlap':'PASS','pdf_geometry_vector':True}
        previews=[Image.open(stage/f'{n}_preview.png').convert('RGB') for n in ['scene_buildings','scene_roads','scene_pois']]
        sheet=Image.new('RGB',(sum(im.width for im in previews)+40,max(im.height for im in previews)),'white')
        x=0
        for im in previews:sheet.paste(im,(x,0));x+=im.width+20
        sheet.save(stage/'contact_sheet.png')
        assert all(sha(p)==h for p,h in old.items()) and sha(source)==meta['accepted_sha256']
        assert stats=={str(p):[p.stat().st_size,p.stat().st_mtime_ns] for p in inputs}
        write(stage/'validation.json',{'status':'AUTOMATED_PASS_VISUAL_REVIEW_PENDING','created_at':datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),
              'scene_id':SID,'previous':str(PREVIOUS),'previous_sha256':old,'accepted_source':str(source),'accepted_sha256':meta['accepted_sha256'],
              'scene_bounds':bounds,'crs':'EPSG:5186','selected':audit,'maps':checks,'commercial_candidates':candidates,'commercial_selection':winner,
              'classification_lookup':lookup,'poi_translation':'L4 비알코올음료점업 → Non-alcoholic beverage service; L5 카페 → Cafe; name retained verbatim in Korean.',
              'style':{'highlight':BLUE,'buildings':'#858585','roads':'#8A8A8A','pois':'#b2182b','background':'white','map_frame_inches':[3.88,3.88],
                       'canvas_inches':FIG_IN,'poi_area_pt2':32,'poi_edge_pt':.5,'font':'DejaVu Sans; NanumGothic fallback only for original Korean name',
                       'body_font_pt':8,'heading_font_pt':8.5,'png_dpi':600,'leaders':'None: single selected color is unambiguous; no geographic feature obscured.'},
              'korean_font':{'path':str(KOREAN_FONT),'sha256':KOREAN_FONT_SHA,'source':'https://github.com/google/fonts/tree/main/ofl/nanumgothic','license':'OFL.txt alongside font'},'canonical_size_mtime_unchanged':True,'scripts':{str(Path(__file__).resolve()):sha(__file__),str(ROOT/'scripts/refine_scene_entity_annotations.py'):sha(ROOT/'scripts/refine_scene_entity_annotations.py'),str(ROOT/'scripts/render_scene_publication_maps.py'):sha(ROOT/'scripts/render_scene_publication_maps.py')},
              'files':{p.name:sha(p) for p in stage.iterdir() if p.is_file()}})
        stage.rename(out)
    print('Automated PASS: '+str(out));print(json.dumps(winner,ensure_ascii=False))

if __name__=='__main__':main()
