"""Build Stage 1.1 POI inputs in the exact Stage 1 row spaces."""

import io
import json
import sys
import tarfile
from pathlib import Path

import ablation5_runtime as rt
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from data import frame, raw, root, w
from model_data import _poi_category_key
from taxonomy import base, depth, fields, levels, paths, tokens, validate

splits = ["training", "validation", "evaluation"]


def legacy():
    vocab = json.loads((root / "preprocessing.json").read_text())["vocab"]
    fm = []
    state = []
    for i, p in enumerate(paths):
        row = {name: col[i] for name, col in fields.items()}
        old = []
        restored = []
        for j in levels:
            v = vocab[f"CLASS_L{j}"]
            k = _poi_category_key(row, j, vocab)
            old.append(v["mapping"][k] if k else v["missing"])
            restored.append(
                v["mapping"]["/".join(c for c, _ in p[:j])] if j <= len(p) else v["missing"]
            )
        fm.append(old)
        state.append(restored)
    missing = np.array([vocab[f"CLASS_L{j}"]["missing"] for j in levels])
    return np.array(fm), np.array(state), missing


def p3(test):
    p = Path(rt.parameters("FM")[1]["p3"])
    index = pd.read_parquet(next(p.glob("index/*/scene_to_shard.parquet")))
    ids = pd.Index(np.concatenate([frame(s).scene_id.values for s in splits]))
    assert ids.is_unique and set(ids) == set(index.scene_id)
    parts = []
    for j, r in enumerate(index.drop_duplicates("branch_id").itertuples()):
        f = p / "shards" / r.branch_id / r.payload_filename
        assert rt.sha(f) == r.payload_sha256
        with tarfile.open(f) as tar:
            cols = ["scene_id", "local_entity_id", "source_entity_id", "POI_CL_DC", *fields]
            t = pq.read_table(
                io.BytesIO(tar.extractfile("vector/poi_observed.parquet").read()), columns=cols
            )
        ix = validate(t)
        sc = ids.get_indexer(t["scene_id"].to_pandas())
        local = t["local_entity_id"].to_numpy()
        assert (sc >= 0).all() and (local >= 0).all() and (local < 100000).all()
        parts.append(
            pd.DataFrame(
                {
                    "key": sc * 100000 + local.astype("int64"),
                    "src": t["source_entity_id"].to_pandas().values.astype("S17"),
                    "row": ix,
                }
            )
        )
        if test:
            break
        if j % 20 == 0:
            print("shard", j)
    return pd.concat(parts, ignore_index=True).set_index("key", verify_integrity=True)


def build(test=False):
    fm, state, missing = legacy()
    tab = p3(test)
    if test:
        print(len(tab), "test ok")
        return
    db = [np.load(p) for p in sorted(base.glob("[A-Z]*.npz"))]
    assert len(db) == 17
    source = pd.Index(np.char.strip(np.concatenate([d["ids"] for d in db])))
    cats = np.concatenate([d["rows"] for d in db])
    print("national", len(source), source.is_unique)
    if not source.is_unique:
        keep = ~source.duplicated(keep=False)
        source = source[keep]
        cats = cats[keep]
    first = 0
    total = 0
    summary = []
    for s in splits:
        a = raw(s, "P")
        loc = (a["scene"].long().numpy() + first) * 100000 + a["local"].long().numpy()
        first += len(frame(s))
        aligned = tab.loc[loc]
        assert aligned.index.is_unique
        x = aligned.row.values
        if s == "evaluation":
            meta = np.load(w / "meta/P.npy", mmap_mode="r")
            src = np.load(w / "meta/P_source.npy")[meta["source"]]
        else:
            src = pd.read_parquet(root / f"{s}_P.parquet").source_entity_id.values.astype("S17")
        assert np.array_equal(src, aligned.src.values)
        u, ii, inverse = np.unique(src, return_index=True, return_inverse=True)
        ix = source.get_indexer(u)
        assert (ix >= 0).all() and np.array_equal(cats[ix][inverse], x)
        assert np.array_equal(a["cat"].numpy(), fm[x])
        total += len(x)
        if s == "training":
            train_rows = np.unique(x)
            dictionary = [
                [p for p in sorted({paths[i][:j] for i in train_rows if depth[i] >= j})] for j in levels
            ]
            (base / "training_vocab.json").write_text(json.dumps(dictionary, ensure_ascii=False))
            lut = tokens(dictionary)
        out = lut[x]
        assert np.array_equal((out != -1).sum(1), depth[x])
        np.save(base / f"{s}_tokens.npy", out)
        np.save(base / f"{s}_rows.npy", x)
        np.save(base / f"{s}_source.npy", inverse.astype("int32"))
        pd.DataFrame({"source": u, "official_row": x[ii], "first": ii}).to_parquet(
            base / f"{s}_unique.parquet", index=False
        )
        for group, y in [("obs", x), ("unique", x[ii])]:
            freq = np.bincount(y, minlength=len(paths))
            used = freq > 0
            old = (fm != missing).sum(1)
            r = {
                "split": s,
                "unit": group,
                "n": len(y),
                "codes": used.sum(),
                "legacy": len(np.unique(fm[used], axis=0)),
                "state": len(np.unique(state[used], axis=0)),
                "corrected": len({paths[i] for i in np.where(used)[0]}),
                "lost": freq[old < depth].sum(),
            }
            for j in levels:
                r[f"valid{j}"] = freq[depth >= j].sum()
                r[f"old{j}"] = freq[old >= j].sum()
                r[f"first{j}"] = freq[(old == j - 1) & (old < depth)].sum()
            print(r)
            summary.append(r)
    assert total == len(tab)
    pd.DataFrame(summary).to_csv(base / "audit.csv", index=False)


if __name__ == "__main__":
    build("test" in sys.argv)
