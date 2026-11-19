"""Presentation-only plots of saved Rank-1 records, never rerun retrieval.
Method: thesis results/03-spatial-scene-retrieval.typ, Retrieval Protocol and
Overall Retrieval Behavior. Delta = saved Standard score - saved Non-local score.
"""
from pathlib import Path
import json, hashlib, tempfile, subprocess, argparse
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager, ticker
from fontTools.ttLib import TTFont
from PIL import Image, ImageOps, ImageDraw, ImageFont

parser=argparse.ArgumentParser()
parser.add_argument('--output',type=Path,default=Path(__file__).resolve().parents[1])
ROOT=parser.parse_args().output.resolve()
for sub in ['figures','data_check']:(ROOT/sub).mkdir(parents=True,exist_ok=True)
assert not list((ROOT/'figures').glob('*.png')), 'Use a fresh --output directory; existing figures are preserved.'
SOURCE=Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/fm_retrieval_behavior/20260924_0352_full')
THESIS=Path('/members/dhnyu/dhnyu-masters-dissertation/template/sections/chapters/results/03-spatial-scene-retrieval.typ')
FONT='/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc'
fontfile=Path(tempfile.gettempdir())/'ppt_retrieval_noto_kr_regular.otf'
TTFont(FONT,fontNumber=1).save(fontfile)
font_manager.fontManager.addfont(str(fontfile))
plt.rcParams.update({'font.family':'Noto Sans CJK KR','font.size':16,'axes.titlesize':21,'axes.labelsize':18,'xtick.labelsize':15,'ytick.labelsize':15,'legend.fontsize':15,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#8B9397','axes.labelcolor':'#283239','text.color':'#283239','axes.unicode_minus':False,'svg.fonttype':'path','pdf.fonttype':42,'savefig.facecolor':'white'})
COLORS=['#26834A','#BF3D3D']; LABELS=['일반 검색 (Standard)','비국소 검색 (Non-local)']; PURPLE='#665298'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
manifest=json.loads((SOURCE/'audit_manifest.json').read_text())
files=[SOURCE/n for n in ['master_query_table.parquet','rank1_transition_standard_to_nonlocal.csv','audit_manifest.json','output_checksums.json','independent_acceptance_checks.csv','summary_statistics.csv']]+[THESIS]
snapshot={str(p):sha(p) for p in files}
checksums=json.loads((SOURCE/'output_checksums.json').read_text())
for p in files:
    if p.name in checksums: assert sha(p)==checksums[p.name],p
assert manifest['query_count']==9000 and not manifest['pilot'] and manifest['all_invariants_pass']
assert (pd.read_csv(SOURCE/'independent_acceptance_checks.csv').status=='PASS').all()
master=pd.read_parquet(SOURCE/'master_query_table.parquet')
assert len(master)==18000 and not master.duplicated(['query_scene_id','mode']).any()
S=master[master['mode']=='standard'].set_index('query_scene_id').sort_index()
N=master[master['mode']=='nonlocal'].set_index('query_scene_id').sort_index()
assert len(S)==len(N)==9000 and S.index.equals(N.index)
assert np.isfinite(master[['rank1_similarity','rank1_distance_m']]).all().all()
assert (S.eligible_count==8999).all() and (N.rank1_distance_m>=2000).all()
# Independent read-only parity check against accepted stored ranking bands.
bandpath=Path(manifest['source_paths']['bands']); snapshot[str(bandpath)]=sha(bandpath)
bands=pq.read_table(bandpath,filters=[('rank','=',1),('configuration','=','cmp_FM')]).to_pandas()
assert len(bands)==18000
for mode,rows in [('standard',S),('nonlocal',N)]:
    b=bands[bands['mode']==mode].set_index('query_scene_id').sort_index()
    assert b.index.equals(rows.index)
    assert (b.candidate_scene_id==rows.rank1_scene_id).all()
    assert np.array_equal(b.cosine.values,rows.rank1_similarity.values)
    assert np.array_equal(b.distance_m.values,rows.rank1_distance_m.values)
A=S.rank1_similarity.to_numpy(); B=N.rank1_similarity.to_numpy()
D=S.rank1_distance_km.to_numpy(); E=N.rank1_distance_km.to_numpy(); DELTA=A-B
CHANGED=(S.rank1_scene_id!=N.rank1_scene_id).to_numpy()
assert (DELTA>=0).all() and np.array_equal(CHANGED,D<2)
t=pd.read_csv(SOURCE/'rank1_transition_standard_to_nonlocal.csv',float_precision='round_trip').set_index('query_scene_id').sort_index()
assert t.index.equals(S.index)
assert np.array_equal(t.similarity_drop.values,DELTA)
assert np.array_equal(~t.retained.values,CHANGED)

stats={}
for name,sim,dist in [('standard',A,D),('nonlocal',B,E)]:
    stats[name]={'mean_similarity':float(sim.mean()),'median_similarity':float(np.median(sim)),'similarity_q25':float(np.quantile(sim,.25)),'similarity_q75':float(np.quantile(sim,.75)),'similarity_ge_0.90_percent':float((sim>=.9).mean()*100),'median_distance_km':float(np.median(dist)),'distance_q25_km':float(np.quantile(dist,.25)),'distance_q75_km':float(np.quantile(dist,.75)),'distance_lt_250m_percent':float((dist<.25).mean()*100),'distance_lt_2km_percent':float((dist<2).mean()*100),'distance_ge_10km_percent':float((dist>=10).mean()*100)}
stats['paired']={'changed_count':int(CHANGED.sum()),'changed_percent':float(CHANGED.mean()*100),'retained_count':int((~CHANGED).sum()),'median_decrease':float(np.median(DELTA)),'mean_decrease':float(DELTA.mean()),'strict_decrease_count':int((DELTA>0).sum()),'zero_decrease_count':int((DELTA==0).sum()),'changed_with_equal_score_count':int((CHANGED & (DELTA==0)).sum())}
expected={'standard':{'mean_similarity':(.802,3),'median_similarity':(.796,3),'similarity_q25':(.724,3),'similarity_q75':(.881,3),'similarity_ge_0.90_percent':(20.4,1),'median_distance_km':(.164,3),'distance_q25_km':(.084,3),'distance_q75_km':(1.617,3),'distance_lt_250m_percent':(60.8,1),'distance_lt_2km_percent':(76.1,1),'distance_ge_10km_percent':(11.3,1)},'nonlocal':{'mean_similarity':(.691,3),'median_similarity':(.682,3),'similarity_q25':(.642,3),'similarity_q75':(.727,3),'similarity_ge_0.90_percent':(2.1,1),'median_distance_km':(9.314,3),'distance_q25_km':(4.917,3),'distance_q75_km':(15.721,3),'distance_ge_10km_percent':(46.4,1)},'paired':{'changed_percent':(76.1,1),'median_decrease':(.094,3),'mean_decrease':(.111,3)}}
comparisons=[]
for group,fields in expected.items():
    for field,(value,dp) in fields.items():
        actual=stats[group][field]; passed=round(actual,dp)==value
        comparisons.append({'group':group,'metric':field,'actual':actual,'thesis':value,'decimal_places':dp,'pass':passed})
assert all(r['pass'] for r in comparisons)
pd.DataFrame(comparisons).to_csv(ROOT/'data_check/thesis_comparison.csv',index=False)
(ROOT/'data_check/summary_statistics.json').write_text(json.dumps(stats,ensure_ascii=False,indent=2))
# Save only the tiny aggregations, not copied query-level research data.
cat_edges=[0,.25,2,10,np.inf]; cat_labels=['<250 m','250 m–<2 km','2–<10 km','≥10 km']
cat_counts=np.array([np.histogram(x,cat_edges)[0] for x in [D,E]])
assert (cat_counts.sum(axis=1)==9000).all()
pd.DataFrame(cat_counts,index=['standard','nonlocal'],columns=cat_labels).to_csv(ROOT/'data_check/distance_category_counts.csv')


def tidy(ax,ypercent=False):
    ax.grid(axis='y',color='#E3E7E9',lw=.7);ax.set_axisbelow(True)
    if ypercent:ax.yaxis.set_major_formatter(ticker.PercentFormatter(1))
def legend(ax,loc='best'):
    ax.legend(frameon=False,loc=loc)
def ecdf(ax,values,color,label):
    v=np.sort(values);ax.step(np.r_[v[0],v],np.r_[0,np.arange(1,len(v)+1)/len(v)],where='post',color=color,lw=2.6,label=label)
def note(ax,text,xy=(.03,.96),ha='left',va='top'):
    ax.text(*xy,text,transform=ax.transAxes,ha=ha,va=va,fontsize=15,bbox={'facecolor':'white','edgecolor':'none','alpha':.9,'pad':5})
def sim_ecdf(ax):
    for x,c,l in zip([A,B],COLORS,LABELS):ecdf(ax,x,c,l)
    ax.axvline(.9,color='#606870',ls='--',lw=1.4)
    ax.set(xlabel='Rank-1 코사인 유사도',ylabel='누적 비율',xlim=(.45,1.01),ylim=(0,1.02));tidy(ax,True);legend(ax,'upper left')
    note(ax,f'유사도 ≥0.90\nStandard  {(A>=.9).mean():.1%}\nNon-local  {(B>=.9).mean():.1%}',(.97,.1),'right','bottom')
def sim_hist(ax):
    bins=np.linspace(.45,1.000001,34)
    for x,c,l in zip([A,B],COLORS,LABELS):ax.hist(x,bins=bins,weights=np.ones(len(x))/len(x),histtype='stepfilled',alpha=.27,color=c,label=l,edgecolor=c,lw=1.8)
    ax.set(xlabel='Rank-1 코사인 유사도',ylabel='구간별 질의 비율',xlim=(.45,1.01));tidy(ax,True);legend(ax,'upper left')
    note(ax,'동일 구간 폭 · 각 모드 9,000개 질의',(.03,.76))
def sim_violin(ax):
    v=ax.violinplot([A,B],positions=[1,2],vert=False,showextrema=False,widths=.7,points=200)
    for body,c in zip(v['bodies'],COLORS):body.set_facecolor(c);body.set_edgecolor(c);body.set_alpha(.3)
    for y,x,c in zip([1,2],[A,B],COLORS):
        q=np.quantile(x,[.25,.5,.75]);ax.plot([q[0],q[2]],[y,y],lw=7,color=c);ax.plot(q[1],y,'o',color='white',mec=c,ms=11);ax.text(q[1],y-.44,f'중앙값 {q[1]:.3f}',ha='center',fontsize=15,color=c)
    ax.set(yticks=[1,2],yticklabels=LABELS,xlabel='Rank-1 코사인 유사도',xlim=(.45,1.01),ylim=(2.6,.4));ax.grid(axis='x',color='#E3E7E9');ax.spines['left'].set_visible(False)
    note(ax,'굵은 선: 사분위 범위  ·  흰 점: 중앙값',(.02,.02),va='bottom')
def delta_hist(ax):
    bins=np.linspace(0,.5,31);ax.hist(DELTA,bins=bins,weights=np.ones(9000)/9000,color=PURPLE,alpha=.85,edgecolor='white',lw=.6)
    ax.axvline(0,color='#383C43',ls='--',lw=1.6);ax.axvline(np.median(DELTA),color=PURPLE,ls=':',lw=2)
    ax.set(xlabel='유사도 감소량 (Standard − Non-local)',ylabel='구간별 질의 비율',xlim=(-.012,.51));tidy(ax,True)
    note(ax,f'중앙값 감소  {np.median(DELTA):.3f}\n평균 감소  {DELTA.mean():.3f}\n감소 없음  {(DELTA==0).mean():.1%}',(.97,.94),'right')
def sim_hex(ax):
    h=ax.hexbin(A,B,gridsize=45,extent=(.45,1.005,.45,1.005),mincnt=1,bins='log',cmap='viridis',linewidths=.2)
    ax.plot([.45,1.005],[.45,1.005],ls='--',color='#62666A',lw=1.5)
    ax.set(xlabel='Standard Rank-1 코사인 유사도',ylabel='Non-local Rank-1 코사인 유사도',xlim=(.45,1.005),ylim=(.45,1.005));ax.set_aspect('equal')
    cb=ax.figure.colorbar(h,ax=ax,pad=.035);cb.set_label('질의 수 (로그 색상 척도)')
    note(ax,f'유사도 감소  {(DELTA>0).mean():.1%}\n동일 점수  {(DELTA==0).mean():.1%}',(.03,.96))
def dist_ecdf(ax):
    for x,c,l in zip([D,E],COLORS,LABELS):ecdf(ax,x,c,l)
    for v in [.25,2,10]:ax.axvline(v,color='#9CA3A8',ls='--',lw=1)
    ax.set(xscale='log',xlabel='질의–후보 중심거리 (km, 로그 척도)',ylabel='누적 비율',xlim=(.001,60),ylim=(0,1.02))
    ax.set_xticks([.001,.01,.1,.25,2,10,50],['0.001','0.01','0.1','0.25','2','10','50']);tidy(ax,True);legend(ax,'upper left')
    note(ax,f'거리 중앙값\nStandard  {np.median(D):.3f} km\nNon-local  {np.median(E):.3f} km',(.97,.08),'right','bottom')
def dist_box(ax):
    bp=ax.boxplot([D,E],vert=False,patch_artist=True,widths=.45,whis=(5,95),showfliers=True,flierprops={'marker':'.','markersize':2,'alpha':.13},medianprops={'color':'#222222','lw':2})
    for box,c in zip(bp['boxes'],COLORS):box.set_facecolor(c);box.set_alpha(.4)
    ax.set(xscale='log',yticks=[1,2],yticklabels=LABELS,xlabel='질의–후보 중심거리 (km, 로그 척도)',xlim=(.001,60),ylim=(2.6,.4));ax.set_xticks([.001,.01,.1,1,10,50],['0.001','0.01','0.1','1','10','50']);ax.grid(axis='x',color='#E3E7E9')
    for y,x,c in zip([1,2],[D,E],COLORS):ax.text(np.median(x),y-.33,f'중앙값 {np.median(x):.3f} km',ha='center',color=c,fontsize=15)
    note(ax,'상자: 25–75%  ·  수염: 5–95%  ·  점: 나머지 관측치',(.01,.02),va='bottom')
def dist_stack(ax):
    palette=['#DDE5EA','#AABECE','#608AAB','#244C72'];left=np.zeros(2)
    for j,(label,c) in enumerate(zip(cat_labels,palette)):
        vals=cat_counts[:,j]/9000;ax.barh([0,1],vals,left=left,color=c,height=.52,label=label,edgecolor='white',lw=2)
        for i,val in enumerate(vals):
            if val:ax.text(left[i]+val/2,i,f'{val:.1%}',ha='center',va='center',color='#22313C' if j<2 else 'white',fontsize=18)
        left+=vals
    ax.set(yticks=[0,1],yticklabels=LABELS,xlim=(0,1),ylim=(1.6,-.6),xlabel='전체 질의 중 비율');ax.xaxis.set_major_formatter(ticker.PercentFormatter(1));ax.legend(loc='upper center',bbox_to_anchor=(.5,1.15),ncol=4,frameon=False,fontsize=14);ax.spines['left'].set_visible(False)
    for tick,c in zip(ax.get_yticklabels(),COLORS):tick.set_color(c)
def identity(ax):
    values=[CHANGED.mean(),1-CHANGED.mean()];left=0
    for val,label,c in zip(values,['후보 변경','후보 유지'],[PURPLE,'#DCE2E6']):
        ax.barh(0,val,left=left,color=c,height=.5,edgecolor='white',lw=3)
        ax.text(left+val/2,0,f'{label}\n{val:.1%}\n{round(val*9000):,}개',ha='center',va='center',fontsize=25,color='white' if left==0 else '#283239');left+=val
    ax.set(xlim=(0,1),ylim=(-.65,.65),yticks=[],xlabel='전체 9,000개 질의 중 비율');ax.xaxis.set_major_formatter(ticker.PercentFormatter(1));ax.spines['left'].set_visible(False)
    note(ax,'Standard → Non-local 전환 시 Rank-1 장면 ID 비교',(.5,.96),'center')

entries=[
('rank1_similarity_ecdf','Non-local에서 Rank-1 유사도 분포가 낮아진다',sim_ecdf,'분포 전체와 유사도 0.90 이상의 비율을 비교한다. 평균만 제시하는 것보다 전체 이동과 상위 꼬리 차이를 명확히 보여준다.'),
('rank1_similarity_hist','Standard와 Non-local의 유사도 분포',sim_hist,'같은 구간 경계로 정규화한 histogram. 각 막대 높이는 전체 query 중 해당 구간의 비율이다. 두 분포의 폭과 꼬리를 비교한다.'),
('rank1_similarity_violin','유사도 분포의 중심과 폭 비교',sim_violin,'Violin은 KDE로 평활한 형태이고 흰 점과 굵은 선은 실제 중앙값/IQR이다. 범위 밖 외삽은 하지 않는다. 정확한 누적 비율 비교에는 ECDF를 권장한다.'),
('rank1_similarity_delta_hist','같은 질의에서도 Rank-1 유사도가 감소한다',delta_hist,'같은 query ID끼리 연결해 Standard − Non-local을 계산했다. 첫 histogram 구간에는 정확히 0인 값과 작은 양수 감소량이 함께 포함되며, 0의 비율은 별도로 표기했다.'),
('rank1_similarity_hexbin','동일 질의의 두 Rank-1 유사도 비교',sim_hex,'9,000개의 짝을 hexbin으로 집계한다. 대각선 아래는 Non-local 점수가 더 낮은 query이며, 대각선 위의 동일 점수와 후보 ID 유지 여부는 별개다. 색상은 로그 query 수이다.'),
('rank1_distance_ecdf_log','Non-local은 더 먼 후보를 선택한다',dist_ecdf,'거리 ECDF의 가로축을 로그로 표시하여 매우 짧은 Standard 거리부터 수십 km까지 함께 보여준다. 250 m, 2 km, 10 km 보조선을 포함한다. 거리는 EPSG:5186 중심 간 평면거리이다.'),
('rank1_distance_boxplot_log','Rank-1 거리의 중앙값과 긴 꼬리',dist_box,'실제 거리의 사분위수와 5/95 백분위수를 로그 축에 표시한 boxplot이다. 수염 밖의 점은 제외 데이터나 오류가 아니라 나머지 관측치다.'),
('rank1_distance_stackedbar','가까운 후보에서 먼 후보로 이동',dist_stack,'각 모드 9,000개 query를 네 가지 서로 겹치지 않는 거리 구간에 배분했다. 거리 재분배를 가장 빠르게 이해할 수 있다. 색상은 거리 구간이며 모드는 행으로 구분한다.'),
('rank1_candidate_change_bar','Non-local 전환 시 Rank-1 후보 변경',identity,'후보 ID가 달라진 비율과 유지된 비율을 보여준다. 변경은 6,849/9,000=76.1%. 점수 감소 여부와 혼동하지 않도록 ID 변경으로 정의한다. 보라색/회색은 변경/유지 상태이다.')]
outputs=[]
def save(fig,name,description):
    fig.canvas.draw()
    for ax in fig.axes:
        for txt in [ax.title,ax.xaxis.label,ax.yaxis.label,*ax.get_xticklabels(),*ax.get_yticklabels(),*ax.texts]:
            if not txt.get_visible() or not txt.get_text():continue
            if txt in ax.get_xticklabels() and not min(ax.get_xlim()) <= txt.get_position()[0] <= max(ax.get_xlim()):continue
            if txt in ax.get_yticklabels() and not min(ax.get_ylim()) <= txt.get_position()[1] <= max(ax.get_ylim()):continue
            box=txt.get_window_extent(fig.canvas.get_renderer()); fb=fig.bbox
            assert box.x0>=-2 and box.y0>=-2 and box.x1<=fb.width+2 and box.y1<=fb.height+2,(name,txt.get_text(),box.bounds)
    for ext in ['png','svg','pdf']:
        path=ROOT/'figures'/f'{name}.{ext}';assert not path.exists(),path
        fig.savefig(path,dpi=300,facecolor='white')
    (ROOT/'figures'/f'{name}.txt').write_text(description+'\n\n입력: '+str(SOURCE/'master_query_table.parquet')+'\n9,000개 query, FM, Standard/Non-local Rank-1. 저장된 결과만 집계; 검색 재계산 없음.\n')
    with Image.open(ROOT/'figures'/f'{name}.png') as im:
        assert im.width>=1600; pixels=list(im.size)
    outputs.append({'name':name,'pixels':pixels,'png_bytes':(ROOT/'figures'/f'{name}.png').stat().st_size,'description':description})
    plt.close(fig)
for name,title,func,description in entries:
    fig,ax=plt.subplots(figsize=(12.8,7.2));fig.subplots_adjust(left=.20 if func in [sim_violin,dist_box,dist_stack] else .12,right=.95,bottom=.16,top=.78)
    fig.suptitle(title,x=.07,y=.96,ha='left',fontsize=25)
    fig.text(.07,.875,'FM · 9,000개 평가 질의 · Rank-1',fontsize=15,color='#727A80')
    func(ax);save(fig,name,description)
with plt.rc_context({'axes.labelsize':15,'xtick.labelsize':13,'ytick.labelsize':13,'legend.fontsize':13}):
    fig,axes=plt.subplots(2,2,figsize=(16,9));fig.subplots_adjust(left=.08,right=.97,bottom=.09,top=.83,wspace=.39,hspace=.65)
    fig.suptitle('Standard vs Non-local: 가까운 후보를 제외하면 무엇이 달라지는가?',x=.055,y=.97,ha='left',fontsize=26)
    fig.text(.055,.91,'FM · 동일한 9,000개 평가 질의 · Non-local: 중심거리 2 km 미만 후보 제외',fontsize=16,color='#727A80')
    for ax,func,title in zip(axes.flat,[sim_ecdf,delta_hist,dist_ecdf,dist_stack],['(a) Rank-1 유사도 분포','(b) 동일 질의의 유사도 감소','(c) Rank-1 거리 분포','(d) 거리 구간별 재분배']):
        func(ax);ax.set_title(title,loc='left',pad=20,fontsize=18)
        for txt in ax.texts:txt.set_fontsize(11)
        if ax.get_legend():
            for txt in ax.get_legend().get_texts():txt.set_fontsize(10)
    axes[1,1].get_legend().set_bbox_to_anchor((.5,1.05))
    save(fig,'retrieval_behavior_multipanel','유사도 ECDF, 동일 query 감소량, 거리 ECDF, 거리 구간 비율을 한 장에 통합했다. 전체 비교를 소개하거나 개별 그림 뒤에 요약하기 좋다. 상세 설명에는 개별 그림을 권장한다.')
assert all(sha(p)==h for p,h in snapshot.items())
validation={'created_kst':datetime.now(ZoneInfo('Asia/Seoul')).isoformat(),'git_commit':subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip(),'input_paths_and_sha256':snapshot,'query_count':9000,'master_rows':18000,'accepted_band_rank1_parity_rows':18000,'thesis_rounding_checks':len(comparisons),'checks':'PASS: input checksum, coverage, finite values, ID pairing, stored-band exact parity, transition parity, Non-local threshold, delta nonnegative, distance mass, thesis rounding, text canvas bounds, input preservation','stats':stats,'font':'Noto Sans CJK KR Regular (existing TTC face 1; temporary extraction, no font installation)','colors':{'standard':COLORS[0],'nonlocal':COLORS[1]},'figures':outputs,'retrieval_recomputed':False}
(ROOT/'data_check/validation.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2))
# Review sheet, generated only from final PNGs.
thumbs=[]
for entry in outputs:
    im=Image.open(ROOT/'figures'/f"{entry['name']}.png").convert('RGB');im.thumbnail((960,540));tile=Image.new('RGB',(980,580),'white');tile.paste(im,((980-im.width)//2,25));ImageDraw.Draw(tile).text((12,555),entry['name'],font=ImageFont.truetype(FONT,18),fill='black');thumbs.append(tile)
sheet=Image.new('RGB',(1960,580*5),'#DFE3E6')
for i,im in enumerate(thumbs):sheet.paste(im,((i%2)*980,(i//2)*580))
sheet.save(ROOT/'data_check/figure_contact_sheet.png')
print(json.dumps({'outputs':len(outputs),'stats':stats,'checks':'PASS'},ensure_ascii=False,indent=2))
