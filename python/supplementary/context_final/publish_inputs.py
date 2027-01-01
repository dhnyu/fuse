"""Expose the verified frozen encoders and the seven shared inputs with relative links."""
import hashlib
import json
import os
from pathlib import Path
import sys

if not os.environ.get("FUSE_JOB") or os.uname().nodename.split(".")[0]=="songlab":
    sys.exit("Worker job required")
root=Path(os.environ["FUSE_ROOT"])
out=Path(os.environ["FUSE_RESULT"])
data=Path(os.environ["FUSE_DATA_ROOT"])
checkpoints=Path(os.environ["FUSE_CHECKPOINT_ROOT"])
status=dict(s.split() for s in (root/"recovery/status.txt").read_text().splitlines())
assert status["B-7"]=="PASS"
import numpy as np
import pandas as pd
import torch
from osgeo import gdal,osr
from batches import Data,key
from fuse_paths import path
from independent import load_entity_encoder
from inputs import array,bank,seed
from links import base,frame,offset
from runtime import load_model,states
from stage3 import encode_scene,encode_batch,entity_batch,load_encoder
from jobs import seeds

links=[]
exports=[]
verified=[]


def alias(dst,src):
    src=Path(src).resolve(strict=True)
    assert src.is_relative_to(root),src
    dst.parent.mkdir(parents=True,exist_ok=True)
    if not dst.is_symlink():
        dst.symlink_to(os.path.relpath(src,dst.parent))
    assert not dst.readlink().is_absolute() and dst.samefile(src)
    links.append({"access":str(dst.relative_to(root)), "target":str(src.relative_to(root))})


def shared():
    alias(data/"scenes/index.csv",base/"scenes.csv")
    alias(data/"entities/observations",base/"input")
    alias(data/"semantic/config.json",bank("training")/"config.json")
    for name in ["training_vocab.json","official.csv"]:
        alias(data/"semantic/poi"/name,path("PH",name))
    for split in offset:
        b=bank(split)
        for file in ["h","h0","ptr","t","xy","B","R","P"]:
            alias(data/"entities"/split/(file+".npy"),b/(file+".npy"))
        for file in ["y","lane"]:
            alias(data/"semantic"/split/(file+".npy"),b/(file+".npy"))
        alias(data/"semantic/poi"/(split+"_rows.npy"),path("PH",split+"_rows.npy"))
        for k in "BRP":
            if split=="evaluation":
                for file in [k+".npy",k+"_source.npy"]:
                    alias(data/"entities"/split/"source"/file,path("W","meta",file))
                if k!="P":
                    file=k+"_geometry.npy"
                    alias(data/"geometry"/split/file,path("W","raw",file))
                    for field in ["cat","num"]:
                        file=k+"_"+field+".npy"
                        alias(data/"semantic"/split/file,path("W","raw",file))
            else:
                alias(data/"entities"/split/"source"/(k+".parquet"),path("AE",f"{split}_{k}.parquet"))
                if k!="P":
                    alias(data/"geometry"/split/(k+".pt"),path("AE",f"{split}_{k}.pt"))
                    alias(data/"semantic"/split/(k+".pt"),path("AE",f"{split}_{k}.pt"))
            alias(data/"evaluation"/split/(k+"_panel.npz"),path("AE",f"{split}_{k}_panel.npz"))
        for ep in range(61 if split=="training" else 1):
            alias(data/"evaluation"/split/f"mask{ep}.npy",b/f"mask{ep}.npy")
        for g in [0,4,7,8]:
            for field in ("ptr","x","y","bit","d"):
                alias(data/"relations"/f"G{g}"/split/(field+".npy"),b/f"{g}{field}.npy")
        alias(data/"evaluation"/split/"diagnostics.npz",base/(split+".panel.npz"))
    alias(data/"evaluation/FM_Q.csv",path("D","analysis_data/dissertation/sec_4_3/run_4a6bd5d0ecc33/FM_Q.csv"))
    qdir=path("D","experiments/post_defense/nnclr/20261231_1737")
    alias(data/"evaluation/q/scene_ids.csv",path("D","experiments/ablation10_20261119/scene_ids.csv"))
    alias(data/"evaluation/q/distances.npy",qdir/"paused_cache/evaluation.npy")
    alias(data/"evaluation/q/denominators.npy",qdir/"evaluation_base.npy")
    for epoch in [0,60]:
        alias(data/f"evaluation/q/FM_e{epoch}.npz",qdir/f"N1/evaluation{epoch}.npz")
    alias(data/"evaluation/downstream",path("D","analysis_data/downstream_prediction/20261130_0145_phase2"))
    gdal.UseExceptions()
    for k in ("lc","dem"):
        p=data/f"raster/seoul_{k}.tif"
        alias(p,path("D","study_data",p.name))
        dataset=gdal.Open(str(p))
        spatial=osr.SpatialReference()
        spatial.ImportFromEPSG(5186)
        # GeoTIFF columns and rows use easting, northing. EPSG:5186 lists northing first.
        spatial.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        assert spatial.IsSame(dataset.GetSpatialRef()) and dataset.RasterCount>=1
        step=5 if k=="lc" else 30
        assert dataset.GetGeoTransform()[1:3]==(step,0) and dataset.GetGeoTransform()[4:]==(0,-step)
        assert dataset.GetRasterBand(1).ReadAsArray(0,0,8,8).shape==(8,8)
    pd.DataFrame(links).to_csv(out/"data_access.csv",index=False)


