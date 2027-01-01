"""Verify only the legacy evaluation assets. No Stage 2 embeddings participate."""
import os
import json
from pathlib import Path

if os.environ.get("FUSE_DEVICE")!="cpu" or os.uname().nodename.split(".")[0]=="songlab":
    raise SystemExit("Use a Worker CPU job")

import pandas as pd
import numpy as np
from fuse_paths import path
from links import frame
from osgeo import gdal

out=Path(os.environ["FUSE_RESULT"])
scenes=frame[frame.part=="evaluation"].reset_index(drop=True)
assert len(scenes)==9000 and scenes.scene_id.is_unique


def q_reference():
    original=pd.read_csv(path("D","experiments/ablation10_20261119/scene_ids.csv"))
    assert np.array_equal(scenes.scene_id,original.scene_id)
    fm=path("D","experiments/post_defense/nnclr/20261231_1737")
    dist=np.load(fm/"paused_cache/evaluation.npy",mmap_mode="r")
    denom=np.load(fm/"evaluation_base.npy")
    assert dist.shape==(22,9000,9000) and dist.dtype==np.float64
    assert denom.shape==(22,9000,2)
    row=np.arange(len(scenes))
    xy=scenes[["center_x","center_y"]].values
    result=[]
    for ep in (0,60):
        with np.load(fm/f"N1/evaluation{ep}.npz") as src:
            names=src["names"]
            ids=src["ids"]
            values=src["q"]
        assert len(np.unique(names))==22 and ids.shape==(2,9000,20)
        assert (ids>=0).all() and (ids<len(scenes)).all() and (ids!=row[None,:,None]).all()
        assert (np.linalg.norm(xy[ids[1]]-xy[:,None],axis=2)>=2000).all()
        for i,key in enumerate(names):
            # cdist returns NaN even on the diagonal for an undefined descriptor.
            diag=dist[i,row,row]
            assert np.array_equal(np.isnan(diag),np.isnan(denom[i,:,0]))
            assert (diag[~np.isnan(diag)]==0).all()
            for j,mode in enumerate(["standard","nonlocal"]):
                # Same stored Top-10 positions, same denominator, no new retrieval.
                top=ids[j,:,:10]
                d=dist[i,row[:,None],top]
                assert np.array_equal(d,dist[i,top,row[:,None]],equal_nan=True)
                den=denom[i,:,j,None]
                ratio=np.divide(d,den,out=np.full_like(d,np.nan),where=den>0).mean(1)
                want=values[j,i]
                np.testing.assert_allclose(ratio,want,rtol=0,atol=0,equal_nan=True)
                result.append(dict(epoch=ep,mode=mode,component=i,descriptor=key,
                                   queries=len(ratio),finite=np.isfinite(ratio).sum(),match=True))
    pd.DataFrame(result).to_csv(out/"reference_order.csv",index=False)
    print("Q reference order",len(result),"groups matched",flush=True)


def downstream():
    folder=path("D","analysis_data/downstream_prediction/20261130_0145_phase2")
    index=pd.read_csv(folder/"manifest/scenes.csv")
    assert len(index)==len(scenes) and set(index.scene_id)==set(scenes.scene_id)
    raw=pd.read_parquet(folder/"phase2a/targets/scene_target.parquet")
    assert not raw.duplicated(["target_id","scene_id"]).any()
    rows=[]
    for target,tab in raw.groupby("target_id"):
        assert set(tab.scene_id)==set(index.scene_id)
        assert np.isfinite(tab.loc[tab.eligible,"value"]).all()
        ref=folder/f"phase2b/folds/{target}.json"
        assert json.loads(ref.read_bytes())
        rows.append(dict(variable=target,records=len(tab),eligible=tab.eligible.sum(),
                         same_order=np.array_equal(index.scene_id,scenes.scene_id)))
    assert len(rows)==11
    for p in sorted((folder/"phase2b/folds").glob("*.parquet")):
        f=pd.read_parquet(p)
        assert len(f)>0
        if "scene_id" in f:
            assert f.scene_id.isin(index.scene_id).all()
    pd.DataFrame(rows).to_csv(out/"downstream_index.csv",index=False)
    print("Downstream",len(rows),"variables and matching IDs",flush=True)


def rasters():
    gdal.UseExceptions()
    rows=[]
    for name in ["lc","dem"]:
        f=gdal.Open(str(path("D","study_data",f"seoul_{name}.tif")),gdal.GA_ReadOnly)
        srs=f.GetSpatialRef()
        assert srs.IsProjected() and srs.GetAuthorityCode(None)=="5186",srs
        tr=f.GetGeoTransform()
        assert f.RasterCount>0 and tr[1]>0 and tr[5]<0
        for i in range(1,f.RasterCount+1):
            b=f.GetRasterBand(i)
            rows.append(dict(raster=name,band=i,width=f.RasterXSize,height=f.RasterYSize,
                epsg=srs.GetAuthorityCode(None),dx=tr[1],dy=tr[5],nodata=b.GetNoDataValue(),
                type=gdal.GetDataTypeName(b.DataType),checksum=b.Checksum()))
    pd.DataFrame(rows).to_csv(out/"raster.csv",index=False)
    print("Raster",rows,flush=True)


if __name__=="__main__":
    q_reference()
    downstream()
    rasters()
