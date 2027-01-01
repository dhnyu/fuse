"""Cross-check the full transferred GIS, local edges, source identities and tie caches."""
import os
from pathlib import Path
import pickle

if os.environ.get("FUSE_DEVICE")!="cpu" or os.uname().nodename.split(".")[0]=="songlab":
    raise SystemExit("Submit on the Worker")
import numpy as np
import pandas as pd
import shapely as sh
import torch
from boundary import alternate
from data import root,w
from inputs import array,edge
from isolated import ties,verify
from links import base,frame,offset
from taxonomy import paths
from tie_bank import graph,file

out=Path(os.environ["FUSE_RESULT"])
labels=np.array(["".join("/"+code+" "+name for code,name in path) for path in paths],object)


def sources(split,t):
    src=np.empty(len(t),"i8")
    dictionaries={}
    for k in "BRP":
        if split=="evaluation":
            ids=np.load(w/f"meta/{k}.npy",mmap_mode="r")["source"]
            values=np.load(w/f"meta/{k}_source.npy",mmap_mode="r")
        else:
            table=pd.read_parquet(root/f"{split}_{k}.parquet",columns=["source_entity_id"])
            ids,values=pd.factorize(table.source_entity_id)
            values=np.asarray(values,dtype="S")
        src[array(split,k)]=ids
        dictionaries[k]=values
    return src,dictionaries


def geometry(split,num,obs,i,v,z,dist):
    g=sh.from_wkb(obs.observed_geometry.values)
    assert np.isfinite(sh.get_coordinates(g)).all()
    assert not sh.is_missing(g).any() and not sh.is_empty(g).any(),num
    xy=obs[["observed_center_x_5186","observed_center_y_5186"]].to_numpy(float)
    point=obs.kind.values=="P"
    assert np.array_equal(sh.get_coordinates(g[point]),xy[point]),num
    bounds=sh.bounds(g)
    center=frame.loc[num,["center_x","center_y"]].to_numpy(float)
    outside=np.maximum(0,abs(bounds-np.tile(center,2))-250).max(initial=0.)
    lengths=sh.length(g[obs.kind.values=="R"])
    area=sh.area(g[obs.kind.values=="B"])
    length_err=np.abs(lengths-obs.loc[obs.kind=="R","observed_length_m"].to_numpy(float)).max(initial=0.)
    area_err=np.abs(area-obs.loc[obs.kind=="B","observed_area_m2"].to_numpy(float)).max(initial=0.)
    # The constructor computes each pair with the lower local ID first, then mirrors it.
    d=sh.distance(g[np.minimum(i,v)],g[np.maximum(i,v)])
    assert np.isfinite(d).all()
    return dict(split=split,num=num,objects=len(g),invalid=int((~sh.is_valid(g)).sum()),
        max_spill_m=outside,area_error_m2=area_err,length_error_m=length_err,
        g4=len(i),changed_float32=int((d.astype("f4")!=dist).sum()),
        max_distance_error_m=np.abs(d-dist).max(initial=0.),
        max_sn_distance_m=d[(z&1)>0].max(initial=0.))


def compare(split):
    ptr,t,xy,host=[array(split,k) for k in ["ptr","t","xy","host"]]
    local_src,dictionary=sources(split,t)
    poicode=np.full(len(t),-1,"i2")
    poicode[array(split,"P")]=np.load(Path(os.environ["PH"])/(split+"_rows.npy"))
    edges={g:[array(split,str(g)+k) for k in ("x","y","bit","d","ptr")] for g in [0,4,7,8]}
    count=0
    raw=[]
    for j,(a,b) in enumerate(zip(ptr,ptr[1:])):
        index=offset[split]+j
        obs,stored,_=pickle.loads((base/"input"/str(index)).read_bytes())
        assert len(obs)==b-a and obs.scene_id.eq(frame.scene_id.iloc[index]).all()
        assert np.array_equal(obs.local_entity_id,np.arange(b-a)),index
        assert np.array_equal(obs.kind,np.array(list("BRP"))[t[a:b]])
        assert np.array_equal(obs[["observed_center_x_5186","observed_center_y_5186"]].to_numpy(float),xy[a:b])
        values=obs.source_entity_id.to_numpy(dtype="S")
        for k,letter in enumerate("BRP"):
            select=t[a:b]==k
            assert np.array_equal(values[select],dictionary[letter][local_src[a:b][select]]),(index,letter)
        poi=t[a:b]==2
        assert np.array_equal(obs.path.values[poi],labels[poicode[a:b][poi]]),index
        count+=int(poi.sum())
        local=edge(index)
        assert np.array_equal(local["type"],t[a:b]) and np.array_equal(local["xy"],xy[a:b])
        assert np.array_equal(np.where(local["host"]<0,-1,local["host"].astype("i8")+a),host[a:b])
        for g,(x,y,bits,d,p) in edges.items():
            sl=slice(p[j],p[j+1])
            i,v,z,dist=local[g]
            assert np.array_equal(x[sl]-a,i) and np.array_equal(y[sl]-a,v),(index,g)
            assert np.array_equal(bits[sl],z) and np.array_equal(d[sl],dist),(index,g)
            if g==4:
                raw.append(geometry(split,index,obs,i,v,z,dist))
            if g==0:
                assert np.array_equal(stored.source_local_entity_id,i)
                assert np.array_equal(stored.destination_local_entity_id,v)
                assert np.array_equal(stored.relation_mask,z)
        if j%1000==0:
            print(split,j,"OK")
    geo=pd.DataFrame(raw)
    geo.to_csv(out/f"geometry_{split}.csv",index=False)
    assert geo.g4.sum()==len(edges[4][0]) and geo.objects.sum()==len(t)
    print(split,"WKB validation",geo[["invalid","changed_float32"]].sum().to_dict(),flush=True)
    return dict(split=split,scenes=len(ptr)-1,entities=len(t),poi_paths=count,
                **{f"G{k}":len(v[0]) for k,v in edges.items()})


