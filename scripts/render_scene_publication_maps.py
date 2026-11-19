#!/usr/bin/env python3
"""Six read-only dissertation maps. Thesis §3 scene construction, no model changes.
R/sf/terra retrieve context; accepted P3 WKB and raw DEM remain unchanged.
Run from repository root; --output must be a new external directory.
"""
import argparse, hashlib, json, os, subprocess, tarfile, tempfile
from pathlib import Path
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pyarrow.compute as pc
import shapely
import zarr
from pyproj import Transformer
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import colors, font_manager
from matplotlib.path import Path as MPath
from matplotlib.patches import PathPatch, Rectangle, Patch
from matplotlib.collections import LineCollection
from PIL import Image, ImageOps, ImageDraw

SID='scn_dfadad11c195da64a858d7cf'
ROOT=Path(__file__).resolve().parents[1]
CORE=Path('/mnt/hdd002/dhnyu/fusedata/main_data')
NAMES=['scene_buildings','scene_roads','scene_pois','scene_landcover','scene_dem','scene_context_2km']
def sha(p):
    h=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
    return h.hexdigest()
def write(p,x):p.write_text(json.dumps(x,indent=2,ensure_ascii=False)+'\n')
def subset(t):return t.filter(pc.equal(t['scene_id'],SID))
def read_tar(t,n):return pq.read_table(pa.BufferReader(t.extractfile(n).read()))
def vectors(ax,geoms,kind,context=False):
    if kind=='B':
        for g in geoms:
            for p in (g.geoms if hasattr(g,'geoms') else [g]):
                if p.geom_type!='Polygon':continue
                p=shapely.geometry.polygon.orient(p)
                vertices=[];codes=[]
                for ring in [p.exterior,*p.interiors]:
                    a=np.asarray(ring.coords);vertices.extend(a);codes.extend([MPath.MOVETO]+[MPath.LINETO]*(len(a)-2)+[MPath.CLOSEPOLY])
                ax.add_patch(PathPatch(MPath(vertices,codes),facecolor='#777777',edgecolor='#484848',lw=.16 if context else .3))
    elif kind=='R':
        lines=[np.asarray(p.coords) for g in geoms for p in (g.geoms if hasattr(g,'geoms') else [g]) if p.geom_type=='LineString']
        ax.add_collection(LineCollection(lines,colors='#2166ac',linewidths=.65 if context else 1.2))
    else:
        pts=[p for g in geoms for p in (g.geoms if hasattr(g,'geoms') else [g])]
        ax.scatter([p.x for p in pts],[p.y for p in pts],s=2.4 if context else 8,c='#b2182b',edgecolors='white',linewidths=.12 if context else .25)