def export(src,dst,name,state,stage):
    ck=torch.load(src,weights_only=True,map_location="cpu")
    fields=["encoder","config","epoch"]+ (["meta"] if stage==1 else [])
    clean={k:v for k,v in ck.items() if k in fields}
    dst.parent.mkdir(parents=True,exist_ok=True)
    if not dst.exists():
        if clean.keys()==ck.keys():
            alias(dst,src)
        else:
            pending=dst.with_suffix(".pt.part")
            with pending.open("xb") as f:
                torch.save(clean,f)
            pending.rename(dst)
    saved=torch.load(dst,weights_only=True,map_location="cpu")
    assert saved.keys()==clean.keys() and saved["encoder"].keys()==clean["encoder"].keys()
    assert all(torch.equal(saved["encoder"][k],v) for k,v in clean["encoder"].items())
    assert all("decoder" not in k and "head." not in k for k in saved["encoder"])
    if stage==1:
        assert not load_entity_encoder(dst).training
    exports.append(dict(model=name,state=state,epoch=saved.get("epoch"),
                        checkpoint=str(dst.relative_to(root)),source=str(src.relative_to(root)),
                        sha256=hashlib.sha256(dst.read_bytes()).hexdigest()))


@torch.inference_mode()
def verify(name,tag,dst):
    enc=load_encoder(checkpoint=dst)
    net=load_model(name,tag)
    assert not enc.training and not any(p.requires_grad for p in enc.parameters())
    for split,idx in [("training",0),("validation",13),("evaluation",1127)]:
        d=Data(split,4,"cpu",True,idx,idx+1)
        v=encode_scene(enc,split,idx)
        assert torch.equal(v["entity_embedding"],d.h)
        assert v["ptr"].tolist()==[0,len(d.h)]
        assert v["scene_id"]==frame.scene_id.iloc[offset[split]+idx]
        assert torch.equal(v["representative_point"],d.xy) and torch.equal(v["entity_type"],d.t)
        assert torch.equal(v["local_entity_id"],torch.arange(len(d.h)))
        assert torch.equal(v["geometry_embedding"],d.h[:,:64])
        assert torch.equal(v["semantic_embedding"],d.h[:,64:])
        u=net.encoder(d.h,d.typ,torch.zeros_like(d.t,dtype=torch.bool),d.i,d.j,d.r)[0][-1]
        assert torch.equal(v["context_embedding"],u)
        assert torch.equal(v["contextualized_entity_embedding"],torch.cat([d.h,u],1))
        verified.append(dict(name=name,state=tag,split=split,scene_number=idx,
                             scene_id=v["scene_id"],objects=len(d.h),
                             prefix_equal=torch.equal(v["contextualized_entity_embedding"][:,:96],d.h),
                             context_max_error=float((v["context_embedding"]-u).abs().max()),
                             combined_equal=torch.equal(v["contextualized_entity_embedding"],torch.cat([d.h,u],1)),
                             positions_equal=torch.equal(v["representative_point"],d.xy),
                             ids_equal=torch.equal(v["local_entity_id"],torch.arange(len(d.h)))))
        print(name,tag,split,idx,len(u),"exact")


