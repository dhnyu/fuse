"""Resume the audited omissions, using the original readouts and both retrieval graphs."""
from collections import Counter
import fcntl
import filecmp
import json
import os
from pathlib import Path
import sys
import time

if not os.environ.get("FUSE_JOB") or os.uname().nodename.split(".")[0]=="songlab":
    raise SystemExit("Submit with scripts/remote/run_worker.sh")
root=Path(os.environ["FUSE_ROOT"])
status=dict(line.split() for line in (root/"recovery/status.txt").read_text().splitlines())
if status["B-5"]!="PASS":
    raise SystemExit("B-5 has not passed")

import numpy as np
import pandas as pd
import torch

from batches import config
from links import base
from network import depths
from predict import artifacts, panel_file
from runtime import states, positions

out=Path(os.environ["FUSE_RESULT"])
runs=pd.read_csv(base/"runs.csv").set_index("name")
resume=pd.read_csv(base.parent/"cache_move_20270101/recovery/resume.csv",keep_default_na=False).set_index("run")
assert len(runs)==len(resume)==32 and set(runs.index)==set(resume.index)
assert runs.index.is_unique and resume.index.is_unique
assert (resume.origin=="reused").sum()==9
splits=["validation","evaluation"]
kinds=list("BRP")
tasks=["B","R","P","search"]


def expected(name,task):
    missing=resume.loc[name,"missing_or_suspect"].split("; ")
    if task=="search":
        assert ("search absent" in missing)==("search.layers absent" in missing)
        return "search absent" in missing
    return f"probe{task} absent" in missing


def paths(name,task):
    if task=="search":
        return [base/"metrics"/(name+suffix) for suffix in (".search.csv",".search.layers.csv")]
    return [artifacts(name)/(prefix+task+".csv") for prefix in ("probe","params")]


def epochs(name):
    return sorted(set(states(name).values()))


def check_pair(name,task,files):
    frame,aux=[pd.read_csv(p) for p in files]
    layers=max(1,depths[config(name)["arch"]])
    assert len(frame)>0 and len(aux)>0 and frame.name.eq(name).all(), (name,task)
    assert set(frame.ep)==set(aux.ep)==set(epochs(name)), (name,task)
    if task=="search":
        assert aux.name.eq(name).all()
        assert not aux.duplicated(["ep","split","kind","layer"]).any()
        assert not frame.duplicated(["ep","split","kind","stage","policy","top"]).any()
        assert set(aux.kind)==set("ABRP") and set(aux.layer)==set(range(1,layers+1))
        assert len(aux)==len(epochs(name))*layers*2*4
        assert aux["rank"].between(.999,32.001).all() and aux["cos"].between(-1.00001,1.00001).all()
        assert set(frame.top)=={1,5,10,20} and set(frame.split)==set(splits)
        assert set(frame.policy)=={"within","other","same","mixed"} and set(frame.kind)==set(kinds)
        for col in ("typ","sem","size","shape","distance","direction","topology"):
            for prefix in ("","G4_"):
                assert frame.loc[frame.pairs>0,prefix+col].between(-1e-6,1.00001).all(),(name,col)
    else:
        assert frame.kind.eq(task).all()
        assert not frame.duplicated(["ep","stage","method","group"]).any()
        assert not aux.duplicated(["ep","stage","method","key"]).any()
        assert aux.choice.notna().all()
        groups={"validation","all","new","complete"}
        if task!="P":
            groups.add("clipped")
        assert set(frame.group)==groups
        target={"B":"A9_f1","R":"ROAD_RANK_f1","P":"path5_f1"}[task]
        assert frame.loc[frame.group.isin(["validation","all"]),target].between(0,1.00001).all()
    for ep,part in frame.groupby("ep"):
        views={"context","combined"}
        if task=="search":
            views.add("normalized")
            mult=2*3*4*4
        else:
            views.add("masked")
            views.update("layer"+str(j) for j in range(1,layers))
            mult=2*len(groups)
            assert set(part.method)=={"linear","mlp"}
            assert set(aux[aux.ep==ep].stage)==views | ({"entity"} if ep==0 and name.startswith("C0_") else set())
        if ep==0 and name.startswith("C0_"):
            views.add("entity")
        assert set(part.stage)==views and len(part)==mult*len(views),(name,ep,task,set(part.stage),len(part))
    return len(frame),len(aux)


def check_baseline(name):
    hist=pd.read_csv(base/name/"history.csv")
    assert states(name)["best"]==resume.loc[name,"best"]==runs.loc[name,"best"]==hist.val_loss.idxmin()
    assert all((artifacts(name)/(split+".done")).exists() for split in ["training",*splits])
    diff=0.
    for split in splits:
        pred=pd.read_csv(artifacts(name)/(split+"-scores.csv"))
        assert pred.name.eq(name).all() and pred.split.eq(split).all()
        for state,ep in states(name).items():
            group=pred[(pred.state==state)&(pred.group=="all")]
            assert group.ep.eq(ep).all() and group.target.nunique()==len(group)==11
            for row in group.itertuples():
                if row.target=="lanes":
                    assert np.isfinite(row.mae) and np.isfinite(row.r2)
                else:
                    assert 0<=row.acc<=1 and 0<=row.f1<=1 and row.n>0
                    if split=="validation" and row.target!="path":
                        diff=max(diff,abs(row.acc-hist.loc[ep,"val_"+row.target+"_acc"]))
    assert diff<=1.e-4,(name,diff)
    return diff