def raster(path):
    m=json.loads(path.read_text());a=np.array(m['values'],dtype=float).reshape(m['nrow'],m['ncol'])
    x0,x1,y0,y1=m['extent'];x,y=np.meshgrid(np.linspace(x0,x1,m['ncol']+1),np.linspace(y1,y0,m['nrow']+1))
    if '4326' in m['crs']:x,y=Transformer.from_crs(m['crs'],5186,always_xy=True).transform(x,y)
    return m,a,x,y

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);out=ap.parse_args().output.resolve()
    assert not out.exists(),'Refuse overwrite';out.parent.mkdir(parents=True,exist_ok=True)
    cfg=json.loads((ROOT/'config/s11_execution.json').read_text());pins=cfg['p3_pins']
    for p in pins.values():assert sha(p['path'])==p['sha256']
    spec=subset(pq.read_table(pins['index']['path'])).to_pylist();assert len(spec)==1;spec=spec[0]
    source=Path(cfg['p3_root'])/'shards'/spec['branch_id']/spec['payload_filename'];assert sha(source)==spec['payload_sha256']
    tracked=[source,*[Path(p['path']) for p in pins.values()],CORE/'core_data_manifest.json',*CORE.glob('korea_*')]
    stats={str(p):[p.stat().st_size,p.stat().st_mtime_ns] for p in tracked}
    palette=json.loads((ROOT/'config/retrieval_lc_official_palette.json').read_text())['rows'];assert len(palette)==22
    lcmap=colors.ListedColormap([r['hex'] for r in palette]);lcmap.set_bad('white');lcnorm=colors.BoundaryNorm(np.arange(.5,23.5),22)
    plt.rcParams.update({'pdf.fonttype':42,'font.family':'DejaVu Sans','font.size':9})
    with tempfile.TemporaryDirectory(prefix='.scene_maps_',dir=out.parent) as tmp:
        stage=Path(tmp);data=stage/'data';data.mkdir()
        with tarfile.open(source) as tar:
            rr=subset(read_tar(tar,'raster/scene_raster_index.parquet')).to_pylist()[0]
            bounds=[rr[k] for k in ['xmin','ymin','xmax','ymax']];x0,y0,x1,y1=bounds
            assert x1-x0==y1-y0==500
            center=[(x0+x1)/2,(y0+y1)/2];context=[center[0]-1000,center[1]-1000,center[0]+1000,center[1]+1000]
            scene={};tables={};checks={}
            for kind,name in [('B','building'),('R','road'),('P','poi')]:
                t=subset(read_tar(tar,'vector/'+name+'_observed.parquet'));tables[kind]=t
                wkbs=t['observed_geometry'].to_pylist();gs=shapely.from_wkb(wkbs);scene[kind]=gs
                assert len(set(t['local_entity_id'].to_pylist()))==len(gs)
                assert all(shapely.covered_by(gs,shapely.box(*bounds)))
                assert all(v==center[0] for v in t['scene_center_x_5186'].to_pylist())
                assert all(v==center[1] for v in t['scene_center_y_5186'].to_pylist())
                checks[kind]={'count':len(gs),'observed_wkb_sha256':hashlib.sha256(b''.join(wkbs)).hexdigest()}
            z=str(rr['zarr_index'])
            for m in tar.getmembers():
                parts=Path(m.name).parts
                if len(parts)<3 or parts[:2]!=('raster','scene_dem.zarr'):continue
                if not(parts[-1].startswith('.') or parts[-1].split('.')[0]==z):continue
                assert m.isfile() and '..' not in parts
                p=data/m.name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(tar.extractfile(m).read())
            zg=zarr.open_group(str(data/'raster/scene_dem.zarr'),mode='r');dem=np.array(zg['raw_mean_m'][int(z)]);valid=np.array(zg['valid_mask'][int(z)],bool)
            assert dem.shape==(17,17) and valid.all() and np.isfinite(dem).all()
        print('Accepted scene verified; retrieving canonical context',flush=True)
        subprocess.run(['Rscript',str(ROOT/'scripts/extract_scene_publication_context.R'),str(data),*map(str,context)],check=True,
                       env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1'))
        ctx={}
        for kind in scene:
            t=pq.read_table(data/(kind+'.parquet'));ctx[kind]=shapely.from_wkb(t['wkb'].to_pylist())
            ids=t['source_entity_id'].to_pylist();assert len(ids)==len(set(ids))
            lookup=dict(zip(ids,ctx[kind]));errs=[]
            # Independent canonical retrieval confirms every accepted source object and geometry.
            for r in tables[kind].to_pylist():
                assert r['source_entity_id'] in lookup
                errs.append(shapely.hausdorff_distance(lookup[r['source_entity_id']],shapely.from_wkb(r['source_geometry_wkb'])))
            assert max(errs)<1e-5,(kind,max(errs))
            checks[kind].update(context_count=len(ids),canonical_source_geometry_max_error_m=max(errs))
        lm,lc,lx,ly=raster(data/'lc.json');dm,dc,dx,dy=raster(data/'dem.json')
        assert set(np.unique(lc[np.isfinite(lc)]))<=set(range(23))
        lc=np.ma.masked_where(~np.isfinite(lc)|(lc==0),lc)
        norm=colors.Normalize(float(dem.min()),float(dem.max()))
        def base(b):
            fig=plt.figure(figsize=(4,4),facecolor='white');ax=fig.add_axes([.015,.015,.97,.97])
            ax.set(xlim=(b[0],b[2]),ylim=(b[1],b[3]),aspect='equal',xticks=[],yticks=[]);ax.set_facecolor('#fafafa')
            for spine in ax.spines.values():spine.set_color('#777777');spine.set_linewidth(.45)
            return fig,ax
        def save(fig,name):
            fig.savefig(stage/(name+'.pdf'),dpi=600,metadata={'CreationDate':None,'ModDate':None});fig.savefig(stage/(name+'.png'),dpi=600);plt.close(fig)
            subprocess.run(['pdftoppm','-singlefile','-png','-scale-to','900',str(stage/(name+'.pdf')),str(stage/(name+'_pdf_preview'))],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            assert Image.open(stage/(name+'.png')).size==(2400,2400)
            print('Rendered '+name,flush=True)
        for kind,name in zip(['B','R','P'],NAMES):
            fig,ax=base(bounds);vectors(ax,scene[kind],kind);save(fig,name)
        fig,ax=base(bounds);ax.pcolormesh(lx,ly,lc,cmap=lcmap,norm=lcnorm,shading='flat',rasterized=True,antialiased=False);save(fig,NAMES[3])
        fig,ax=base(bounds);ax.imshow(dem,extent=[x0,x1,y0,y1],origin='upper',cmap='viridis',norm=norm,interpolation='nearest');save(fig,NAMES[4])
        fig,ax=base(context)
        # Native DEM cell values retained; corners transformed, no raster interpolation.
        ax.pcolormesh(dx,dy,np.ma.masked_invalid(dc),cmap='Greys',norm=colors.Normalize(np.nanmin(dc),np.nanmax(dc)),shading='flat',rasterized=True,antialiased=False,alpha=.35)
        ax.pcolormesh(lx,ly,lc,cmap=lcmap,norm=lcnorm,shading='flat',rasterized=True,antialiased=False,alpha=.75)
        for kind in ctx:vectors(ax,ctx[kind],kind,True)
        ax.add_patch(Rectangle((x0,y0),500,500,fill=False,edgecolor='#ff0000',lw=2,zorder=20))
        save(fig,NAMES[5])
        font_manager.fontManager.addfont('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc')
        # Separate legend: only classes actually intersecting scene, plus official 22-class codebook.
        mask=(lx[:-1,:-1]<x1)&(lx[1:,1:]>x0)&(ly[:-1,:-1]>y0)&(ly[1:,1:]<y1)
        present=sorted(map(int,set(np.asarray(lc)[mask].astype(int))-{0}));assert all(1<=v<=22 for v in present)
        for name,rows in [('legend_landcover',[r for r in palette if r['internal'] in present]),('legend_landcover_all22',palette)]:
            with plt.rc_context({'font.family':'Noto Sans CJK JP'}):
                fig,ax=plt.subplots(figsize=(4, max(1.1,len(rows)*.23)));ax.axis('off')
                ax.legend(handles=[Patch(facecolor=r['hex'],edgecolor='#777',lw=.3,label=f"{r['official']}  {r['category']}") for r in rows],loc='center',frameon=False,ncol=1,fontsize=8)
                fig.savefig(stage/(name+'.pdf'));fig.savefig(stage/(name+'.png'),dpi=300);plt.close(fig)
        fig=plt.figure(figsize=(4,.7));cax=fig.add_axes([.12,.55,.76,.22]);cb=fig.colorbar(plt.cm.ScalarMappable(norm=norm,cmap='viridis'),cax=cax,orientation='horizontal');cb.set_label('Elevation (m)');fig.savefig(stage/'legend_dem.pdf');fig.savefig(stage/'legend_dem.png',dpi=300);plt.close(fig)
        sheet=Image.new('RGB',(1500,1060),'white');draw=ImageDraw.Draw(sheet)
        for i,n in enumerate(NAMES):
            im=Image.open(stage/(n+'_pdf_preview.png')).convert('RGB');im.thumbnail((490,490));x=(i%3)*500;y=(i//3)*530
            sheet.paste(im,(x+5,y+30));draw.text((x+12,y+9),n,fill='black')
        sheet.save(stage/'contact_sheet.png')
        assert stats=={str(p):[p.stat().st_size,p.stat().st_mtime_ns] for p in tracked}
        assert sha(source)==spec['payload_sha256']
        manifest={'status':'PASS','created_at':datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),'scene_id':SID,'crs':'EPSG:5186','center':center,'scene_bounds':bounds,'context_bounds':context,
                  'accepted_source':str(source),'accepted_sha256':spec['payload_sha256'],'p3_pins':pins,'raster_index':rr,'vector_checks':checks,
                  'context_sources':json.loads((data/'context_sources.json').read_text()),'canonical_manifest':str(CORE/'core_data_manifest.json'),
                  'palette':str(ROOT/'config/retrieval_lc_official_palette.json'),'scene_lc_classes':present,'dem_range_m':[float(dem.min()),float(dem.max())],
                  'rendering':{'map_inches':[4,4],'png_dpi':600,'scene_dem':'Unmodified accepted raw_mean_m 17x17, nearest rendering','landcover':'Native 5m canonical cells, no resampling; exact viewport clipping','context_dem':'Native EPSG:4326 cell corners transformed to EPSG:5186, no value interpolation; grayscale alpha .35 under LC alpha .75','context_vectors':'Canonical sources transformed with sf; viewport clipping only','red_boundary':'Exact stored P3 bounds; fill=False'},
                  'validation':{'source_file_size_mtime_unchanged':True,'accepted_archive_hash_before_after':True,'all_pdfs_rasterized_for_inspection':True,'native_lc_alignment_preserved':True,'canonical_vector_parity_tolerance_m':1e-5},
                  'limitations':['Land cover depicts native categorical source cells, not accepted 5m class-fraction mixtures.','DEM scene depicts accepted 17x17 area-weighted observations; surrounding DEM retains native source cells.','Existing coincident POI observations remain at their source coordinates; no jitter or deduplication.','Nationwide canonical hashes are recorded in core manifest, not recomputed for this bounded display task.'],
                  'scripts':{str(p):sha(p) for p in [Path(__file__),ROOT/'scripts/extract_scene_publication_context.R']},
                  'files':{p.name:sha(p) for p in stage.iterdir() if p.is_file()}}
        write(stage/'validation.json',manifest)
        # Keep bounded extracts with lineage for reproduction, external to Git.
        stage.rename(out)
    print('PASS '+str(out))
if __name__=='__main__':main()
