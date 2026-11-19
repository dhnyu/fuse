#!/usr/bin/env python3
"""Presentation-only S11 vivid composites; thesis §3 scene construction.
Reuses canonical bounded extracts and exact accepted P3 scene observations.
One CPU worker; never overwrites existing outputs or scientific artifacts.
"""
import argparse,json,tarfile,tempfile,math,subprocess
from pathlib import Path
import numpy as np
import pyarrow.parquet as pq
import shapely,zarr
import matplotlib.pyplot as plt
from matplotlib import colors
from matplotlib.patches import Rectangle
from PIL import Image,ImageDraw
from render_scene_publication_maps import ROOT,SID,sha,write,subset,read_tar,raster,vectors
from s11_v4_presentation_assets import display_layers

PREVIOUS=Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/scene_publication')/SID/'20261029_six_maps_600dpi'
REFERENCE=Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/s11_visualization_only/20261005_0008_main_umap_balanced_vivid')

def style_vectors(ax,gs,kind):
    """Exact S11 colors and symbol proportions at the 279.36 pt map width."""
    vectors(ax,gs,kind,True)
    if kind=='B':
        for p in ax.patches:p.set_edgecolor('none');p.set_linewidth(0)
    elif kind=='R':
        ax.collections[-1].set_linewidth(.5*(279.36/207.839844))
        ax.collections[-1].set_capstyle('projecting')
    else:
        ax.collections[-1].set_sizes([(2*.25*279.36/207.839844)**2])
        ax.collections[-1].set_edgecolors('none');ax.collections[-1].set_linewidths(0)