def inspect(final=False):
    counts=Counter()
    rows=[]
    for name in runs.index:
        diff=check_baseline(name)
        for task in tasks:
            required=expected(name,task)
            if required:
                counts[task]+=1
            files=paths(name,task)
            ready=all(p.is_file() and p.stat().st_size for p in files)
            row=dict(name=name,origin=resume.loc[name,"origin"],task=task,expected_gap=required,
                     ready=ready,max_val_accuracy_diff=diff)
            if ready:
                row["rows"],row["aux_rows"]=check_pair(name,task,files)
            else:
                assert required and not final,(name,task)
                for ep in epochs(name):
                    for split in ["training",*splits]:
                        data=np.load(panel_file(name,ep,split),mmap_mode="r")
                        assert data.shape==(2,max(1,depths[runs.loc[name,"arch"]]),len(positions(split)),32)
                        assert np.isfinite(data).all()
            rows.append(row)
        print(name, "ready", sum(item["ready"] for item in rows[-4:]), "/4")
    assert counts==dict(B=12,R=6,P=2,search=4)
    table=pd.DataFrame(rows)
    table.to_csv(out/("complete.csv" if final else "resume_verified.csv"),index=False)
    print("Audited",counts,"remaining",table.loc[~table.ready,"task"].value_counts().to_dict())


def publish(p,final):
    if final.exists():
        if not filecmp.cmp(p,final,shallow=False):
            raise FileExistsError(f"Preserved distinct result {final}, review staged {p}")
    else:
        os.link(p,final)


def run(name,task):
    files=paths(name,task)
    if all(p.exists() for p in files):
        check_pair(name,task,files)
        return
    assert expected(name,task)
    work=out/(name+"."+task)
    work.mkdir()
    start=time.perf_counter()
    if task=="search":
        import search_context
        search_context.run(name,True,output_dir=work)
    else:
        from readouts import read
        dev="cpu"
        if task=="P":
            assert os.environ["FUSE_DEVICE"]=="gpu"
            torch.cuda.set_per_process_memory_fraction(.65)
            torch.backends.cuda.matmul.allow_tf32=False
            dev=torch.device("cuda",0)
        read(name,task,dev,output_dir=work)
    produced=[work/p.name for p in files]
    rows,aux=check_pair(name,task,produced)
    for p,final in reversed(list(zip(produced,files))):
        publish(p,final)
    record=dict(name=name,task=task,rows=rows,aux=aux,seconds=time.perf_counter()-start)
    with (out/"restored.jsonl").open("a") as f:
        f.write(json.dumps(record)+"\n")
    print("Published",record,flush=True)


def combine():
    from combine import merge
    inspect(final=True)
    dest=out/"tables"
    dest.mkdir()
    merge(dest)
    inventory=[]
    for p in sorted(dest.glob("*_seeds.csv")):
        tab=pd.read_csv(p)
        key=p.name.removesuffix("_seeds.csv")
        raw=pd.read_csv(dest/(key+".csv"))
        assert set(raw.name)==(set(runs.loc[runs.arch.isin(["C4","C5-3L"]) & (runs.level>=2)].index)
                               if key in ["effects","overlap"] else set(runs.index)),key
        assert np.isfinite(raw.select_dtypes("number").fillna(0)).all().all(),key
        wrong=tab.seeds!=np.where(tab.level<2,1,3)
        assert not wrong.any(),(key,tab[wrong].iloc[:4,:10])
        assert int(tab.seeds.sum())==len(raw),key
        if "state" in raw:
            assert raw.groupby("name").state.nunique().eq(3).all()
            for name,x in raw.groupby("name"):
                for state,ep in states(name).items():
                    assert x.loc[x.state==state,"ep"].eq(ep).all()
        if key=="history":
            assert len(raw)==32*61 and raw.val_loss.gt(0).all()
        elif key=="readings":
            assert raw.value.ge(0).all() and raw.loc[raw.metric=="accuracy","value"].le(1).all()
            q=raw[(raw.kind=="A") & (raw.stage=="U")]
            assert q.groupby(["name","state","method","split"]).size().eq(10).all()
            assert len(q)==32*3*2*2*10
        elif key=="effects":
            assert raw.cos.between(-1,1).all() and raw.l2.ge(0).all()
            assert raw.loc[raw["mode"]==raw.reference,"l2"].eq(0).all()
            assert raw.loc[(raw.level==2) & raw["mode"].isin(["X","Y","90","180","random","zeroD"]),"flip"].eq(0).all()
        elif key=="overlap":
            assert raw.overlap.between(0,1).all() and set(raw.top)=={1,5,10,20}
        inventory.append(dict(table=key,runs=raw.name.nunique(),rows=len(raw),
                              groups=len(tab),three_seed_groups=int((tab.seeds==3).sum()),
                              reference_groups=int((tab.seeds==1).sum())))
    assert len(inventory)==10
    pd.DataFrame(inventory).to_csv(out/"table_inventory.csv",index=False)
    tables=json.loads((dest/"dashboard.json").read_text())
    assert len(tables)>=8
    for p in dest.iterdir():
        publish(p,base/p.name)
    print("PASS all 32 runs, dashboard",len(tables))


if __name__=="__main__":
    torch.set_num_threads(1)
    mode,*args = sys.argv[1:]
    lock=(root/"runtime/context-final.lock").open("a")
    operation=fcntl.LOCK_SH if mode in tasks else fcntl.LOCK_EX
    fcntl.flock(lock,operation|fcntl.LOCK_NB)
    if mode=="audit":
        inspect()
    elif mode=="merge":
        combine()
    elif mode in tasks:
        for name in args or list(runs.index):
            if expected(name,mode):
                with (root/"runtime"/f"{name}.{mode}.lock").open("a") as item:
                    fcntl.flock(item,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    run(name,mode)
    else:
        raise SystemExit("Choose audit, B, R, P, search, merge")
