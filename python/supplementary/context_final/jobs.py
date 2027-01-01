import sys,subprocess,json,time
from pathlib import Path
import pandas as pd
from batches import key
from links import base
import os
seeds=[152973715,101,202]
architectures=['C1a','C1b','C3','C4','C5-1L','C5','C5-3L']
def loss(a,l=3):
    return sum(pd.read_csv(base/key(a,4,l,rs=s)/'history.csv').val_loss.min() for s in seeds)/3
def run(gpu,jobs):
    todo=[j for j in jobs if not (base/j/'done').exists()]
    if todo:subprocess.run([sys.executable,str(Path(os.environ['CT'])/'train.py'),str(gpu),*todo],check=True)
if __name__=='__main__':
    for names in (['C4','C5-1L','C1b'], ['C5','C3','C1a']):
        run(0,[key(a,4,rs=s) for a in names for s in seeds])
    light=min(['C3','C4','C5-1L'],key=loss)
    (base/'light.json').write_text(json.dumps(dict(light=light,validation={a:loss(a) for a in architectures})))
    run(0,[key(a,4,2,rs=s) for a in [light,'C5-3L'] for s in seeds])
    (base/'trained').touch()
