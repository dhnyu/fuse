import gzip
import json
import urllib.request as req

import numpy as np
import torch
from audit import sim
from audit import unit as l2
from compare import coords
from learn import seeds
from observations import scene
from scene import U, free
from selection import epochs, vector
from train_gs import jobs
from viewer import arr


def get(path):
    return json.loads(
        gzip.decompress(req.urlopen("http://127.0.0.1:8907/" + path).read())
    )


def verify():
    errors = {}
    for m in ["GS0", "GS1", "GS2", "Null", "Residual", "D", "Dp"]:
        for w in [0, 0.25, 0.5, 0.75, 1]:
            i = 20
            s = 152973715
            r = get(f"weight?m={m}&s={s}&e=best&i={i}&w={w}")
            if m in free:
                g = arr(U / "base/G0-equal.npy")
                h = arr(U / "base" / (m + "_semantic.npy"))
            else:
                d = U / "runs" / f"{m}-{s}"
                g = arr(d / "geometry.npy")
                h = arr(d / f"z{epochs(d)[1]}.npy")
            p = []
            for chunk in np.array_split(np.arange(9000), 30):

                def combine(k):
                    return l2(
                        np.concatenate(
                            [
                                l2(g[k].astype(float)) * np.sqrt(1 - w),
                                l2(h[k].astype(float)) * np.sqrt(w),
                            ],
                            -1,
                        )
                    )

                p.extend(combine(chunk) @ combine(i))
            p = np.asarray(p)
            p[np.linalg.norm(coords - coords[i], axis=1) < 2000] = -np.inf
            q = np.argsort(-p, kind="stable")[:5]
            err = max(abs(p[j] - row[1]) for j, row in zip(q, r["items"]))
            assert err < 1e-5 and list(q) == [t[0] for t in r["items"]], (m, w, err)
            errors[m] = max(errors.get(m, 0), err)
    print("lambda", errors)
    for i in [20, 771, 8811]:
        g, a = scene(i)
        tile = get(f"tile?i={i}")
        for j in range(3):
            assert [k for k, _ in tile[j]] == np.unique(a[j]).tolist()
            if j == 2:
                assert sum(len(v) for _, v in tile[j]) == len(g[j])
    print("categories passed")
    for k, s in jobs + [("Ext", s) for s in seeds]:
        d = U / "runs" / f"{k}-{s}"
        if not (d / "done").exists():
            continue
        q = get(f"track?m={k}&i=20&s={s}")
        assert len(q["rows"]) == 201
        for e in [0, 37, 200, q["best"], q["semantic"]]:
            a = q["rows"][e]["items"]
            z = vector(d, e)
            assert np.array_equal(arr(d / "ids.npy")[e, 20], [r[0] for r in a])
            assert np.allclose(
                [r[1] for r in a],
                sim(z[20].astype(float), z[[r[0] for r in a]].astype(float)),
            )
        if k in ("Dp", "D", "Random", "Ext"):
            a = torch.load(d / "0.pt", map_location="cpu", weights_only=True)
            b = torch.load(
                U / "runs" / f"Dp-{s}" / "0.pt", map_location="cpu", weights_only=True
            )
            assert all(torch.equal(a[n], p) for n, p in b.items())
        print(d.name, "passed")


if __name__ == "__main__":
    verify()
