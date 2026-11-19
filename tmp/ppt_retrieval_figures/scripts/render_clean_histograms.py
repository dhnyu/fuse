"""Display-only histograms of saved Rank-1 results; no retrieval recomputation.
Thesis reference: results/03-spatial-scene-retrieval.typ, Overall Retrieval Behavior.
"""
from pathlib import Path
import json,hashlib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter,ScalarFormatter
from PIL import Image
ROOT=Path(__file__).resolve().parents[1]
SOURCE=Path('/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/fm_retrieval_behavior/20260924_0352_full/master_query_table.parquet')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
before=sha(SOURCE)
prior=json.loads((ROOT/'data_check/validation.json').read_text())
assert before==prior['input_paths_and_sha256'][str(SOURCE)]
df=pd.read_parquet(SOURCE)
rows=[df[df['mode']==mode].sort_values('query_scene_id') for mode in ['standard','nonlocal']]
assert all(len(r)==9000 for r in rows)
assert rows[0].query_scene_id.tolist()==rows[1].query_scene_id.tolist()
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':17,'axes.labelsize':21,'xtick.labelsize':17,'ytick.labelsize':17,'legend.fontsize':19,'axes.spines.top':False,'axes.spines.right':False,'axes.edgecolor':'#8B9397','axes.labelcolor':'#283239','text.color':'#283239','svg.fonttype':'path','pdf.fonttype':42})
colors=['#26834A','#BF3D3D']; labels=['Standard','Non-local']
sim=[r.rank1_similarity.to_numpy() for r in rows]
dist=[r.rank1_distance_km.to_numpy() for r in rows]
max_dist=np.ceil(max(x.max() for x in dist)/5)*5
specs=[('similarity_hist_clean_en',sim,np.linspace(.45,1.000001,34),'Cosine similarity',False),('distance_hist_clean_en',dist,np.linspace(0,max_dist,34),'Query–candidate center distance (km)',False),('distance_hist_log_clean_en',dist,np.geomspace(.001,max_dist,34),'Query–candidate center distance (km, log scale)',True)]
results=[]
for name,arrays,bins,xlabel,log in specs:
    fig,ax=plt.subplots(figsize=(12.8,7.2));fig.subplots_adjust(left=.12,right=.97,bottom=.17,top=.95)
    counts=[]
    for values,color,label in zip(arrays,colors,labels):
        c,_=np.histogram(values,bins);assert c.sum()==9000;counts.append(c.tolist())
        ax.hist(values,bins=bins,weights=np.ones(len(values))/len(values),histtype='stepfilled',alpha=.27,color=color,label=label,edgecolor=color,lw=1.8)
    ax.set(xlabel=xlabel,ylabel='Proportion of queries',xlim=(bins[0],bins[-1]))
    if log:
        ax.set_xscale('log');ax.set_xticks([.001,.01,.1,1,10,50],['0.001','0.01','0.1','1','10','50'])
    ax.yaxis.set_major_formatter(PercentFormatter(1));ax.grid(axis='y',color='#E3E7E9',lw=.7);ax.set_axisbelow(True)
    ax.legend(frameon=False,loc='upper right' if arrays is dist and not log else 'upper left')
    for ext in ['png','svg','pdf']:
        path=ROOT/'figures'/f'{name}.{ext}';assert not path.exists();fig.savefig(path,dpi=300,facecolor='white')
    plt.close(fig)
    with Image.open(ROOT/'figures'/f'{name}.png') as im:assert im.size==(3840,2160)
    results.append({'name':name,'bin_edges':bins.tolist(),'counts':counts,'pixels':[3840,2160],'log_scale':log})
assert sha(SOURCE)==before
(ROOT/'data_check/clean_histograms_validation.json').write_text(json.dumps({'input':str(SOURCE),'sha256':before,'queries_per_mode':9000,'original_unchanged':True,'histogram_mass_pass':True,'font':'DejaVu Sans','outputs':results},indent=2))
print('PASS: 3 histograms, English labels only, no titles or annotations; 3840 x 2160; PNG/SVG/PDF.')
