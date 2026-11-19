#!/usr/bin/env python3
"""One publication figure from accepted map PDFs; thesis §2.1 and §3 scene definition.
Matplotlib clean vector derivatives + SVG composition preserve PDF vectors/raster data.
Typst exports ONE already-composed SVG, never a seven-image layout. No observations regenerated.
"""
import argparse,copy,json,re,subprocess,tarfile,tempfile,xml.etree.ElementTree as ET
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import shapely
from PIL import Image
from render_scene_publication_maps import ROOT,SID,sha,write,read_tar,subset,vectors
from refine_scene_entity_annotations import sha_bytes

BASE=Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/scene_publication')/SID
ORIGINAL=BASE/'20261029_six_maps_600dpi'
COMPOSITES=BASE/'20261029_vivid_composites_scale'
NS='http://www.w3.org/2000/svg';XL='http://www.w3.org/1999/xlink'
ET.register_namespace('',NS);ET.register_namespace('xlink',XL)
# Compact, text-free horizontal layout (millimetres).
MARGIN=2
TOP=MARGIN
UP=132
ROW_GAP=2
COL_GAP=2
ZOOM_GAP=12
GROUP_GAP=10
# Largest equal squares fitting three rows inside the large-map height.
LOW=(UP-2*ROW_GAP)/3
RIGHT_X=MARGIN+2*UP+ZOOM_GAP+GROUP_GAP
SECOND_X=RIGHT_X+LOW+COL_GAP
W=SECOND_X+LOW+MARGIN
H=TOP+UP+MARGIN
PANELS={
    'a':(MARGIN,TOP,UP),
    'b':(MARGIN+UP+ZOOM_GAP,TOP,UP),
    'c':(RIGHT_X,TOP,LOW),
    'd':(SECOND_X,TOP,LOW),
    'e':(RIGHT_X,TOP+LOW+ROW_GAP,LOW),
    'f':(SECOND_X,TOP+LOW+ROW_GAP,LOW),
    'g':(RIGHT_X,TOP+2*(LOW+ROW_GAP),LOW),
}

def node(parent,tag,**kwargs):return ET.SubElement(parent,'{'+NS+'}'+tag,{k.replace('_','-'):str(v) for k,v in kwargs.items()})

