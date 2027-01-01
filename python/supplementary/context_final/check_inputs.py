"""Migration B-5. Compare the transported banks with their independent inputs."""
import json
import os
from pathlib import Path

if os.getenv("FUSE_DEVICE") != "cpu" or os.uname().nodename.split(".")[0] == "songlab":
    raise SystemExit("Use scripts/remote/run_worker.sh RUN_ID cpu on the Worker")

import numpy as np
import pandas as pd
import torch

from batches import widths
from data import ip, raw, root, w
from dimensions import fixed_data
from fixed import POIInputs
from graph import rank, settings
from independent import load_entity_encoder, root as cf
from inputs import array, seed
from links import frame, offset, scene
from panel import cfg, indices

out = Path(os.environ["FUSE_RESULT"])
counts = {
    "training": (2421, 738115, 78457, 1573538),
    "validation": (1000, 300190, 31843, 625900),
    "evaluation": (9000, 2716363, 287604, 5763072),
}
# Global scene numbers, including evaluation row 1127, fixed before transfer.
checks = [0, 1, 1127, 2421, 2434, 3421, 4548]


def equal(a, b):
    np.testing.assert_array_equal(a, b)


def source_panel(split, k, n, rng, train):
    if split == "evaluation":
        codes = np.load(w / f"meta/{k}.npy", mmap_mode="r")["source"]
        unique = np.load(w / f"meta/{k}_source.npy", mmap_mode="r")
        assert codes.min() >= 0 and codes.max() < len(unique)
        assert len(np.unique(unique)) == len(unique)
        novel = ~np.isin(unique, train[k])
        equal(novel[codes], np.load(root / f"{split}_{k}_new.npy"))
    else:
        ids = pd.read_parquet(root / f"{split}_{k}.parquet", columns=["source_entity_id"])
        codes, unique = pd.factorize(ids.source_entity_id)
        unique = unique.to_numpy(dtype="S") if hasattr(unique, "to_numpy") else np.asarray(unique, dtype="S")
        if split == "training":
            train[k] = unique
    assert len(codes) == n and codes.min() >= 0 and (unique != b"").all()
    order = rng.permutation(n)
    u = order[np.unique(codes[order], return_index=True)[1]]
    rng.shuffle(u)
    ix = u[:cfg["probe_train" if split == "training" else "probe_" + split]]
    with indices(split, k) as record:
        assert int(record["n"]) == len(ix)
        if split == "evaluation":
            proposed = np.r_[u[:cfg["gallery"]], u[novel[codes[u]]]]
            ix = proposed[np.sort(np.unique(proposed, return_index=True)[1])]
        equal(ix, record["ix"])
    assert len(np.unique(codes[ix])) == len(ix)
    return codes, unique, len(ix)


def graph(split, g, ptr, typ, xy):
    x, y, bit, distance, ep = [array(split, str(g) + a) for a in ("x", "y", "bit", "d", "ptr")]
    assert len(x) == len(y) == len(bit) == len(distance) == ep[-1]
    assert len(ep) == len(ptr) and not ep[0] and np.all(np.diff(ep) >= 0)
    if split == "training" and g == 4:
        assert len(x) == 19274904
        graphs = pd.read_csv(Path(os.environ["REL"]) / "graphs.csv")
        equal(graphs.loc[graphs.graph == g, "edges"], np.diff(ep))
    peak = zeros = arrows = 0
    for a, b, start, stop in zip(ptr, ptr[1:], ep, ep[1:]):
        i, j, flags, d = [z[start:stop] for z in (x, y, bit, distance)]
        if not len(i):
            continue
        assert min(i.min(), j.min()) >= a and max(i.max(), j.max()) < b
        assert np.all((i[1:] > i[:-1]) | ((i[1:] == i[:-1]) & (j[1:] > j[:-1])))
        assert np.all(i != j) and (flags > 0).all() and (flags < 32).all()
        assert np.isfinite(d).all() and (d >= 0).all()
        sn = (flags & 1) != 0
        assert (d[sn] <= 50).all()
        assert np.bincount(i[sn] - a, minlength=b-a).max() <= 8
        if g == 7:
            for t, limit in enumerate((3, 2, 3)):
                assert np.bincount(i[sn & (typ[j] == t)] - a, minlength=b-a).max() <= limit
        for flag, src, dst in ((2,0,2), (4,2,0), (16,1,1)):
            q = (flags & flag) > 0
            assert (typ[i[q]] == src).all() and (typ[j[q]] == dst).all()
        q = (flags & 8) > 0
        assert (typ[i[q]] != 2).all() and (typ[j[q]] != 2).all()
        peak = max(peak, int(np.bincount(i-a).max()))
        arrows += int(sn.sum())
        zeros += int((d == 0).sum())
    return dict(split=split, graph=g, edges=len(x), sn=arrows, zero=zeros, max_degree=peak)


