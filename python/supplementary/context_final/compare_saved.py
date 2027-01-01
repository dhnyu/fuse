"""Compare the migrated HTTP service to the preserved pre-migration query implementation."""
import csv
import json
import os
from pathlib import Path
import sys
from urllib.parse import urlencode
from urllib.request import urlopen

if os.getenv("FUSE_DEVICE")!="cpu" or os.uname().nodename.split(".")[0]=="songlab":
    raise SystemExit("Worker CPU check required")

origin=Path(os.environ["FUSE_ROOT"])/"recovery/original/fuse/python/supplementary"
for part in ("entity_ae","poi_hierarchy","entity_dims","entity_fusion","spatial_relation","context_ae","context_final"):
    sys.path.insert(0,str(origin/part))
import context_view
import links
import network
import numpy as np
import torch
from inputs import array

for module in (context_view,links,network):
    assert Path(module.__file__).is_relative_to(origin),module.__file__
torch.set_num_threads(1)
out=Path(os.environ["FUSE_RESULT"])
endpoint=f"http://127.0.0.1:{int(os.environ['FUSE_PORT'])}/context?"


def dashboard():
    # Compare the served union with both experiments, including the recovered probe tables.
    with urlopen(endpoint+"stats=1",timeout=180) as response:
        live=json.load(response)
    saved=context_view.dashboard()
    prior=Path(os.environ["PRIOR"])
    old={p.parent.name for p in prior.glob("C*all/done")}
    assert set(live["history"])==old|set(saved["history"])
    assert live["summary"]==saved["summary"]
    for title,contents in json.loads((prior/"dashboard.json").read_text()).items():
        assert live["summary"][title]==contents
    with (links.base/"runs.csv").open() as fp:
        rows=list(csv.DictReader(fp))
    assert len(rows)==len(saved["history"])==32
    with (out/"dashboard_check.csv").open("x",newline="") as fp:
        w=csv.writer(fp)
        w.writerow(["condition","epochs","best","curve_best","curve_final","available_runs","tables"])
        for row in rows:
            name=row["name"]
            epochs=live["history"][name]
            assert epochs==saved["history"][name]
            assert [x["epoch"] for x in epochs]==list(range(61))
            best=int(row["best"])
            # The original dashboard serializes numeric values at six decimal places.
            for i,target in ((best,"val"),(60,"final")):
                assert abs(epochs[i]["val_loss"]-float(row[target]))<=0.000000501,(name,i)
            w.writerow([name,len(epochs),best,epochs[best]["val_loss"],epochs[-1]["val_loss"],
                        len(live["history"]),len(live["summary"])])
    print("PASS dashboard",len(live["history"]),"runs,",len(live["summary"]),"tables",flush=True)


dashboard()
split="evaluation"
idx=1127
sid=str(links.frame.scene_id.iloc[links.offset[split]+idx])
name="C5-3L_4_3_1_152973715_all"
a,b=array(split,"ptr")[idx:idx+2]
kind=array(split,"t")[a:b]
records=[]
case_log=[]
for k,letter in enumerate("BRP"):
    local=int(np.flatnonzero(kind==k)[0])
    panels=[[name,"final","e"],[name,"init","c"],[name,"best","c"],[name,"final","z"]]
    for masked in (False, True):
        p=dict(split=split,scene=sid,entity=str(local),kind=letter,mode="M1",
               top="10",radius="50",policy="any",exclude="1",panels=json.dumps(panels))
        if masked:
            p["masked"]="1"
        expected=context_view.query(p)
        url=endpoint+urlencode(p)
        with urlopen(url,timeout=180) as response:
            observed=json.load(response)
        assert expected["q"]==observed["q"]==a+local
        assert expected["full"] and observed["full"] and expected["n"]==observed["n"]
        assert len(expected["panels"])==len(panels)
        for spec,x,y in zip(panels,expected["panels"],observed["panels"],strict=True):
            assert x["epoch"]==y["epoch"] and len(x["hits"])==len(y["hits"])==10
            u=expected["maps"][x["map"]]
            v=observed["maps"][y["map"]]
            assert u["scene_id"]==v["scene_id"]==sid and u["entity"]==v["entity"]==local
            assert u["links"]==v["links"]
            for i,((left,c1),(right,c2)) in enumerate(zip(x["hits"],y["hits"],strict=True),1):
                ref=expected["maps"][left]
                hit=observed["maps"][right]
                assert ref["id"]==hit["id"] and ref["scene_id"]==hit["scene_id"] and ref["entity"]==hit["entity"]
                assert c1==c2,(k,i,c1,c2)
                records.append([sid,local,letter,masked,name,spec[1],spec[2],observed["n"],i,
                                hit["scene_id"],hit["entity"],c1,c2,abs(c1-c2)])
        case_log.append(p)
        print(sid,local,letter,masked,observed["n"],"PASS")
with (out/"fixed_topk.csv").open("w",newline="") as f:
    w=csv.writer(f)
    w.writerow(["scene_id","local_entity_id","type","masked","model","state","view","candidates",
                "rank","hit_scene","hit_local","saved_source_cosine","http_cosine","difference"])
    w.writerows(records)
(out/"fixed_queries.json").write_text(json.dumps(case_log,indent=2))
print("PASS",len(records),"ranks")
