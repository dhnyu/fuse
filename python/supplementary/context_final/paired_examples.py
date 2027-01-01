"""Six original POI pairs, including their real per-panel ranks in the existing Inspector."""
import csv
import json
import os
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

if not os.getenv("FUSE_JOB") or os.uname().nodename.split(".")[0]=="songlab":
    raise SystemExit("Run on the Worker")

port=int(os.environ["FUSE_PORT"])
out=Path(os.environ["FUSE_RESULT"])
run="C5-3L_4_3_1_152973715_all"
views=[("entity","best","e","U"), ("init_u","init","c","U"), ("best_u","best","c","U"),
       ("init_loo","init","c","LOO"), ("best_loo","best","c","LOO"), ("combined","best","z","U")]
specs=[[run,ep,view,mode,"global"] for _,ep,view,mode in views]


def fetch(params):
    with urlopen(f"http://127.0.0.1:{port}/context?"+urlencode(params),timeout=300) as response:
        return json.load(response)


def report(case,hits):
    label=case["title"].removesuffix(" 쌍")
    data=fetch(dict(split="evaluation",scene=case["scene"],entity=case["local"],kind="P",
                    second=case["second"],panels=json.dumps(specs),mode="M1",top=10,
                    radius=50,policy="same",exclude="1"))
    assert data["audit"] and data["scene"]==case["scene"] and data["entity"]==case["local"]
    row=dict(label=label,scene=case["scene"],local=case["local"],second=case["second"],
             type_TV=case["value"],candidates=data["n"])
    scores={}
    for (key,_,view,mode),panel in zip(views,data["panels"],strict=True):
        assert panel["condition"]==mode and panel["stage"]==view
        row[key]=panel["cos"]
        other=data["maps"][panel["second"]["map"]]
        assert f"{other['scene']},{other['entity']}"==case["second"]
        scores[key]=set()
        for role,obj in (("A",panel),("B",panel["second"])):
            anchor=data["maps"][obj["map"]]
            assert len(obj["hits"])==min(10,data["n"])
            for i,hit in enumerate(obj["hits"],start=1):
                result=data["maps"][hit[0]]
                assert result["kind"]=="P" and result["source"]!=anchor["source"]
                if role=="A":
                    scores[key].add(result["id"])
                hits.append(dict(label=label,anchor=role,scene=anchor["scene"],local=anchor["entity"],
                                 view=key,rank=i,hit_scene=result["scene"],hit_local=result["entity"],
                                 cos=hit[1],entity_cos=hit[2],context_cos=hit[3],combined_cos=hit[4],
                                 rank_improvement=hit[5]))
    assert abs(row["entity"]-1)<1e-5
    a,b=scores["init_u"],scores["best_u"]
    row["turnover"]=1-len(a&b)/len(a) if a else None
    return row


def write(file,rows):
    with (out/file).open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


hits=[]
cases=[c for c in fetch({"cases":"1"}) if c.get("second")]
assert len(cases)==6
rows=[]
for case in cases:
    rows.append(report(case,hits))
    print(rows[-1],flush=True)
write("pairs.csv",rows)
write("pair_hits.csv",hits)
print("PASS",len(rows),"pairs",len(hits),"ranked hits")