def tie_cache(split):
    ptr=array(split,"ptr")
    stab=pd.read_csv(base/"stability.csv")
    samples={"training":[0,1,1127],"validation":[0,13],"evaluation":[0,1127]}[split]
    for mode in ties:
        x,y,bit,d=graph(split,mode)
        tab=pd.read_csv(file(split,mode))
        assert len(tab)==len(ptr)-1 and len(x)==len(y)==len(bit)==len(d)==tab.edges.sum()
        assert len(x)==stab[(stab.split==split)&(stab.tie==mode)].edges.sum()
        assert np.array_equal(np.diff(x.searchsorted(ptr.astype(x.dtype))),tab.edges)
        for start in range(0,len(x),2000000):
            sl=slice(start,start+2000000)
            i,j=x[sl],y[sl]
            assert min(i.min(),j.min())>=0 and max(i.max(),j.max())<ptr[-1]
            assert ((i[1:]>i[:-1])|((i[1:]==i[:-1])&(j[1:]>j[:-1]))).all(),(split,mode,start)
            if start:
                assert (x[start-1],y[start-1])<(i[0],j[0])
            assert (i!=j).all() and (bit[sl]>0).all() and (bit[sl]<32).all()
            assert (d[sl]>=0).all() and np.isfinite(d[sl]).all()
            assert np.array_equal(ptr.searchsorted(x[sl],"right"),ptr.searchsorted(y[sl],"right"))
        for j in samples:
            a,b=ptr[j:j+2]
            sl=slice(*x.searchsorted(np.array([a,b],x.dtype)))
            actual=(x[sl]-a,y[sl]-a,bit[sl],d[sl])
            for left,right in zip(actual,alternate(offset[split]+j,mode),strict=True):
                assert np.array_equal(left,right),(split,mode,j)
        print(split,mode,len(x),"OK")
        yield dict(split=split,mode=mode,edges=len(x),logical_bytes=13*len(x),tested_scenes=len(samples))


def main():
    torch.set_num_threads(1)
    obs=out/"observations.csv"
    if not obs.exists():
        rows=[compare(s) for s in offset]
        assert sum(row["entities"] for row in rows)==12115082
        pd.DataFrame(rows).to_csv(obs,index=False)
    geo=pd.concat([pd.read_csv(out/f"geometry_{s}.csv") for s in offset])
    assert geo.num.tolist()==list(range(len(frame)))
    counts=["num","objects","invalid","g4","changed_float32"]
    summary=geo.groupby("split",sort=False).agg({col:("count" if col=="num" else "sum" if col in counts
                                            else "max") for col in geo if col!="split"})
    summary.rename(columns={"num":"scenes"}).to_csv(out/"geometry_summary.csv")
    assert (geo.max_sn_distance_m<=50).all()
    assert (geo.changed_float32==0).all(),geo[geo.changed_float32>0].head()
    rows=[row for s in offset for row in tie_cache(s)]
    pd.DataFrame(rows).to_csv(out/"tie_cache.csv",index=False)
    verify()
    print("PASS full observed GIS and tie diagnostics")


if __name__=="__main__":
    main()