def context_tone(z,x,y):
    # Same S11 raw-metre illumination (315°/45°, tone=.94+.18*(h-sin45)).
    # Native WGS84 DEM cells retained; projected neighbor spacing in metres.
    xc=(x[:-1,:-1]+x[1:,1:])/2;yc=(y[:-1,:-1]+y[1:,1:])/2
    east=np.nanmedian(np.hypot(np.diff(xc,axis=1),np.diff(yc,axis=1)))
    south=np.nanmedian(np.hypot(np.diff(xc,axis=0),np.diff(yc,axis=0)))
    valid=np.isfinite(z);ds,de=np.gradient(np.where(valid,z,0),south,east)
    az=math.radians(315);alt=math.radians(45);nx=-de;ny=ds
    h=(nx*math.sin(az)*math.cos(alt)+ny*math.cos(az)*math.cos(alt)+math.sin(alt))/np.sqrt(nx*nx+ny*ny+1)
    good=valid.copy();good[1:]&=valid[:-1];good[:-1]&=valid[1:];good[:,1:]&=valid[:,:-1];good[:,:-1]&=valid[:,1:]
    h=np.where(good,np.clip(h,0,1),math.sin(alt))
    return np.clip(.94+.18*(h-math.sin(alt)),0,1)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',required=True,type=Path);out=ap.parse_args().output.resolve()
    assert not out.exists();out.parent.mkdir(parents=True,exist_ok=True)
    before={str(p):sha(p) for p in PREVIOUS.rglob('*') if p.is_file()}
    meta=json.loads((PREVIOUS/'validation.json').read_text());assert meta['scene_id']==SID and meta['status']=='PASS'
    ref=json.loads((REFERENCE/'figure_metadata.json').read_text());assert ref['layer_order'][1]=='LC opacity 0.95'
    source=Path(meta['accepted_source']);assert sha(source)==meta['accepted_sha256']
    b=meta['scene_bounds'];c=meta['context_bounds'];assert b[2]-b[0]==b[3]-b[1]==500 and c[2]-c[0]==c[3]-c[1]==2000
    palette=json.loads((ROOT/'config/retrieval_lc_official_palette.json').read_text())['rows']
    plt.rcParams.update({'pdf.fonttype':42,'font.size':8,'font.family':'DejaVu Sans'})
    with tempfile.TemporaryDirectory(prefix='.composites_',dir=out.parent) as tmp:
        stage=Path(tmp);scene={}
        with tarfile.open(source) as tar:
            rr=subset(read_tar(tar,'raster/scene_raster_index.parquet')).to_pylist()[0];z=rr['zarr_index']
            for kind,name in [('B','building'),('R','road'),('P','poi')]:
                table=subset(read_tar(tar,'vector/'+name+'_observed.parquet'))
                scene[kind]=shapely.from_wkb(table['observed_geometry'].to_pylist())
                assert len(scene[kind])==meta['vector_checks'][kind]['count']
            for member in tar.getmembers():
                parts=Path(member.name).parts
                if len(parts)<3 or parts[:2] not in [('raster','scene_landcover.zarr'),('raster','scene_dem.zarr')]:continue
                if not(parts[-1].startswith('.') or parts[-1].split('.')[0]==str(z)):continue
                assert member.isfile() and '..' not in parts
                p=stage/member.name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(tar.extractfile(member).read())
        lc=zarr.open_group(str(stage/'raster/scene_landcover.zarr'),mode='r');dem=zarr.open_group(str(stage/'raster/scene_dem.zarr'),mode='r')
        shade,scene_lc=display_layers(lc['class_fraction'][z],lc['valid_mask'][z].astype(bool),dem['raw_mean_m'][z],dem['valid_mask'][z].astype(bool))
        ctx={k:shapely.from_wkb(pq.read_table(PREVIOUS/'data'/f'{k}.parquet')['wkb'].to_pylist()) for k in scene}
        lm,la,lx,ly=raster(PREVIOUS/'data/lc.json');dm,da,dx,dy=raster(PREVIOUS/'data/dem.json')
        cmap=colors.ListedColormap([r['hex'] for r in palette]);cmap.set_bad((1,1,1,0));norm=colors.BoundaryNorm(np.arange(.5,23.5),22)
        def base(bounds,scale=False):
            # Same 3.88-inch square map; context adds a dedicated footer for scale.
            height=4.28 if scale else 4
            fig=plt.figure(figsize=(4,height),facecolor='white');ax=fig.add_axes([.015,(.34 if scale else .06)/height,.97,3.88/height])
            ax.set(xlim=(bounds[0],bounds[2]),ylim=(bounds[1],bounds[3]),aspect='equal',xticks=[],yticks=[])
            for s in ax.spines.values():s.set_color('#777');s.set_linewidth(.45)
            return fig,ax
        def save(fig,name):
            fig.savefig(stage/f'{name}.pdf',dpi=600,metadata={'CreationDate':None,'ModDate':None});fig.savefig(stage/f'{name}.png',dpi=600);plt.close(fig)
            subprocess.run(['pdftoppm','-singlefile','-png','-scale-to','1200',str(stage/f'{name}.pdf'),str(stage/f'{name}_preview')],check=True)
            print('Rendered '+name,flush=True)
        fig,ax=base(b)
        for im,alpha in [(shade,1),(scene_lc,.95)]:ax.imshow(im,extent=[b[0],b[2],b[1],b[3]],origin='upper',interpolation='nearest',alpha=alpha)
        for kind in scene:style_vectors(ax,scene[kind],kind)
        save(fig,'scene_original_composite')
        fig,ax=base(c,True)
        ax.pcolormesh(dx,dy,context_tone(da,dx,dy),cmap='gray',vmin=0,vmax=1,shading='flat',antialiased=False,rasterized=True)
        ax.pcolormesh(lx,ly,np.ma.masked_where(~np.isfinite(la)|(la==0),la),cmap=cmap,norm=norm,shading='flat',antialiased=False,rasterized=True,alpha=.95)
        for kind in ctx:style_vectors(ax,ctx[kind],kind)
        ax.add_patch(Rectangle((b[0],b[1]),500,500,fill=False,edgecolor='#ff0000',lw=2,zorder=20))
        # Map-unit scale, sharing x range and exact physical width with map axes.
        sb=fig.add_axes([.015,.04/4.28,.97,.25/4.28]);sb.set(xlim=(c[0],c[2]),ylim=(0,1));sb.axis('off')
        start=c[0]+1400
        for j,color in enumerate(['black','white']):sb.add_patch(Rectangle((start+250*j,.12),250,.22,facecolor=color,edgecolor='black',lw=.6))
        for offset,label in [(0,'0'),(250,'250'),(500,'500 m')]:sb.text(start+offset,.47,label,ha='center',va='bottom',fontsize=7)
        fig.canvas.draw()
        map_px=ax.transData.transform((c[0]+500,c[1]))[0]-ax.transData.transform((c[0],c[1]))[0]
        bar_px=sb.transData.transform((start+500,.12))[0]-sb.transData.transform((start,.12))[0]
        assert abs(map_px-bar_px)<1e-8
        save(fig,'scene_context_2km')
        sheet=Image.new('RGB',(1200,680),'white');draw=ImageDraw.Draw(sheet)
        for i,name in enumerate(['scene_original_composite','scene_context_2km']):
            im=Image.open(stage/f'{name}_preview.png').convert('RGB');im.thumbnail((590,630));sheet.paste(im,(i*600+5,35));draw.text((i*600+12,10),name,fill='black')
        sheet.save(stage/'contact_sheet.png')
        assert all(sha(p)==h for p,h in before.items());assert sha(source)==meta['accepted_sha256']
        write(stage/'validation.json',{'status':'PASS','scene_id':SID,'scene_bounds':b,'context_bounds':c,'crs':'EPSG:5186','accepted_source':str(source),'accepted_source_sha256':meta['accepted_sha256'],
            'previous_manifest':str(PREVIOUS/'validation.json'),'previous_files_sha256':before,'style_reference':str(REFERENCE),'reference_metadata_sha256':sha(REFERENCE/'figure_metadata.json'),
            'style':'S11 vivid: raw-metre hillshade 315/45, tone .94+.18*(h-sin45); LC opacity .95; original gray building fill, blue roads, red POIs; no extra vector outlines/halos.',
            'scene_rasters':'Exact accepted class_fraction, valid_mask, raw_mean_m via existing display_layers().',
            'context_rasters':'Canonical native cells retained. Same hillshade formula with local projected source-cell spacing. No resampling of class/elevation values.',
            'scale':{'ticks_m':[0,250,500],'length_m':500,'coordinate_system':'EPSG:5186 grid metres','map_bar_pixel_difference':abs(map_px-bar_px),'placement':'Dedicated footer, no geographic observations obscured'},
            'vector_counts':{k:{'scene':len(scene[k]),'context':len(ctx[k])} for k in scene},
            'previous_outputs_unchanged':True,'source_archive_unchanged':True,'dpi':600,'script_sha256':sha(__file__),
            'files':{p.name:sha(p) for p in stage.iterdir() if p.is_file()}})
        stage.rename(out)
    print('PASS '+str(out))
if __name__=='__main__':main()