def embed(parent,pdf,stage,key,rect,viewbox):
    dest=stage/(key+'.svg')
    subprocess.run(['pdftocairo','-svg',str(pdf),str(dest)],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    src=ET.parse(dest).getroot();ids={e.get('id'):key+'_'+e.get('id') for e in src.iter() if e.get('id')}
    for e in src.iter():
        for attr,value in list(e.attrib.items()):
            if attr=='id':e.set(attr,ids[value])
            elif value.startswith('#') and value[1:] in ids:e.set(attr,'#'+ids[value[1:]])
            elif 'url(#' in value:e.set(attr,re.sub(r'url\(#([^)]*)\)',lambda m:'url(#'+ids[m[1]]+')',value))
        if e.tag=='{'+NS+'}image':e.set('image-rendering','pixelated')
    x,y,w,h=rect
    nested=node(parent,'svg',x=x,y=y,width=w,height=h,viewBox=' '.join(map(str,viewbox)),preserveAspectRatio='xMidYMid meet',overflow='hidden')
    for e in list(src):nested.append(copy.deepcopy(e))
    return nested

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);ap.add_argument('--typst',default='/snap/typst/19/bin/typst');args=ap.parse_args();out=args.output.resolve()
    assert not out.exists() and out.is_relative_to(Path('/mnt/hdd002/dhnyu/fusedata'))
    before={str(p):sha(p) for d in [ORIGINAL,COMPOSITES,BASE/'20261029_english_entity_annotations_v2'] for p in d.rglob('*') if p.is_file()}
    meta=json.loads((ORIGINAL/'validation.json').read_text());cm=json.loads((COMPOSITES/'validation.json').read_text())
    assert cm['scene_bounds']==meta['scene_bounds'] and cm['context_bounds']==meta['context_bounds']
    b=meta['scene_bounds'];c=meta['context_bounds'];assert b[2]-b[0]==b[3]-b[1]==500 and c[2]-c[0]==c[3]-c[1]==2000
    assert np.allclose([(b[0]-c[0])/2000,(b[2]-c[0])/2000,(b[1]-c[1])/2000,(b[3]-c[1])/2000],[.375,.625,.375,.625])
    source=Path(meta['accepted_source']);assert sha(source)==meta['accepted_sha256']
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':7,'pdf.fonttype':42})
    out.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.scene_composite_',dir=out.parent) as tmp:
        stage=Path(tmp);der=stage/'annotation_free';der.mkdir();work=stage/'composition_sources';work.mkdir();checks={}
        with tarfile.open(source) as tar:
            for k,n in [('B','buildings'),('R','roads'),('P','pois')]:
                r=subset(read_tar(tar,{'B':'vector/building_observed.parquet','R':'vector/road_observed.parquet','P':'vector/poi_observed.parquet'}[k])).to_pylist()
                assert sha_bytes(r)==meta['vector_checks'][k]['observed_wkb_sha256'];geoms=shapely.from_wkb([a['observed_geometry'] for a in r])
                assert all(shapely.covered_by(geoms,shapely.box(*b)))
                fig=plt.figure(figsize=(39.5/25.4,39.5/25.4),facecolor='white');ax=fig.add_axes([0,0,1,1]);ax.set(xlim=(b[0],b[2]),ylim=(b[1],b[3]),aspect='equal',xticks=[],yticks=[],facecolor='white')
                vectors(ax,geoms,k)
                if k=='B':
                    for p in ax.patches:p.set_facecolor('#858585');p.set_edgecolor('none');p.set_linewidth(0)
                elif k=='R':ax.collections[-1].set_color('#8a8a8a');ax.collections[-1].set_linewidth(.55)
                else:ax.collections[-1].set_sizes([2.7]);ax.collections[-1].set_linewidths([.12])
                for s in ax.spines.values():s.set_visible(False)
                assert not ax.texts
                fig.savefig(der/f'scene_{n}.pdf',dpi=600,metadata={'CreationDate':None,'ModDate':None});fig.savefig(der/f'scene_{n}.png',dpi=600);plt.close(fig)
                checks[k]={'count':len(r),'observed_wkb_sha256':sha_bytes(r),'highlights':0,'attribute_annotations':0}
        root=ET.Element('{'+NS+'}svg',{'width':f'{W}mm','height':f'{H}mm','viewBox':f'0 0 {W} {H}'})
        node(root,'rect',x=0,y=0,width=W,height=H,fill='white')
        sources={'a':COMPOSITES/'scene_context_2km.pdf','b':COMPOSITES/'scene_original_composite.pdf',
                 'c':der/'scene_buildings.pdf','d':der/'scene_roads.pdf','e':der/'scene_pois.pdf','f':ORIGINAL/'scene_landcover.pdf','g':ORIGINAL/'scene_dem.pdf'}
        for key in PANELS:
            x,y,size=PANELS[key];view=[0,0,39.5/25.4*72,39.5/25.4*72] if key in 'cde' else [4.32,4.32,279.36,279.36]
            embed(root,sources[key],work,key,(x,y,size,size),view)
            node(root,'rect',x=x,y=y,width=size,height=size,fill='none',stroke='#777777',stroke_width=.35*25.4/72)
        # Facing east corners of the scene boundary connect to the enlarged map west corners.
        # Geographic source y is inverted into SVG's top-down page coordinates.
        ax, ay, _ = PANELS["a"]
        bx, by, _ = PANELS["b"]

        connectors = [
            # Northeast corner -> Northwest corner
            [
                [ax + UP * 0.625, ay + UP * 0.375],
                [bx, by],
            ],

            # Southeast corner -> Southwest corner
            [
                [ax + UP * 0.625, ay + UP * 0.625],
                [bx, by + UP],
            ],
        ]

        for start, end in connectors:
            node(
                root,
                "line",
                x1=start[0],
                y1=start[1],
                x2=end[0],
                y2=end[1],
                stroke="#f20c36",
                stroke_width=2 * 25.4 / 72,
            )
        vmin,vmax=meta['dem_range_m']
        assert not root.findall('.//{'+NS+'}text')
        ET.ElementTree(root).write(stage/'spatial_scene_example.svg',encoding='utf-8',xml_declaration=True)
        # A single already-composed asset is imported; no layout occurs in Typst.
        (stage/'export.typ').write_text(f'#set page(width: {W}mm, height: {H}mm, margin: 0pt)\n#set par(leading: 0pt, spacing: 0pt)\n#image("spatial_scene_example.svg", width: {W}mm)\n')
        subprocess.run([args.typst,'compile','--root',str(stage),str(stage/'export.typ'),str(stage/'spatial_scene_example.pdf')],check=True)
        subprocess.run(['pdftoppm','-singlefile','-png','-r','600',str(stage/'spatial_scene_example.pdf'),str(stage/'spatial_scene_example')],check=True)
        subprocess.run(['pdftoppm','-singlefile','-png','-r','150',str(stage/'spatial_scene_example.pdf'),str(stage/'publication_scale_preview')],check=True)
        subprocess.run(['pdftoppm','-singlefile','-png','-scale-to-x',str(round(130/25.4*150)),'-scale-to-y','-1',str(stage/'spatial_scene_example.pdf'),str(stage/'body_width_130mm_preview')],check=True)
        assert all(sha(p)==h for p,h in before.items()) and sha(source)==meta['accepted_sha256']
        assert all(x>=0 and y>=0 and x+size<=W and y+size<=H for x,y,size in PANELS.values())
        write(stage/'validation.json',{'status':'AUTOMATED_PASS_VISUAL_REVIEW_PENDING','created_at':datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),'scene_id':SID,'crs':'EPSG:5186','scene_bounds':b,'context_bounds':c,
            'figure_mm':[W,H],'panels_mm':PANELS,'dem_colorbar':False,'additional_text':False,'upper_to_lower_area_ratio':(UP/LOW)**2,'layout_choice':'Horizontal a | b | two columns by three rows: c/d, e/f, g/empty. Large map height equals full three-map grid height.',
            'connectors_mm':connectors,'context_rectangle_normalized':[.375,.375,.25,.25],'source_maps':{k:str(v) if k not in 'cde' else 'annotation_free/'+v.name for k,v in sources.items()},
            'source_sha256':before,'vector_checks':checks,'raster_policy':'Existing accepted PDF image resources reused; no scientific observations computed or resampled. Categorical SVG images specify pixelated rendering. Context/composite retain original colors.','dem_range_m':[vmin,vmax],
            'landcover_legend':False,
            'poi_marker_area_pt2_at_publication_size':2.7,'fonts_pt':{},'script_sha256':sha(__file__),'files':{f.name:sha(f) for f in stage.iterdir() if f.is_file()}})
        stage.rename(out)
    print('Generated '+str(out))

if __name__=='__main__':main()
