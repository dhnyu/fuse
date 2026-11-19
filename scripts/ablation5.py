#!/usr/bin/env python3
import sys,os,argparse
from pathlib import Path
sys.dont_write_bytecode=True
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','smoke','reuse','train','infer','analyze','figures','report']);p.add_argument('--model');a=p.parse_args()
from ablation5_pipeline import prepare,launch,infer
if a.stage=='prepare':result=prepare()
elif a.stage in ('smoke','reuse','train'):result=launch(a.stage,a.model)
elif a.stage=='infer':result=infer(a.model)
else:
 from ablation5_analysis import analyze,report
 from ablation5_figures import figures
 result={'analyze':analyze,'figures':figures,'report':report}[a.stage]()
print(result)
