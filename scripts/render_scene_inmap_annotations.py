#!/usr/bin/env python3
"""Thesis §3 definition of geospatial entity and eqs. building/road/POI attribute embedding.
Figure-only rendering: observed GFA=A14*observed/source footprint area (R/vector_observations.R).
No targets/model/scientific-data changes. One worker/thread; new external output only.
"""
import argparse,json,re,sqlite3,subprocess,tarfile,tempfile,zlib
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import numpy as np
import shapely
from shapely.ops import nearest_points
from PIL import Image
from refine_scene_entity_annotations import canonical,sha_bytes,save
from render_scene_publication_maps import ROOT,CORE,SID,sha,write,subset,read_tar,vectors

BASE=Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/scene_publication')/SID
REFERENCE=BASE/'20261029_six_maps_600dpi'
PREVIOUS=BASE/'20261030_academic_entities_v2'
BLUE='#377EB8'
# Identical rectangular boxes, fully in the northeastern quadrant (axes units).
BOX=(.50,.755,.47,.21)

def dimensions(pdf):
    info=subprocess.run(['pdfinfo','-box',str(pdf)],capture_output=True,text=True,check=True)
    assert not info.stderr
    boxes={k:list(map(float,v.split())) for k,v in re.findall(r'^(MediaBox|CropBox|BleedBox|TrimBox|ArtBox):\s+([^\n]+)',info.stdout,re.M)}
    assert all(v==[0,0,288,288] for v in boxes.values()) and len(boxes)==5
    streams=[]
    for s in re.findall(rb'stream\r?\n(.*?)\r?\nendstream',pdf.read_bytes(),re.S):
        try:streams.append(zlib.decompress(s).decode('latin1'))
        except zlib.error:pass
    # Verify actual geographic drawing clipping rectangle, not only page dimensions.
    text='\n'.join(streams)
    assert ('4.32 4.32 279.36 279.36 re W n' in text or '279.36 0 0 279.36 4.32 4.32 cm /I1 Do' in text)
    assert '4.32 4.32 m' in text and '283.68 283.68' in text
    return {'pdf_boxes_pt':boxes,'map_frame_pdf_xywh_pt':[4.32,4.32,279.36,279.36],'png_size':list(Image.open(pdf.with_suffix('.png')).size)}