def publish(arch,level,mode):
    assert mode in ["U","LOO"] and level in [2,3]
    candidate=json.loads((root/"config/validation_choice.json").read_text())
    assert key(arch,4,level,rs=seed)==candidate["name"] and mode==candidate["mode"]
    shared()
    for tag,src in [("init","e0.pt"),("trained","encoder.pt")]:
        export(path("CF","E8-96",src),checkpoints/"stage1/E8-96"/(tag+"_encoder.pt"),"E8-96",tag,1)
    runs=pd.read_csv(base/"runs.csv").set_index("name")
    for rs in seeds:
        name=key(arch,4,level,rs=rs)
        assert name in runs.index
        for tag,ep in states(name).items():
            src=base/name/(tag+"_encoder.pt")
            dst=checkpoints/"stage2"/name/src.name
            export(src,dst,name,tag,2)
            assert exports[-1]["epoch"]==ep
            verify(name,tag,dst)
    selected=key(arch,4,level,rs=seed)
    result=dict(name=selected,graph="G4",radius_m=50,knn=8,relation=level,graph_ties="T0",
                seed=seed,state="best",epoch=states(selected)["best"],mode=mode,
                E8="E8-96 Trained e60 GS",encoder=int(runs.loc[selected,"encoder"]),
                context=int(runs.loc[selected,"context"]),validation=float(runs.loc[selected,"val"]))
    (out/"choice.json").write_text(json.dumps(result,indent=2)+"\n")
    if not (base/"choice.json").exists():
        os.link(out/"choice.json",base/"choice.json")
    assert result==json.loads((base/"choice.json").read_text())
    for state in ("init","best"):
        model=load_encoder(state)
        for s in offset:
            ptr=array(s,"ptr")
            starts=[0]+list(np.flatnonzero(np.diff(ptr)==0)[:1])
            for a in starts:
                limit=min(int(a)+3,len(ptr)-1)
                batch=encode_batch(model,s,int(a),limit,mode)
                h=entity_batch(s,int(a),limit)
                assert np.array_equal(batch["ptr"].numpy(),ptr[a:limit+1]-ptr[a])
                assert torch.equal(h["entity_embedding"],batch["contextualized_entity_embedding"][:,:96])
                assert torch.equal(batch["context_embedding"],batch["contextualized_entity_embedding"][:,96:])
                for j in range(int(a),limit):
                    lo,hi=batch["ptr"][j-a:j-a+2].tolist()
                    single=encode_scene(model,s,j,mode)
                    assert batch["scene_id"][j-a]==single["scene_id"]
                    for field in ("entity_type","local_entity_id","representative_point","entity_embedding"):
                        assert torch.equal(batch[field][lo:hi],single[field])
                    torch.testing.assert_close(batch["context_embedding"][lo:hi],single["context_embedding"],
                                               atol=2e-5,rtol=2e-5)
    assert len(verified)==len(seeds)*3*len(offset)
    pd.DataFrame(verified).to_csv(out/"stage3_replay.csv",index=False)
    pd.DataFrame(exports).to_csv(out/"checkpoints.csv",index=False)
    print("PASS",result,len(links),"links",len(exports),"encoder-only exports")


if __name__=="__main__":
    torch.set_num_threads(1)
    publish(sys.argv[1],int(sys.argv[2]),sys.argv[3])
