"""Count categories after a depth cap. Prefix support and exact stops are distinct."""

import json

import numpy as np
import pandas as pd
from correct import legacy, splits
from data import frame, raw
from taxonomy import base, book, depth, fields, keys, levels, paths


def label(p):
    return " › ".join(l for _, l in p)


def code(p):
    return "/".join(c for c, _ in p)


def entropy(n):
    x = n[n > 0] / n.sum()
    return -sum(x * np.log2(x))


def main():
    fm, _, missing = legacy()
    old = (fm != missing).sum(1)
    nodes = sorted({p[:j] for p in paths for j in range(1, len(p) + 1)})
    ids = {p: i for i, p in enumerate(nodes)}
    tree = [
        {
            "id": i,
            "parent": ids.get(p[:-1], -1),
            "level": len(p),
            "name": p[-1][1],
            "code": p[-1][0],
            "path": label(p),
            "prefix": code(p),
        }
        for i, p in enumerate(nodes)
    ]
    leaves = np.array([ids[p] for p in paths])
    route = np.array([[ids[p[:j]] for p in paths] for j in levels])
    national = pd.read_csv(base / "national.csv").raw.values
    stats = []
    freq = []
    params = []
    support = {}
    hist = {}
    for s in splits:
        x = np.load(base / f"{s}_rows.npy")
        sc = raw(s, "P")["scene"].numpy().astype(np.int64)
        u = pd.read_parquet(base / f"{s}_unique.parquet").official_row.values
        hist[s] = {
            "obs": np.bincount(x, minlength=len(book)),
            "unique": np.bincount(u, minlength=len(book)),
        }
        pairs = np.unique(sc * len(book) + x)
        scene, row = np.divmod(pairs, len(book))
        support[s] = (scene, row)
        assert scene.max() < len(frame(s))
    out = book.copy()
    out["valid_depth"] = depth
    out["old_depth"] = old
    out["national"] = national
    out["leaf"] = leaves
    for j in levels:
        out[f"state{j}"] = fields[f"CLASS_L{j}_STATE"]
    for s in splits:
        for unit, v in hist[s].items():
            out[s + "_" + unit] = v
        out[s + "_scenes"] = np.bincount(support[s][1], minlength=len(book))
    out.to_csv(base / "classification.csv", index=False, encoding="utf-8-sig")
    last = {}
    dims = [8, 12, 16, 16, 24, 32]
    vs = []
    for j, routej in enumerate(route, 1):

        def count(y, routej=routej):
            return np.bincount(routej, weights=y, minlength=len(nodes)).astype(int)

        tr = count(hist["training"]["unique"])
        nsc = {}
        for s, (scene, row) in support.items():
            nsc[s] = np.bincount(
                np.unique(scene * len(nodes) + routej[row]) % len(nodes), minlength=len(nodes)
            )
        for i in np.unique(routej):
            rec = {
                "cap": j,
                "node": i,
                "level": len(nodes[i]),
                "path": label(nodes[i]),
                "prefix": code(nodes[i]),
                "national": count(national)[i],
            }
            for s in splits:
                rec[s + "_scenes"] = nsc[s][i]
                for unit, h in hist[s].items():
                    rec[s + "_" + unit] = count(h)[i]
            rec["rare"] = 0 < tr[i] < 10
            rec["oov"] = tr[i] == 0 and max(rec["validation_unique"], rec["evaluation_unique"]) > 0
            freq.append(rec)
            if len(nodes[i]) == j:
                tree[i].update({k: v for k, v in rec.items() if k not in ("cap", "node")})
        for s in splits:
            for unit, h in hist[s].items():
                n = count(h)
                seen = n > 0
                rare = (n < 10) & seen
                oov = seen & (tr == 0)
                ent = entropy(n)
                rec = {
                    "cap": j,
                    "split": s,
                    "unit": unit,
                    "total": n.sum(),
                    "classes": seen.sum(),
                    "labels": len({nodes[i][-1][1] for i in np.where(seen)[0]}),
                    "rare": rare.sum(),
                    "rare_ratio": rare.sum() / seen.sum(),
                    "rare_mass": n[rare].sum() / n.sum(),
                    "unseen": oov.sum(),
                    "oov_ratio": oov.sum() / seen.sum(),
                    "oov_mass": n[oov].sum() / n.sum(),
                    "oov_n": n[oov].sum(),
                    "entropy": ent,
                    "delta": ent - last.get((s, unit), 0),
                }
                rec.update({f"d{k}": int(h[np.minimum(depth, j) == k].sum()) for k in levels})
                stats.append(rec)
                last[s, unit] = ent
        vs.append(len({p[:j] for p, n in zip(paths, hist["training"]["obs"]) if n and len(p) >= j}))
        for design, v, d in [("A" if j < 6 else "C", vs, dims[:j]), ("B", [(tr > 0).sum()], [32])]:
            # 32D semantic projection, Stage 1 decoder h=128, missing padded to zero, one UNK lookup per level.
            emb = sum((a + 1) * b for a, b in zip(v, d))
            enc = (sum(d) + 1) * 64 + 65 * 32
            dec = 129 * 64 + 65 * sum(v)
            params.append(
                {
                    "cap": j,
                    "design": design,
                    "level_vocab": vs[-1],
                    "classes": sum(v),
                    "width": sum(d),
                    "lookup": emb,
                    "encoder": enc + emb,
                    "decoder": dec,
                    "enc_mac": sum(d) * 64 + 64 * 32,
                    "dec_mac": 128 * 64 + 64 * sum(v),
                }
            )
    assert all("national" in n for n in tree)
    data = pd.DataFrame(freq)
    data.to_csv(base / "frequency.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(stats).to_csv(base / "depth.csv", index=False)
    pd.DataFrame(params).to_csv(base / "cost.csv", index=False)
    pd.DataFrame(tree).to_csv(base / "nodes.csv", index=False, encoding="utf-8-sig")
    docs = []
    for i, p in enumerate(paths):
        docs.append(
            {
                "ix": i,
                "node": ids[p],
                "key": keys[i],
                "old": label(p[: old[i]]),
                "source": label(p),
                "raw": [f"{book[f'label{j}'][i] or '빈셀'} [{book[f'code{j}'][i]}]" for j in levels],
                "national": int(national[i]),
                "training": int(hist["training"]["unique"][i]),
                "evaluation": int(hist["evaluation"]["unique"][i]),
            }
        )
    (base / "docs.json").write_text(json.dumps(docs, ensure_ascii=False))
    print(len(tree), len(freq))
    print(
        pd.DataFrame(stats).query('split=="training" and unit=="unique"')[
            ["cap", "classes", "labels", "rare", "rare_mass", "entropy", "delta"]
        ]
    )
    print(
        pd.DataFrame(stats).query('split!="training" and unit=="unique"')[
            ["split", "cap", "unseen", "oov_n"]
        ]
    )


if __name__ == "__main__":
    main()
