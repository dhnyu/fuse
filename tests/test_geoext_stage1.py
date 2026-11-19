"""Hand-calculated raster/independent graph fixtures; no production data writes."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'python'))
import numpy as np
import pytest
from geoext_raster import lc_neighbor_dissimilarity, dem_scene_mean
from geoext_verify import components
from geoext_io import vocabulary, zarray


def test_arrangements_with_equal_composition():
    halves=np.array([[[1,1],[0,0]],[[0,0],[1,1]]],float)
    checker=np.array([[[1,0],[0,1]],[[0,1],[1,0]]],float)
    np.testing.assert_equal(halves.mean(axis=(1,2)),checker.mean(axis=(1,2)))
    assert lc_neighbor_dissimilarity(halves,np.ones((2,2)))['value']==.5
    assert lc_neighbor_dissimilarity(checker,np.ones((2,2)))['value']==1


def test_uniform_partial_zero_support():
    f=np.array([[[1,0],[1,0]],[[0,1],[0,1]]],float)
    w=np.array([[1,.5],[1,.5]])
    # numerator=1, denominator=.5+.5+1+.5=2.5, hence .4
    assert lc_neighbor_dissimilarity(f,w)['value']==.4
    assert lc_neighbor_dissimilarity(np.ones((1,2,2)),np.ones((2,2)))['value']==0
    assert lc_neighbor_dissimilarity(np.zeros((2,2,2)),np.zeros((2,2)))['value'] is None


def test_fractional_vectors_and_no_wrap():
    f=np.array([[[.75,.25]],[[.25,.75]]])
    assert lc_neighbor_dissimilarity(f,np.ones((1,2)))['value']==.5
    assert lc_neighbor_dissimilarity(f,np.ones((1,2)))['total_count']==1
    with pytest.raises(AssertionError):lc_neighbor_dissimilarity(f*2,np.ones((1,2)))
    with pytest.raises(AssertionError):lc_neighbor_dissimilarity(f,np.array([[1,-1]]))


def test_dem_weights_and_no_support():
    assert dem_scene_mean(np.array([[10,20.]]),np.array([[1,.5]]))==40/3
    assert dem_scene_mean(np.full((17,17),-32767.),np.zeros((17,17))) is None
    assert 500/17==pytest.approx(29.41176470588235)


def test_bfs_degree_and_fragmentation():
    adj,sizes=components(range(6),[(0,1),(1,2),(2,0),(3,4),(4,5),(5,3)])
    assert sorted(sizes)==[3,3] and all(len(x)==2 for x in adj.values())
    adj,sizes=components(range(4),[])
    assert sizes==[1]*4 and sum(len(x) for x in adj.values())==0


def test_official_l3_order():
    keys=vocabulary(3)
    assert len(keys)==len(set(keys))==358
    assert keys[:3]==['A01/A01/A001','A01/A01/A002','A01/A01/A003']


def test_v2_blosc_chunk_transport(tmp_path):
    import json, io, tarfile
    from numcodecs import Blosc
    codec=Blosc(cname='lz4',clevel=5,shuffle=1)
    a=np.arange(12,dtype='float32').reshape(1,3,2,2)
    meta={'zarr_format':2,'shape':[1,3,2,2],'chunks':[1,3,2,2],
          'dtype':'<f4','order':'C','filters':None,'compressor':codec.get_config()}
    p=tmp_path/'fixture.tar'
    with tarfile.open(p,'w') as t:
        for name,data in [('raster/scene_landcover.zarr/class_fraction/.zarray',json.dumps(meta).encode()),
                          ('raster/scene_landcover.zarr/class_fraction/0.0.0.0',codec.encode(a.tobytes()))]:
            info=tarfile.TarInfo(name);info.size=len(data);t.addfile(info,io.BytesIO(data))
    with tarfile.open(p) as t:np.testing.assert_equal(zarray(t,'landcover','class_fraction',0),a[0])
