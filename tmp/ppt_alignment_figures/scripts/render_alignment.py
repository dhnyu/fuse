"""Temporary presentation charts; reads accepted summary statistics only.
Reference: results/04-representation-analysis.typ, Alignment with Geographic
Scene Characteristics, eq:rank-correlation-coefficient. No scientific recomputation.
"""
from pathlib import Path
import argparse, hashlib, json, textwrap
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import colors,ticker
from matplotlib.lines import Line2D
from PIL import Image,ImageDraw,ImageFont

parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,default=Path(__file__).resolve().parents[1]);ROOT=parser.parse_args().output.resolve()
for sub in ['figures','data','notes']:(ROOT/sub).mkdir(parents=True,exist_ok=True)
assert not list((ROOT/'figures').glob('*.png')),'Choose a fresh output directory'
BASE=Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/s11_representation/df3b397b64b6aeebde547b2e')
SOURCE=BASE/'alignment_summaries/summaries/summary.parquet';MANIFEST=SOURCE.with_name('manifest.json');DICTIONARY=BASE/'descriptor_acceptance/accepted/dictionary.json'
RECEIPT=Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/s11_revalidation/s11rv_c41x8mg_/receipt.json')
THESIS=Path('/members/dhnyu/dhnyu-masters-dissertation/template/sections/chapters/results/04-representation-analysis.typ')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
before={str(p):sha(p) for p in [SOURCE,MANIFEST,DICTIONARY,RECEIPT,THESIS]}
manifest=json.loads(MANIFEST.read_text());receipt=json.loads(RECEIPT.read_text())
assert sha(SOURCE)==manifest['files']['summary.parquet']==receipt['verified_payload_hashes'][str(SOURCE)]
assert receipt['status']=='PASS'
raw=pq.read_table(SOURCE).to_pylist();assert len(raw)==220
lookup={(r['descriptor'],r['mode'],r['region']):r for r in raw}
dictionary=json.loads(DICTIONARY.read_text())
groups={'composition':'Scene composition','geometry':'Intrinsic geometry','configuration':'Spatial configuration','relations':'Relational structure','semantics':'Semantic attributes','environment':'Environmental context'}
# User-provided rounded values are only validation targets; graphs use accepted full precision.
provided='''Building coverage|-0.174|0.181|-0.167|0.181|9000
Road density|-0.134|0.169|-0.129|0.167|9000
POI density|-0.170|0.192|-0.164|0.192|9000
Mean building footprint size|-0.157|0.214|-0.153|0.213|8271
Mean building compactness|-0.113|0.187|-0.108|0.187|8271
Building orientation dispersion|-0.042|0.102|-0.039|0.100|8271
Road orientation dispersion|-0.069|0.137|-0.067|0.135|7739
Mean road segment length|-0.134|0.210|-0.132|0.209|7739
Building location dispersion|-0.085|0.147|-0.081|0.146|8271
Road location dispersion|-0.079|0.151|-0.077|0.151|7739
POI location dispersion|-0.082|0.149|-0.079|0.147|8455
Relation composition|-0.193|0.212|-0.189|0.211|8443
Mean relational degree|-0.150|0.204|-0.146|0.203|8627
Building use composition|-0.289|0.246|-0.280|0.245|7805
Building structure composition|-0.241|0.228|-0.233|0.227|7807
Road type composition|-0.076|0.149|-0.073|0.150|7739
Road hierarchy composition|-0.167|0.174|-0.163|0.175|7739
Mean lane count|-0.145|0.166|-0.141|0.165|7739
POI L2 composition|-0.187|0.228|-0.181|0.225|8455
Land cover composition|-0.281|0.154|-0.272|0.155|9000
Mean elevation|-0.313|0.173|-0.305|0.173|9000
Elevation variability|-0.210|0.182|-0.204|0.181|9000'''
expect=[line.split('|') for line in provided.splitlines()];assert len(expect)==len(dictionary)==22
checks=[];rows=[]
for d,e in zip(dictionary,expect):
    s=lookup[d['id'],'standard','rho'];n=lookup[d['id'],'nonlocal','rho']
    assert s['query_total_count']==n['query_total_count']==9000
    vals=[s['query_median'],s['query_iqr'],n['query_median'],n['query_iqr']]
    for actual,target in zip(vals,map(float,e[1:5])):
        assert round(actual,3)==target,(d['id'],actual,target)
        checks.append({'descriptor':d['id'],'table':'4-7','actual':actual,'provided':target,'pass':True})
    assert s['query_valid_count']==n['query_valid_count']==int(e[5])
    rows.append({'descriptor_id':d['id'],'descriptor_group':groups[d['family']],'descriptor':e[0],'standard_median_rho':vals[0],'standard_iqr_width':vals[1],'nonlocal_median_rho':vals[2],'nonlocal_iqr_width':vals[3],'valid_queries':s['query_valid_count'],'total_queries':9000})
