"""Descriptive ten-model figures; never semantic ground-truth accuracy plots."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from ablation10_runtime import sha,save_json,stamp
from ablation10_models import NAMES,LABELS

def figures(root):
 root=Path(root);out=root/'figures';out.mkdir(exist_ok=True);files=[]
 for mode in ('standard','nonlocal'):
  for k in (1,5,10):
   frame=pd.read_csv(root/'analysis'/f'{mode}_agreement_top{k}_display.csv',index_col=0)
   fig,ax=plt.subplots(figsize=(11,9),layout='constrained');im=ax.imshow(frame.to_numpy(),vmin=0,vmax=1,cmap='Blues')
   ax.set_xticks(range(10),frame.columns,rotation=50,ha='right',fontsize=8);ax.set_yticks(range(10),frame.index,fontsize=8)
   for i in range(10):
    for j in range(10):ax.text(j,i,f'{frame.iloc[i,j]:.2f}',ha='center',va='center',fontsize=8,color='white' if frame.iloc[i,j]>.6 else 'black')
   ax.set_title(f'{mode.title()} — '+('Rank-1 agreement' if k==1 else f'Top-{k} overlap (intersection/{k})'))
   fig.colorbar(im,ax=ax,label='Proportion',shrink=.75)
   for ext in ('png','pdf'):
    p=out/f'{mode}_agreement_top{k}.{ext}';fig.savefig(p,dpi=180,metadata={'CreationDate':None,'ModDate':None} if ext=='pdf' else None);files.append(p)
   plt.close(fig)
 pairs=pd.read_csv(root/'analysis/targeted_comparisons.csv')
 fig,axes=plt.subplots(2,1,figsize=(14,10),layout='constrained',sharey=True)
 for ax,mode in zip(axes,('standard','nonlocal')):
  data=pairs[pairs.setting==mode];x=np.arange(len(data))
  for i,(field,label) in enumerate([('rank1_agreement','Rank-1'),('top5_overlap','Top-5'),('top10_overlap','Top-10')]):ax.bar(x+(i-1)*.25,data[field],width=.24,label=label)
  ax.set_xticks(x,data.contrast.str.replace('_','\n'),fontsize=9);ax.set_ylim(0,1);ax.set_ylabel('Agreement / overlap');ax.set_title(mode.title());ax.legend(ncol=3,loc='upper right')
 for ext in ('png','pdf'):
  p=out/f'targeted_comparisons.{ext}';fig.savefig(p,dpi=180,metadata={'CreationDate':None,'ModDate':None} if ext=='pdf' else None);files.append(p)
 plt.close(fig)
 save_json(out/'manifest.json',dict(status='PASS',time=stamp(),interpretation='Descriptive agreement and overlap; not accuracy or causal effects',models=list(NAMES),display_names=LABELS,source_sha256=sha(__file__),inputs={str(p):sha(p) for p in [root/'analysis'/f'{m}_agreement_top{k}_display.csv' for m in ('standard','nonlocal') for k in (1,5,10)]+[root/'analysis/targeted_comparisons.csv']},files=[dict(path=str(p),sha256=sha(p)) for p in files]),True)
 return str(out/'manifest.json')