def geometry_sample(split, idx, ptr, source):
    num = offset[split] + idx
    s = scene(num)
    a, b = ptr[idx:idx+2]
    assert b - a == s.n
    s.verify()
    equal(s.xy, array(split, "xy")[a:b])
    equal(np.array([0,2,1])[s.t], array(split, "t")[a:b])
    equal(source[num], s.a.source_entity_id.to_numpy(dtype="S"))
    matrix = s.graph(*settings[4])
    x, y = matrix.nonzero()
    start, end = array(split, "4ptr")[idx:idx+2]
    for key, expected in zip(("4x","4y","4bit"), (x+a, y+a, matrix.data)):
        equal(array(split, key)[start:end], expected)
    # Use the same rounding as the original candidate ranking, then compare stored distances.
    code = s.i.astype("i8") * s.n + s.j
    order = code.argsort()
    keys = x.astype("i8") * s.n + y
    pos = order[np.searchsorted(code[order], keys)]
    equal(code[pos], keys)
    equal(s.d[pos].astype("f4"), array(split, "4d")[start:end])
    equal(s.xy[y] - s.xy[x], array(split, "xy")[y+a] - array(split, "xy")[x+a])
    dist = np.rint(s.d / 1e-9)
    cutoff = np.full(s.n, -1.)
    eight = (s.rank == 8) & (s.d <= 50)
    cutoff[s.i[eight]] = dist[eight]
    tied = (s.rank == 9) & (s.d <= 50) & (dist == cutoff[s.i])
    use = np.isin(s.i, s.i[tied]) & (dist == cutoff[s.i]) & (s.d <= 50)
    u = s.i[use]
    with np.load(Path(os.environ["CX"]) / "ties" / f"{num}.npz") as ref:
        equal(u, ref["i"])
        equal(s.j[use], ref["j"])
        equal(s.d[use].astype("f4"), ref["d"])
        equal(8 - s.rank[use] + rank(u, s.n), ref["slots"])
    return dict(num=num, split=split, index=idx, scene_id=frame.scene_id[num],
                objects=s.n, edges=len(x), boundary_tie_rows=len(u))