def route(gs,i,boxg,kind):
    """Shortest direct connector among finite edge ports, prioritizing zero overlap.
    Intersection checks include stroke / marker buffers in map metres.
    """
    x0,y0,x1,y1=boxg.bounds
    ports=[shapely.Point(x,y0) for x in np.linspace(x0+2,x1-2,15)]
    ports += [shapely.Point(x0,y) for y in np.linspace(y0+2,y1-2,8)]
    buffers=[g.buffer(5.6 if kind=='P' else 1.1 if kind=='R' else .5) for g in gs]
    options=[]
    for port in ports:
        anchor=nearest_points(gs[i],port)[0]
        line=shapely.LineString([port,anchor])
        hits=[j for j,g in enumerate(buffers) if j!=i and line.intersects(g)]
        options.append((len(hits),line.length,port.x,port.y,anchor,line,hits))
    best=min(options,key=lambda r:r[:4])
    return {'crossings':best[0],'length_m':best[1],'port':[best[2],best[3]],'anchor':[best[4].x,best[4].y],'line':best[5],'crossed_indices':best[6]}

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);out=ap.parse_args().output.resolve()
    assert not out.exists() and out.is_relative_to(Path('/mnt/hdd002/dhnyu/fusedata'))
    old={str(p):sha(p) for d in [REFERENCE,PREVIOUS] for p in d.rglob('*') if p.is_file()}
    refs={n:dimensions(REFERENCE/f'{n}.pdf') for n in ['scene_dem','scene_landcover']}
    assert refs['scene_dem']==refs['scene_landcover'] and refs['scene_dem']['png_size']==[2400,2400]
    meta=json.loads((REFERENCE/'validation.json').read_text());previous=json.loads((PREVIOUS/'validation.json').read_text())
    source=Path(meta['accepted_source']);assert sha(source)==meta['accepted_sha256']
    b=meta['scene_bounds'];assert b==previous['scene_bounds'] and b[2]-b[0]==b[3]-b[1]==500
    boxg=shapely.box(b[0]+500*BOX[0],b[1]+500*BOX[1],b[0]+500*(BOX[0]+BOX[2]),b[1]+500*(BOX[1]+BOX[3]))
    stats={str(p):[p.stat().st_size,p.stat().st_mtime_ns] for p in CORE.glob('korea_*')}
    rows={};gs={};attrs={};errs={};sel={}
    with tarfile.open(source) as tar:
        for k,n in [('B','building'),('R','road'),('P','poi')]:
            rows[k]=subset(read_tar(tar,f'vector/{n}_observed.parquet')).to_pylist();gs[k]=shapely.from_wkb([r['observed_geometry'] for r in rows[k]])
            assert all(shapely.is_valid(gs[k])) and all(shapely.covered_by(gs[k],shapely.box(*b)))
            assert sha_bytes(rows[k])==meta['vector_checks'][k]['observed_wkb_sha256']
            ver=canonical(k,rows[k]);attrs[k]=[a for a,e in ver];errs[k]=max(e for a,e in ver)
            assert not any(boxg.intersects(g.buffer(5.6 if k=='P' else 1.1)) for g in gs[k]),'Annotation would cover geography'
    eligible=[i for i,r in enumerate(rows['B']) if not r['A14_is_unavailable'] and r['A9'] and r['A11'] and shapely.box(*b).buffer(-5).covers(gs['B'][i])]
    sel['B']=min(eligible,key=lambda i:(-gs['B'][i].area,rows['B'][i]['source_entity_id']))
    road_options=[(route(gs['R'],i,boxg,'R'),i) for i,a in enumerate(attrs['R']) if gs['R'][i].length>=80 and a['LANES']>0 and a['ROAD_RANK']=='104']
    rr,sel['R']=min(road_options,key=lambda x:(x[0]['crossings'],x[0]['length_m'],-gs['R'][x[1]].length,rows['R'][x[1]]['source_entity_id']))
    cafes=[]
    for i,a in enumerate(attrs['P']):
        if a['CLASS_L5_LABEL']!='카페' or a['CLASS_L5_STATE']!='VALUE':continue
        d=min(gs['P'][i].distance(g) for j,g in enumerate(gs['P']) if i!=j)
        if d>=12 and shapely.box(*b).buffer(-6).covers(gs['P'][i]):cafes.append((route(gs['P'],i,boxg,'P'),i,d))
    assert cafes
    pr,sel['P'],isolation=min(cafes,key=lambda x:(x[0]['crossings'],x[0]['length_m'],-x[2],rows['P'][x[1]]['source_entity_id']))
    building,road,poi=[attrs[k][sel[k]] for k in 'BRP'];br=rows['B'][sel['B']]
    gfa=br['observed_gross_floor_area_m2'];calculated=building['A14']*br['observed_area_m2']/br['source_area_m2']
    assert np.isclose(gfa,calculated,rtol=1e-12,atol=1e-8) and np.isclose(gs['B'][sel['B']].area,br['observed_area_m2'])
    assert (building['A8'],building['A9'],building['A10'],building['A11'])==('10000','교육연구시설','21','철근콘크리트구조')
    codebook=json.loads((ROOT/'config/codebooks/spatial_categories.json').read_text())
    for field,code,label in [('A9',building['A8'],building['A9']),('A11',building['A10'],building['A11'])]:
        assert any(e['attribute']==field and code in e['source_codes'] and e['source_label']==label for e in codebook['entries'])
    assert (poi['POI_CL_DC'],poi['POI_NM'])==('203091030100','케이제이')
    with sqlite3.connect(f'file:{CORE}/korea_P.gpkg?mode=ro',uri=True) as db:
        db.row_factory=sqlite3.Row
        lookup=dict(db.execute('SELECT * FROM category_lookup WHERE POI_CL_DC=?',(poi['POI_CL_DC'],)).fetchone())
        foreign=[dict(r) for r in db.execute('SELECT * FROM foreign_names WHERE NF_ID=?',(poi['NF_ID'],))]
        assert not any(r['ENG_NM'] for r in foreign)
        for f,n in [('CLASS_L4_CODE','DCLASDC_CD'),('CLASS_L4_LABEL','DCLASDC'),('CLASS_L5_CODE','FCLASFC_CF'),('CLASS_L5_LABEL','DFCLASDC')]:assert poi[f]==lookup[n]
    types={'000':'General road','001':'Elevated road','002':'Underpass','003':'Bridge','004':'Tunnel'}
    texts={'B':['Building','Use: Education and research','Structure: Reinforced concrete',f'GFA: {gfa:,.2f} m²'],
           'R':['Road','Class: Special/metropolitan','          city road',f"Type: {types[road['ROAD_TYPE']]}",f"Lanes: {road['LANES']}"],
           'P':['POI','Name: Keijei','Category: Non-alcoholic','                 beverage service','Type: Cafe']}
    routes={'B':route(gs['B'],sel['B'],boxg,'B'),'R':rr,'P':pr}
    assert all(v['crossings']==0 for v in routes.values()),'Connector crosses unrelated feature'
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':7.4,'pdf.fonttype':42})
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.inmap_',dir=out.parent) as tmp:
        stage=Path(tmp);checks={};audit={}
        for k,n in [('B','scene_buildings'),('R','scene_roads'),('P','scene_pois')]:
            fig=plt.figure(figsize=(4,4),facecolor='white');ax=fig.add_axes([.015,.015,.97,.97])
            ax.set(xlim=(b[0],b[2]),ylim=(b[1],b[3]),aspect='equal',xticks=[],yticks=[],facecolor='white')
            for s in ax.spines.values():s.set_color('#777777');s.set_linewidth(.45)
            vectors(ax,gs[k],k)
            if k=='B':
                for p in ax.patches:p.set_facecolor('#858585');p.set_edgecolor('none');p.set_linewidth(0)
            elif k=='R':ax.collections[-1].set_color('#8a8a8a');ax.collections[-1].set_linewidth(.8)
            else:
                ax.collections[-1].set_sizes([32]);ax.collections[-1].set_linewidths([.5])
                assert np.allclose(ax.collections[-1].get_offsets(),[[g.x,g.y] for g in gs[k]])
            g=gs[k][sel[k]]
            if k=='B':
                start=len(ax.patches);vectors(ax,[g],k)
                for p in ax.patches[start:]:p.set_facecolor(BLUE);p.set_edgecolor('none');p.set_linewidth(0)
            elif k=='R':vectors(ax,[g],k);ax.collections[-1].set_color(BLUE);ax.collections[-1].set_linewidth(1.4)
            else:ax.scatter([g.x],[g.y],s=32,c=BLUE,edgecolors='white',linewidths=.5,zorder=5)
            rt=routes[k];line=rt['line'];assert line.distance(g)<1e-8
            ax.plot(*line.xy,color='#999999',lw=.5,zorder=6,solid_capstyle='butt')
            rectangle=Rectangle(BOX[:2],BOX[2],BOX[3],transform=ax.transAxes,fc='white',ec='#aaaaaa',lw=.45,zorder=7)
            ax.add_patch(rectangle);labels=[]
            for j,t in enumerate(texts[k]):
                labels.append(ax.text(BOX[0]+.018,BOX[1]+BOX[3]-.019-j*.037,t,transform=ax.transAxes,va='top',ha='left',fontsize=7.4,color='#333333',zorder=8))
            fig.canvas.draw();renderer=fig.canvas.get_renderer();rb=rectangle.get_window_extent(renderer);ab=ax.get_window_extent(renderer)
            boxes=[t.get_window_extent(renderer) for t in labels]
            assert ab.contains(rb.x0,rb.y0) and ab.contains(rb.x1,rb.y1)
            assert all(rb.contains(t.x0,t.y0) and rb.contains(t.x1,t.y1) for t in boxes)
            assert all(not a.overlaps(c) for j,a in enumerate(boxes) for c in boxes[j+1:])
            assert np.allclose(ax.get_position().bounds,[.015,.015,.97,.97])
            save(fig,stage,n,600);d=dimensions(stage/f'{n}.pdf');assert d==refs['scene_dem']
            content=subprocess.run(['pdftotext',str(stage/f'{n}.pdf'),'-'],capture_output=True,text=True,check=True);assert not content.stderr
            assert not re.search('[\uac00-\ud7a3]',content.stdout) and 'scene_' not in content.stdout
            for text in texts[k]:assert text.strip() in content.stdout
            checkimages=subprocess.run(['pdfimages','-list',str(stage/f'{n}.pdf')],capture_output=True,text=True,check=True)
            assert not checkimages.stderr and len(checkimages.stdout.splitlines())==2
            checks[k]={'dimensions':d,'observed_count':len(gs[k]),'highlighted_count':1,'annotation_count':1,'canonical_geometry_max_error_m':errs[k],
                       'observed_wkb_sha256':sha_bytes(rows[k]),'box_axes_xywh':BOX,'box_geometry_overlaps':0,'leader_unrelated_overlaps':rt['crossings'],
                       'leader_length_m':rt['length_m'],'leader_port':rt['port'],'leader_anchor':rt['anchor'],'english_text_no_clipping':True}
            audit[k]={'source_entity_id':rows[k][sel[k]]['source_entity_id'],'local_entity_id':rows[k][sel[k]]['local_entity_id'],
                      'canonical_attributes':attrs[k][sel[k]],'observed_fields':{key:val for key,val in rows[k][sel[k]].items() if key not in ['observed_geometry','source_geometry_wkb']},'display_lines':texts[k]}
        # Validation-only contact sheet; accepted raster references are read without alteration.
        previews=[Image.open(stage/f'{n}_preview.png').convert('RGB') for n in ['scene_buildings','scene_roads','scene_pois']]
        for n in ['scene_landcover','scene_dem']:
            subprocess.run(['pdftoppm','-singlefile','-png','-r','150',str(REFERENCE/f'{n}.pdf'),str(stage/f'{n}_reference_preview')],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            previews.append(Image.open(stage/f'{n}_reference_preview.png').convert('RGB'))
        assert all(im.size==(600,600) for im in previews)
        sheet=Image.new('RGB',(1840,1220),'white')
        for i,im in enumerate(previews):sheet.paste(im,((i%3)*620,(i//3)*620))
        sheet.save(stage/'contact_sheet.png')
        assert all(sha(p)==h for p,h in old.items()) and sha(source)==meta['accepted_sha256']
        assert stats=={str(p):[p.stat().st_size,p.stat().st_mtime_ns] for p in CORE.glob('korea_*')}
        write(stage/'validation.json',{'status':'AUTOMATED_PASS_VISUAL_REVIEW_PENDING','created_at':datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),'scene_id':SID,'crs':'EPSG:5186','scene_bounds':b,
              'references':refs,'reference_directory':str(REFERENCE),'accepted_source':str(source),'accepted_sha256':meta['accepted_sha256'],'previous_sha256':old,'maps':checks,'selected':audit,
              'gfa':{'source_A14':building['A14'],'observed_area_m2':br['observed_area_m2'],'source_area_m2':br['source_area_m2'],'allocated_gfa_m2':gfa,'independent_calculation_m2':calculated,'display_decimals':2},
              'poi_lookup':lookup,'poi_foreign_name_rows':foreign,'poi_nearest_neighbor_m':isolation,'english_name':'Keijei: conservative Revised Romanization of 케이제이; canonical ENG_NM is empty; not an asserted official English brand name.',
              'model_attributes':{'B':['use A9','structure A11','observed footprint area','allocated observed GFA'],'R':['ROAD_RANK','ROAD_TYPE','LANES'],'P':['CLASS_L1 through CLASS_L6; name is identification context, not model input']},
              'style':{'font':'DejaVu Sans','font_pt':7.4,'highlight':BLUE,'poi_area_pt2':32,'poi_edge_pt':.5,'leader_pt':.5,'box_border_pt':.45,'frame_pt':.45},
              'source_size_mtime_unchanged':True,'script_sha256':sha(__file__),'files':{p.name:sha(p) for p in stage.iterdir() if p.is_file()}})
        stage.rename(out)
    print('Automated PASS '+str(out));print(json.dumps({k:(audit[k]['source_entity_id'],checks[k]['leader_length_m']) for k in audit}))

if __name__=='__main__':main()