T=pd.DataFrame(rows);T.to_csv(ROOT/'data/table47_alignment.csv',index=False)
regions=['Rank 1','Upper','Middle','Lower'];rkeys=['rank1','upper','middle','lower']
representatives=[('building_coverage','fraction',[.015,.051,.159,.161],[.038,.060,.157,.161]),('road_orientation_dispersion','dimensionless',[.081,.195,.292,.307],[.176,.214,.293,.307]),('building_use_composition','dimensionless L2',[.103,.237,.575,.745],[.241,.283,.575,.745]),('mean_relational_degree','neighbors/entity',[.729,1.737,4.319,4.381],[1.488,1.964,4.336,4.379]),('poi_density','entities/km²',[220.,878.4,2684.4,2909.],[556.,1033.8,2670.6,2907.4]),('landcover_composition','dimensionless L2',[.115,.248,.630,.708],[.234,.283,.633,.708])]
R=[]
for key,unit,sv,nv in representatives:
    for mode,targets in [('standard',sv),('nonlocal',nv)]:
        for rk,reg,target in zip(rkeys,regions,targets):
            value=lookup[key,mode,rk]['query_median'];dp=1 if key=='poi_density' else 3
            assert round(value,dp)==target,(key,mode,rk,value,target)
            checks.append({'descriptor':key,'table':'4-8','actual':value,'provided':target,'pass':True})
            R.append({'descriptor_id':key,'descriptor':T.set_index('descriptor_id').loc[key,'descriptor'],'unit':unit,'mode':mode,'rank_region':reg,'value':value})
R=pd.DataFrame(R);R.to_csv(ROOT/'data/table48_rank_regions.csv',index=False);pd.DataFrame(checks).to_csv(ROOT/'data/provided_value_checks.csv',index=False)
assert (T[['standard_median_rho','nonlocal_median_rho']]<0).all().all()
assert (T.standard_median_rho<T.nonlocal_median_rho).all()
ranked=T.sort_values('standard_median_rho');assert ranked.descriptor.head(3).tolist()==['Mean elevation','Building use composition','Land cover composition']
keys=[r[0] for r in representatives];names=[T.set_index('descriptor_id').loc[k,'descriptor'] for k in keys];units=[r[1] for r in representatives]
V=np.array([[[lookup[k,m,r]['query_median'] for r in rkeys] for k in keys] for m in ['standard','nonlocal']])
assert (np.diff(V,axis=2)>=0).all()
DIFF=V[1]-V[0];SCALE=V.max(axis=(0,2));NORM=V/SCALE[None,:,None];GAP=DIFF/V[0,:,3,None]
assert (abs(DIFF).argmax(axis=1)==0).all()
G=T.groupby('descriptor_group',sort=False)[['standard_median_rho','nonlocal_median_rho']].mean()*-1
G.to_csv(ROOT/'data/group_mean_strength.csv')
pd.DataFrame(GAP,index=names,columns=regions).to_csv(ROOT/'data/rank_region_gap_over_standard_lower.csv')

