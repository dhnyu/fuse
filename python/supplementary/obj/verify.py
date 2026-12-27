import hashlib
import json
import time

import numpy as np
import pandas as pd
import scipy.special as sp
import torch
from assess import Y, cp, epochs, ready
from objectives import vic
from relations import actual, valid
from run_obj import Encoder, O, U, data

torch.set_num_threads(2)
torch.set_grad_enabled(False)
tr = data("training", "cpu", True)
rows = []
cov = []
for d in ready():
    m, s = d.name.rsplit("-", 1)
    old = U / "runs" / ("A-" + s)
    assert all(
        torch.equal(x, y)
        for x, y in zip(
            *[torch.load(t / "0.pt", map_location="cpu").values() for t in [old, d]]
        )
    )
    order = np.load(O / f"order{s}.npy")
    f = pd.read_csv(d / "history.csv")
    ref = pd.read_csv(old / "history.csv")
    assert len(f) == 201 and len(list(d.glob("*.pt"))) == 201
    err = loss = pe = 0.0
    for e in range(201):
        x = np.load(d / f"z{e}.npy", mmap_mode="r")
        assert x.shape == (9000, 128) and np.isfinite(x).all()
        if m == "O1" or e == 0:
            err = max(err, float(abs(x - np.load(old / f"z{e}.npy")).max()))
        if e and m != "O6":
            i, v, ids, t, p, y, g = actual(d, e)
            assert i == order[e - 1, -1, 0, 0] and v == order[e - 1, -1, 0, 2]
            with np.load(d / f"queue{e}.npz") as q:
                ok = valid[i, ids]
                th = sp.softmax(
                    q["teacher"][ok]
                    / (0.05 if m in ["O1", "O3", "O4", "O4-M", "O5"] else 0.04)
                )
                st = sp.softmax(q["s"][ok] * 10)
                pe = max(
                    pe,
                    float(np.max(abs(t[ok] - th))),
                    float(np.max(abs(p[ok] / p.sum() - st))),
                )
                np.testing.assert_allclose(t[ok], th, atol=3e-6, rtol=5e-5)
                np.testing.assert_allclose(p[ok] / p.sum(), st, atol=3e-6, rtol=5e-5)
                lam = {"O1": 1, "O3": 0.25, "O4": 0.5, "O4-M": 0.5, "O5": 0.75}.get(
                    m, 0
                )
                np.testing.assert_allclose(y, t * (1 - lam), atol=1e-6)
                assert (
                    (len(np.unique(ids)) == 2421)
                    if m.endswith("-M")
                    else len(ids) > 2421
                )
            if m == "O7":
                assert np.array_equal(
                    np.load(d / f"t{e}.npy")[:, 2], np.load(d / "t0.npy")[:, 2]
                )
    if m == "O1":
        loss = abs(f.loss - ref.loss).max()
    if m == "O6":
        net = Encoder("A", int(s))
        for c, e in zip(cp, epochs(d)):
            net.load_state_dict(torch.load(d / f"{e}.pt", map_location="cpu"))
            for n in [32, 128, 256]:
                xy = net(tr[:2048, :2]).reshape(-1, n, 2, 128)
                for j, z in enumerate(xy):
                    l, (inv, var, cc) = vic(*z.unbind(1))
                    w = z[:, 0]
                    cov.append(
                        [
                            s,
                            c,
                            j,
                            n,
                            float(inv),
                            float(var),
                            float(cc),
                            int(torch.linalg.matrix_rank(w - w.mean(0))),
                            float((w.std(0) < 0.01).float().mean()),
                        ]
                    )
    while not (d / "ids.npy").exists():
        time.sleep(2)
    a = np.load(d / "ids.npy")
    assert a.shape == (201, 9000, 5)
    np.testing.assert_equal(a[0], np.load(old / "ids.npy")[0])
    rows.append(
        [
            d.name,
            json.load(open(d / "done"))["init"],
            hashlib.sha256(order.tobytes()).hexdigest(),
            err,
            loss,
            pe,
        ]
    )
    print(rows[-1])
pd.DataFrame(
    rows, columns=["run", "init", "order", "z_max", "O1_loss_max", "probability_max"]
).to_csv(Y / "verification.csv", index=False)
pd.DataFrame(cov, columns="seed cp batch n inv var cov rank dead".split()).to_csv(
    Y / "covariance.csv", index=False
)
