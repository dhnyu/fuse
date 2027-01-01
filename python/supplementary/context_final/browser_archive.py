"""Compare actual downloads to three CSVs saved in the pre-interruption Inspector."""
import csv
import json
import math
import os
from pathlib import Path
from urllib.parse import urlencode

if os.environ.get("FUSE_DEVICE")!="cpu" or os.uname().nodename.split(".")[0]=="songlab":
    raise SystemExit("Use the Worker CPU")
from playwright.sync_api import sync_playwright
from fuse_paths import browser_target, path

url, folder=browser_target("archive")
log=Path(os.environ["FUSE_RESULT"])
panels=[["E8-48","normalized","202","24"],["E8-96","GS","152973715","best"],
        ["E8-96","GS","152973715","best"]]
cases=[
    ("old1","export.csv",dict(k="B",count=3,models="E3,E4,E5",epoch=15,tab="recon")),
    ("old2","fixed.csv",dict(k="P",count=3,mode="fix",policy="exclude5",seed="101",
                             epoch="best",scale="unit",tab="recon")),
    ("old3","compare.csv",dict(k="R",count=5,mode="auditCustom",tab="search",panels=json.dumps(panels)))
]
keys=["scene","entity","stage","model","epoch","rank","field","value"]


def read(p):
    with p.open(encoding="utf-8-sig",newline="") as f:
        r=csv.reader(f,strict=True)
        assert next(r)==keys
        return list(r)


def check(name,filename,params):
    saved=read(path("CX","regression",name,"proof",filename))
    scene,local,stage=saved[0][:3]
    row=next(x[-1] for x in saved if x[6]=="input.row")
    link=url+"?"+urlencode(dict(params,row=row,stage=stage))
    with page.expect_response("**/api?*") as a:
        page.goto(link)
    assert a.value.ok,a.value.text()[:300]
    page.wait_for_function("document.querySelector('#status').textContent.includes('평가 장면')")
    assert page.input_value("#entity")==local and page.input_value("#scene")==scene
    with page.expect_response("**/api?*") as b:
        page.locator("#finder").evaluate("f=>f.requestSubmit()")
    assert b.value.ok,b.value.text()[:300]
    q=b.value.json()["query"]
    assert q["scene"]==scene and str(q["id"])==local and str(q["row"])==row
    page.wait_for_function("document.querySelector('#status').textContent.includes('평가 장면')")
    with page.expect_download() as download:
        page.click("#csv")
    dest=folder/filename
    download.value.save_as(dest)
    actual=read(dest)
    assert len(saved)==len(actual),(filename,len(saved),len(actual))
    peak=0.
    n=0
    cos_err=[]
    for a,b in zip(saved,actual,strict=True):
        assert a[:-1]==b[:-1],(a,b)
        k,x,y=a[6],a[7],b[7]
        if k=="neighbor.score":
            cos_err.append(abs(float(x)-float(y)))
        if x==y:
            continue
        assert k.split(".")[-1] not in ("id","source","scene","rank","row","change"),(a,b)
        err=abs(float(x)-float(y))
        assert math.isfinite(err) and err<=1e-5+1e-5*abs(float(x)),(a,b)
        peak=max(peak,err)
        n+=1
    print(filename,scene,local,len(saved),len(cos_err),"max diff",peak,flush=True)
    return dict(file=filename,scene_id=scene,local_entity_id=local,stage=stage,fields=len(saved),
                byte_match=dest.read_bytes()==path("CX","regression",name,"proof",filename).read_bytes(),
                different_numbers=n,max_difference=peak,checked_ranks=len(cos_err),
                max_cosine_difference=max(cos_err,default=None))


with sync_playwright() as pw:
    b=pw.chromium.launch()
    page=b.new_page(viewport={"width":1680,"height":1080})
    page.set_default_timeout(120000)
    errors=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    records=[check(*case) for case in cases]
    assert not errors,errors
    assert sum(r["checked_ranks"] for r in records)==15
    b.close()
with (log/"archive_comparison.csv").open("x",newline="") as f:
    w=csv.DictWriter(f,fieldnames=list(records[0]))
    w.writeheader()
    w.writerows(records)
print("PASS pre-migration downloads")
