#!/usr/bin/env python3
import sys,os,argparse
from pathlib import Path
sys.dont_write_bytecode=True
for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[k]='1'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
p=argparse.ArgumentParser();p.add_argument('stage',choices=['prepare','smoke','train','infer','analyze','report']);p.add_argument('--model');a=p.parse_args()
from ablation10_pipeline import prepare,launch,infer
if a.stage=='prepare':result=prepare()
elif a.stage in ('smoke','train'):result=launch(a.stage,a.model)
elif a.stage=='infer':result=infer(a.model)
else:
 from ablation10_analysis import analyze,report

 result={'analyze':analyze,'report':report}[a.stage]()
print(result)
