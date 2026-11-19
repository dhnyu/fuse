#!/usr/bin/env python3
import os,sys,argparse
from pathlib import Path
sys.dont_write_bytecode=True
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):os.environ[key]='1'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
from ablation10_runtime import worker
p=argparse.ArgumentParser();p.add_argument('mode',choices=['smoke','train','reuse']);p.add_argument('model');a=p.parse_args();worker(a.model,a.mode)