@torch.inference_mode()
def run():
    torch.set_num_threads(2)
    expected = pd.read_csv(ip / "index.csv")
    # vectors.py serialized the split-ordered DataFrame before links.py read it again.
    # Compare that exact text. Two successive pandas parses can differ by one last digit.
    expected = pd.concat([expected[expected.part==s] for s in counts],ignore_index=True)
    assert expected.to_csv(index=False)==(Path(os.environ["CX"])/"scenes.csv").read_text()
    print("Exact source CSV replay; second-parse coordinate difference (m)",
          (expected[["center_x","center_y"]]-frame[["center_x","center_y"]]).abs().max().to_dict())
    assert frame.scene_id.is_unique and (frame.epsg == 5186).all()
    assert (frame.width_m == 500).all() and (frame.height_m == 500).all()
    equal(frame.loc[frame.part=="evaluation","scene_id"], pd.read_csv(w/"scenes.csv").scene_id)
    rng = np.random.default_rng(cfg["probe_seed"])
    entity = {e: load_entity_encoder(cf / "E8-96" / (e + ".pt")) for e in ("e0","e60","encoder")}
    for key, value in entity["encoder"].state_dict().items():
        assert torch.equal(value, entity["e60"].state_dict()[key])
    poi = POIInputs(5)
    assert entity["e60"].cfg["cap"] == 5
    assert list(poi.unk) == widths[2]
    info, graphs, sample, poi_counts = [], [], [], []
    train = {}
    for split, (n, *sizes) in counts.items():
        print(split, sizes)
        equal(np.flatnonzero((frame.part == split).to_numpy()), offset[split] + np.arange(n))
        ptr, t, xy, y = [array(split, k) for k in ("ptr","t","xy","y")]
        assert len(ptr)==n+1 and ptr[0]==0 and ptr[-1]==sum(sizes) and (np.diff(ptr)>=0).all()
        assert len(t)==len(xy)==len(y)==ptr[-1]
        assert xy.shape[1]==2 and np.isfinite(xy).all() and y.shape[1]==5
        source = {j: np.empty(ptr[j-offset[split]+1]-ptr[j-offset[split]],dtype="S200")
                  for j in checks if offset[split] <= j < offset[split] + n}
        seen = np.zeros(len(t),bool)
        for ix, k in enumerate("BRP"):
            raw_values = raw(split, k)
            rows = array(split, k)
            assert len(rows)==sizes[ix] and not seen[rows].any() and (t[rows]==ix).all()
            assert len(np.unique(rows)) == len(rows)
            seen[rows] = True
            sc, local = [raw_values[j].numpy() for j in ("scene","local")]
            assert (sc>=0).all() and (sc<n).all() and (local>=0).all() and (local<np.diff(ptr)[sc]).all()
            equal(ptr[sc] + local, rows)
            codes, unique, panel = source_panel(split,k,len(rows),rng,train)
            for j, ids in source.items():
                which = sc == j-offset[split]
                ids[local[which]] = unique[codes[which]]
            row = dict(split=split, kind=k, observations=len(rows), sources=len(unique), panel=panel)
            fixed = np.linspace(0,len(rows)-1,1500).astype(int)
            for e, key in (("e0","h0"),("e60","h")):
                enc = entity[e]
                batch = fixed_data(k,split,fixed,enc.cfg,raw_values)
                h = enc(k,batch)
                h0 = torch.from_numpy(array(split,key)[rows[fixed]])
                assert h.shape==h0.shape==(1500,96)
                torch.testing.assert_close(h,h0,atol=1e-5,rtol=1e-5)
                row[e+"_max_error"] = (h-h0).abs().max().item()
            for start in range(0,len(rows),131072):
                sl = slice(start,start+131072)
                dst = rows[sl]
                if k == "P":
                    r = poi.batch(split,sl)
                    valid = r["valid"]
                    depth = r["source_depth"]
                    equal(valid, np.arange(5)[None,:] < depth[:,None])
                    assert not np.any(r["terminal"] & valid)
                    unk = valid & ~r["supervise"]
                    assert np.all(~unk | (r["lookup"]==poi.unk))
                    cat = np.where(r["supervise"], r["lookup"], -1)
                    poi_counts.append(dict(split=split, unknown=int(unk.sum()),
                                           terminal=int(r["terminal"].sum()),
                                           missing=int((~valid & ~r["terminal"]).sum()),
                                           **{f"depth{d}":int((depth==d).sum()) for d in range(7)}))
                else:
                    cat = raw_values["cat"][sl].numpy()
                    cat = np.where(cat<np.array(widths[ix][:cat.shape[1]]),cat,-1)
                    if k=="R":
                        num=raw_values["num"][sl].numpy()
                        equal(array(split,"lane")[dst],np.where(num[:,1]==0,num[:,0],np.nan))
                equal(y[dst,:cat.shape[1]],cat)
                assert (y[dst,cat.shape[1]:]==-1).all()
                for name in ("h0","h"):
                    h = array(split,name)[dst]
                    assert np.isfinite(h).all() and (k!="P" or not h[:,:64].any())
            info.append(row)
            print(row)
            del raw_values, codes, unique
        assert seen.all()
        positions = [np.flatnonzero(t == j) for j in range(3)]
        for ep in range(61 if split=="training" else 1):
            gen = np.random.default_rng(seed + ep + offset[split]*100)
            fresh = np.zeros(len(t),bool)
            for loc in positions:
                fresh[gen.choice(loc,round(0.2*len(loc)),replace=False)] = True
            equal(np.packbits(fresh),array(split,f"mask{ep}"))
        for g in ([4,7] if split=="validation" else [4]):
            graphs.append(graph(split,g,ptr,t,xy))
            print(graphs[-1])
        for j in source:
            sample.append(geometry_sample(split,j-offset[split],ptr,source))
            print(sample[-1])
    for key,records in (("inputs",info),("edges",graphs),("gis_sample",sample)):
        pd.DataFrame(records).to_csv(out/(key+".csv"),index=False)
    pd.DataFrame(poi_counts).groupby("split").sum().to_csv(out/"poi.csv")
    print("PASS B-5 data and Stage 1")

if __name__=="__main__":
    run()