plt.rcParams.update({'font.family':'DejaVu Sans','font.size':15,'axes.titlesize':22,'axes.labelsize':17,'xtick.labelsize':13,'ytick.labelsize':14,'legend.fontsize':15,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#929AA0','axes.labelcolor':'#263238','text.color':'#263238','svg.fonttype':'path','pdf.fonttype':42})
C=['#26834A','#BF3D3D'];LABEL=['Standard','Non-local'];NEUTRAL='#657682'
handles=[Line2D([0],[0],color=c,marker='o',lw=2,label=l) for c,l in zip(C,LABEL)]
strong_note='Larger values indicate stronger correspondence.'
negative_note='More negative values indicate stronger correspondence.'
outputs=[]
def grid(ax,axis='x'):
    ax.grid(axis=axis,color='#E4E8EA',lw=.7);ax.set_axisbelow(True)
def title(fig,text,note=None):
    fig.suptitle(text,x=.045,y=.972,ha='left',fontsize=24)
    if note:fig.text(.045,.92,note,fontsize=13,color='#69757C',va='top')
def standard_legend(fig,y=.89):fig.legend(handles=handles,loc='upper right',bbox_to_anchor=(.97,y),frameon=False,ncol=2)
def overview_axes():
    fig,ax=plt.subplots(figsize=(16,11));fig.subplots_adjust(left=.33,right=.95,bottom=.09,top=.84);return fig,ax

def dumbbell(ax,frame=ranked,group_labels=True):
    y=np.arange(len(frame));ax.hlines(y,frame.standard_median_rho,frame.nonlocal_median_rho,color='#ABB5BA',lw=2.5)
    for col,c in zip(['standard_median_rho','nonlocal_median_rho'],C):ax.scatter(frame[col],y,c=c,s=45,zorder=3)
    ax.axvline(0,color='#727B82',lw=1);ax.set(yticks=y,yticklabels=frame.descriptor,ylim=(len(frame)-.5,-.5),xlim=(-.335,.006),xlabel='Median Spearman rho');grid(ax)
    if group_labels:
        for i,g in enumerate(frame.descriptor_group):ax.text(1.04,i,g,transform=ax.get_yaxis_transform(),va='center',fontsize=11,color='#69757C')

def bars(ax,negative=False):
    frame=ranked;y=np.arange(22)
    for offset,col,c,label in zip([-.19,.19],['standard_median_rho','nonlocal_median_rho'],C,LABEL):ax.barh(y+offset,frame[col]*(1 if negative else -1),height=.34,color=c,alpha=.8,label=label)
    ax.set(yticks=y,yticklabels=frame.descriptor,ylim=(21.6,-.6),xlabel='Median Spearman rho' if negative else 'Alignment strength (-median rho)');ax.set_xlim((-.335,0) if negative else (0,.335));grid(ax)

def alignment_heat(ax,fig):
    values=T[['standard_median_rho','nonlocal_median_rho']].to_numpy();im=ax.imshow(-values,cmap='Blues',vmin=0,vmax=.33,aspect='auto')
    ax.set(xticks=[0,1],xticklabels=LABEL,yticks=np.arange(22),yticklabels=T.descriptor);ax.tick_params(axis='x',top=True,labeltop=True,bottom=False,labelbottom=False)
    for i in range(22):
        for j in range(2):ax.text(j,i,f'{values[i,j]:.3f}',ha='center',va='center',color='white' if -values[i,j]>.19 else '#20313C',fontsize=14)
    start=0
    for g,part in T.groupby('descriptor_group',sort=False):
        end=start+len(part);ax.axhline(end-.5,color='white',lw=3);ax.text(1.04,(start+end-1)/2,'\n'.join(textwrap.wrap(g,20)),transform=ax.get_yaxis_transform(),va='center',fontsize=13,color='#58666D');start=end
    cb=fig.colorbar(im,ax=ax,fraction=.035,pad=.31);cb.set_label('Alignment strength (-median rho)')

def scatter(ax,annotate=True):
    ax.plot([-.34,0],[-.34,0],ls='--',lw=1.4,color='#9DA5AA',label='Equal medians')
    ax.scatter(T.standard_median_rho,T.nonlocal_median_rho,s=65,color=NEUTRAL,edgecolor='white',lw=.5,zorder=3)
    ax.set(xlabel='Standard median Spearman rho',ylabel='Non-local median Spearman rho',xlim=(-.34,0),ylim=(-.34,0));ax.set_aspect('equal');ax.xaxis.set_major_locator(ticker.MaxNLocator(5));ax.yaxis.set_major_locator(ticker.MaxNLocator(5));grid(ax,'both')
    if annotate:
        positions={'Mean elevation':(-.325,-.20),'Building use composition':(-.325,-.12),'Land cover composition':(-.20,-.315),'Building orientation dispersion':(-.24,-.028),'Road orientation dispersion':(-.315,-.072)}
        for name,xy in positions.items():
            r=T[T.descriptor==name].iloc[0];ax.annotate(name,(r.standard_median_rho,r.nonlocal_median_rho),xytext=xy,fontsize=11,arrowprops={'arrowstyle':'-','color':'#ADB6BC','lw':.8})

def group_summary(ax,compact=False):
    y=np.arange(len(G));names_g=[g+' ('+str((T.descriptor_group==g).sum())+')' for g in G.index]
    for offset,col,c in zip([-.18,.18],G.columns,C):ax.barh(y+offset,G[col],height=.32,color=c,alpha=.85)
    ax.set(yticks=y,yticklabels=names_g,ylim=(5.6,-.6),xlim=(0,.30),xlabel='Mean descriptor alignment strength (-median rho)');grid(ax)
    if compact:ax.set_yticklabels([g.replace(' ','\n',1) for g in G.index],fontsize=11);ax.set_xlabel('Mean alignment strength (-median rho)',fontsize=12)

def coverage(ax):
    y=np.arange(22);vals=T.valid_queries.to_numpy();ax.barh(y,np.full(22,9000),color='#EDF0F2',height=.64);ax.barh(y,vals,color=NEUTRAL,height=.64)
    for i,v in enumerate(vals):ax.text(v+50,i,f'{v:,}  ({v/9000:.1%})',va='center',fontsize=12)
    ax.set(yticks=y,yticklabels=T.descriptor,ylim=(21.6,-.6),xlim=(0,10600),xlabel='Valid queries');ax.axvline(9000,color='#A5ADB2',ls='--',lw=1);ax.set_xticks([0,3000,6000,9000],['0','3,000','6,000','9,000']);grid(ax)

def region_line(ax,i,compact=False):
    for m,c in enumerate(C):ax.plot(np.arange(4),V[m,i],color=c,marker='o' if m==0 else 's',ls='-' if m==0 else '--',lw=2.3,ms=6,label=LABEL[m])
    ax.set(xticks=np.arange(4),xticklabels=regions,xlabel='Rank region',ylabel=f'Descriptor difference\n({units[i]})',ylim=(0,V[:,i].max()*1.15))
    ax.set_title(names[i],fontsize=15 if compact else 18,pad=12);grid(ax,'y')
    ax.yaxis.set_major_locator(ticker.MaxNLocator(4));ax.tick_params(labelsize=11 if compact else 13)

def rank_heatmaps():
    fig,axes=plt.subplots(1,2,figsize=(16,8.5));fig.subplots_adjust(left=.24,right=.87,bottom=.13,top=.77,wspace=.14)
    title(fig,'Descriptor differences across rank regions','Cell labels: original units. Color: each descriptor divided by its maximum across both modes.')
    for m,ax in enumerate(axes):
        im=ax.imshow(NORM[m],cmap='Blues',vmin=0,vmax=1,aspect='auto')
        ax.set(xticks=range(4),xticklabels=regions,yticks=range(6),yticklabels=[f'{n}\n({u})' for n,u in zip(names,units)] if m==0 else ['']*6,xlabel='Rank region');ax.set_title(LABEL[m],color=C[m],pad=15)
        for i in range(6):
            for j in range(4):ax.text(j,i,f'{V[m,i,j]:.1f}' if i==4 else f'{V[m,i,j]:.3f}',ha='center',va='center',fontsize=13,color='white' if NORM[m,i,j]>.55 else '#20313C')
    cb=fig.colorbar(im,ax=axes.tolist(),fraction=.025,pad=.03);cb.set_label('Within-descriptor relative difference');return fig

def gap_heat(ax,fig,compact=False):
    im=ax.imshow(GAP,cmap='RdBu_r',vmin=-.32,vmax=.32,aspect='auto')
    ax.set(xticks=range(4),xticklabels=regions,yticks=range(6),yticklabels=names,xlabel='Rank region')
    for i in range(6):
        for j in range(4):
            value=GAP[i,j] if compact else DIFF[i,j]
            text=f'{value:+.1%}' if compact else (f'{value:+.1f}' if i==4 else f'{value:+.3f}')
            ax.text(j,i,text,ha='center',va='center',fontsize=10 if compact else 14,color='white' if abs(GAP[i,j])>.2 else '#25333C')
    cb=fig.colorbar(im,ax=ax,fraction=.035,pad=.03);cb.ax.yaxis.set_major_formatter(ticker.PercentFormatter(1));cb.set_label('Gap / Standard Lower',fontsize=11 if compact else 15)
    if compact:ax.set_yticklabels([n.replace(' composition','\ncomposition').replace(' dispersion','\ndispersion') for n in names],fontsize=10)

def save(fig,name,description,descriptor_count=None):
    fig.canvas.draw();renderer=fig.canvas.get_renderer()
    # Verify that visible labels, panel notes, and figure titles fit the canvas.
    texts=list(fig.texts)
    for ax in fig.axes:
        texts += [ax.title,ax.xaxis.label,ax.yaxis.label,*ax.texts]
        texts += [t for t in ax.get_xticklabels() if min(ax.get_xlim())<=t.get_position()[0]<=max(ax.get_xlim())]
        texts += [t for t in ax.get_yticklabels() if min(ax.get_ylim())<=t.get_position()[1]<=max(ax.get_ylim())]
    for t in texts:
        if not t.get_visible() or not t.get_text():continue
        b=t.get_window_extent(renderer);fb=fig.bbox
        assert b.x0>=-2 and b.y0>=-2 and b.x1<=fb.width+2 and b.y1<=fb.height+2,(name,t.get_text(),b.bounds)
    for ext in ['png','svg','pdf']:
        p=ROOT/'figures'/f'{name}.{ext}';assert not p.exists();fig.savefig(p,dpi=300,facecolor='white')
    with Image.open(ROOT/'figures'/f'{name}.png') as im:
        dims=list(im.size);assert im.width>=1600
        if im.mode=='RGBA':assert im.getchannel('A').getextrema()==(255,255)
    (ROOT/'notes'/f'{name}.txt').write_text(description+'\n\nSource: '+str(SOURCE)+'\nFull-precision accepted summaries; display-only transformations. No retrieval, correlations or descriptors recomputed.\n')
    outputs.append({'name':name,'pixels':dims,'description':description,'descriptor_count':descriptor_count});plt.close(fig)

fig,ax=overview_axes();fig.subplots_adjust(right=.76);title(fig,'Descriptor alignment: Standard vs Non-local',negative_note);standard_legend(fig);dumbbell(ax)
save(fig,'table47_dumbbell_ranked','All 22 descriptors sorted by Standard median rho. A gray connector shows the small mode gap; a group label on each row provides thematic context. The top three are mean elevation, building use and land cover.',22)
for neg,name in [(False,'table47_groupedbar_alignment_strength'),(True,'table47_groupedbar_median_rho')]:
    fig,ax=overview_axes();title(fig,'Alignment across geographic scene characteristics',negative_note if neg else strong_note);standard_legend(fig);bars(ax,neg)
    save(fig,name,'All 22 descriptors sorted by Standard rho; paired bars compare modes. '+(negative_note if neg else 'Strength is exactly -median rho; no pooling of query-level correlations. '+strong_note),22)
fig,ax=overview_axes();fig.subplots_adjust(left=.34,right=.90);title(fig,'Geographic-characteristic alignment by descriptor group','Cells: median Spearman rho. '+negative_note);alignment_heat(ax,fig)
save(fig,'table47_heatmap','All 22 descriptors in original group order. Cell numbers are original negative median rho; color intensity is -rho. White separators and right-side labels distinguish descriptor groups.',22)
fig,ax=plt.subplots(figsize=(12.8,9));fig.subplots_adjust(left=.16,right=.95,bottom=.14,top=.81);title(fig,'Standard and Non-local alignment remain similar',negative_note);scatter(ax)
save(fig,'table47_standard_vs_nonlocal_scatter','One point per descriptor (22 total), against the equality line. Points above the line have a less negative Non-local median. Five key strong and weak descriptors are labeled.',22)
fig,ax=plt.subplots(figsize=(14,8));fig.subplots_adjust(left=.30,right=.96,bottom=.15,top=.78);title(fig,'Alignment strength by descriptor group','Unweighted mean of descriptor-level strengths; descriptor counts in parentheses. '+strong_note);standard_legend(fig,.90);group_summary(ax)
save(fig,'table47_group_summary','A descriptive, unweighted average of -median rho within each of six groups, computed from existing summaries. It is not a pooled Spearman coefficient or a measure weighted by valid-query count.',22)
fig,ax=overview_axes();title(fig,'Valid-query support varies by descriptor','Dark bar: valid queries. Light remainder: undefined queries, out of 9,000.');coverage(ax)
save(fig,'table47_valid_query_counts','All 22 descriptor support counts, common to both modes, with percentage of 9,000 evaluation queries. Undefined descriptors remain missing and are not imputed as zero.',22)
fig,axes=plt.subplots(2,3,figsize=(17,10));fig.subplots_adjust(left=.08,right=.98,bottom=.10,top=.80,wspace=.46,hspace=.58);title(fig,'Descriptor differences increase toward lower ranks','Separate y-axis scales retain each descriptor’s original units.');standard_legend(fig,.90)
for i,ax in enumerate(axes.flat):region_line(ax,i)
save(fig,'table48_rank_region_lines','Six representative descriptors in their original units. Values are medians across queries of the mean valid descriptor difference within each region. All six stored profiles are nondecreasing in both modes; differences between modes are largest at Rank 1.',6)
fig=rank_heatmaps();save(fig,'table48_heatmap_dualmode','Two mode heatmaps for all six representative descriptors. Each row uses a common denominator across both modes: the maximum of that descriptor’s eight stored values. Exact displayed values remain in original units, so no cross-unit absolute magnitude comparison is implied.',6)
fig,ax=plt.subplots(figsize=(16,8.5));fig.subplots_adjust(left=.30,right=.94,bottom=.13,top=.80);title(fig,'Non-local changes are concentrated at Rank 1','Cells: Non-local − Standard in original units. Color: gap / Standard Lower for each descriptor.');gap_heat(ax,fig)
# Include units on the raw-difference view.
ax.set_yticklabels([f'{n}\n({u})' for n,u in zip(names,units)],fontsize=13)
save(fig,'table48_nonlocal_minus_standard','Cell numbers are raw Non-local minus Standard differences. Diverging colors use gap divided by the descriptor’s Standard Lower value to compare patterns across incompatible units; this denominator is fixed within each row. Tiny negative Middle/Lower gaps are retained, not clipped.',6)
with plt.rc_context({'axes.labelsize':12,'xtick.labelsize':10,'ytick.labelsize':11,'legend.fontsize':11}):
    fig=plt.figure(figsize=(19.2,10.8));gs=fig.add_gridspec(2,2,left=.17,right=.96,bottom=.09,top=.82,hspace=.68,wspace=.65)
    title(fig,'Geographic alignment persists beyond local neighbors','Strength = -median rho: larger is stronger. Group means are descriptive averages across descriptors.');standard_legend(fig,.90)
    a=fig.add_subplot(gs[0,0]);group_summary(a,True);a.set_title('(a) Environmental context is strongest',loc='left',fontsize=16,pad=16)
    b=fig.add_subplot(gs[0,1]);scatter(b,False);b.set_title('(b) Both modes remain similar',loc='left',fontsize=16,pad=16)
    c=fig.add_subplot(gs[1,0]);region_line(c,5,True);c.set_title('');c.set_title('(c) Land cover across rank regions',loc='left',fontsize=16,pad=16)
    d=fig.add_subplot(gs[1,1]);gap_heat(d,fig,True);d.set_title('(d) Gap / Standard Lower',loc='left',fontsize=16,pad=16)
    save(fig,'alignment_summary_multipanel','Four views: descriptive group mean strength, all 22 descriptor medians compared between modes, land-cover rank-region lines in original units, and normalized mode gaps for all six representative descriptors. Panel (d) uses percentage of each descriptor’s Standard Lower difference, not percentage change from each region’s own value.',22)
assert all(sha(Path(p))==h for p,h in before.items())
validation={'created_kst':datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),'source':'Existing accepted full-precision machine-readable summary; supplied rounded values used only for validation','input_sha256':before,'provided_numeric_values_checked':len(checks),'valid_query_counts_checked':22,'overview_descriptor_count':22,'representative_descriptor_count':6,'all_medians_negative':True,'all_nonlocal_medians_less_negative':True,'six_profiles_nondecreasing_both_modes':True,'six_maximum_absolute_gaps_at_rank1':True,'source_preservation':'PASS','text_canvas_bounds':'PASS','scientific_recomputation':False,'figures':outputs}
(ROOT/'data/validation.json').write_text(json.dumps(validation,indent=2))
# Generate review contact sheet from final PNGs.
tiles=[]
for f in outputs:
    im=Image.open(ROOT/'figures'/f"{f['name']}.png").convert('RGB');im.thumbnail((960,660));tile=Image.new('RGB',(980,710),'white');tile.paste(im,((980-im.width)//2,15));ImageDraw.Draw(tile).text((10,685),f['name'],font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',18),fill='black');tiles.append(tile)
sheet=Image.new('RGB',(1960,710*((len(tiles)+1)//2)),'#E1E5E8')
for i,tile in enumerate(tiles):sheet.paste(tile,((i%2)*980,(i//2)*710))
sheet.save(ROOT/'notes/contact_sheet.png')
print(json.dumps({'figures':len(outputs),'source_values_checked':len(checks),'status':'PASS'},indent=2))
