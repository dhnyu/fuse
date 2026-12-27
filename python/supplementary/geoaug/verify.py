from bank import O, T
from learn import jobs
from evaluate import dest
from compare import coords
from audit import unit
from fit import model
import numpy as np
import pandas as pd
import torch
import time
import json
import requests

records = []
url = "http://127.0.0.1:8906/"
raw = torch.tensor(np.load(O / "evaluation_features.npy")[:, 0], dtype=torch.float)
for m, s in jobs:
    root = dest(m, s)
    while not (root / "done").exists():
        time.sleep(1)
    z = np.load(root / "emb.npy", mmap_mode="r")
    nn = np.load(root / "nn.npy")
    assert nn.shape == (201, 9000, 10) and z.shape == (201, 9000, 128)
    assert np.array_equal(nn[0], np.load(dest("G3", s) / "nn.npy", mmap_mode="r")[0])
    net = model("G3", s)
    meta = json.loads((root / "done").read_text())
    i = int(np.random.default_rng(s + int(m[1:])).integers(9000))
    track = requests.get(url + "track", params=dict(m=m, s=s, i=i)).json()
    assert track["best"] == meta["best"]
    mask = np.linalg.norm(coords - coords[i], axis=1) < 2000
    for e, r in enumerate(track["rows"]):
        assert r["e"] == e and np.array_equal([a[0] for a in r["items"]], nn[e, i, :5])
        x = torch.load(root / f"{e}.pt", map_location="cpu", weights_only=True)
        net.load_state_dict(x)
        rows = np.random.default_rng(e + s).choice(9000, 64, replace=False)
        err = abs(net(raw[rows]).detach().numpy() - z[e, rows]).max()
        assert err < 1e-4
        j = nn[e, i, :5]
        score = unit(z[e, j].astype(float)) @ unit(z[e, i].astype(float))
        assert np.allclose(score, [a[1] for a in r["items"]], atol=1e-10, rtol=0)
        if e in [0, 1, 37, meta["best"], 200]:
            u = unit(z[e].astype(float))
            v = u @ u[i]
            v[mask] = -np.inf
            assert np.array_equal(np.argsort(-v, kind="stable")[:5], j)
        records.append([m, s, e, e == meta["best"], e == 200, i, err])
    print(m, s, flush=True)
pd.DataFrame(
    records, columns="model seed epoch best final query max_error".split()
).to_csv(T / "verification.csv", index=False)
