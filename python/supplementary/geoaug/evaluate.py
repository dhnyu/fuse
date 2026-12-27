import pickle
import time
import json
import multiprocessing as mp
from bank import A, O, np, pd
from learn import jobs, inputs, families
from compare import encode, top, coords, diagnostics, unit
from audit import retrieval, sim
from scipy.spatial.distance import cdist
import torch
from fit import model, seeds

refs = [(m, 0) for m in ["FM", "FM-Init", "G0", "G0-equal", "G1"]] + [
    (m, s) for s in seeds for m in ["G2", "G4-Z", "G4-Q", "G3-Init"]
]


def dest(m, s):
    return A / "runs" / f"{m}-{s}"


def getnet(m, s, e):
    net = model("G3", s)
    net.load_state_dict(
        torch.load(dest(m, s) / f"{e}.pt", map_location="cpu", weights_only=True)
    )
    return net.eval()


def store(k, rows, d):
    pd.DataFrame(rows).to_csv(d / (k + ".csv"), index=False)


def analyze(m, s, ep, d):
    if (d / "tested").exists():
        return
    if (m, s) in jobs:
        n = getnet(m, s, ep)

        def enc(x):
            return n(torch.tensor(x, dtype=torch.float)).detach().numpy().astype(float)

        z = np.load(dest(m, s) / "emb.npy", mmap_mode="r")[ep].astype(float)
        assert np.allclose(z, enc(x[:, 0]), atol=4e-5, rtol=2e-5)
        nn = np.load(dest(m, s) / "nn.npy", mmap_mode="r")[ep]
        u = unit(z)
        local = np.vstack(
            [
                top(np.where(dist[i] > 0, u[i] @ u.T, -np.inf))
                for i in np.array_split(np.arange(9000), 30)
            ]
        )
        # Standard excludes only self.
        if (dist == 0).sum() != 9000:
            local = np.vstack(
                [
                    top(np.where(i[:, None] != np.arange(9000), u[i] @ u.T, -np.inf))
                    for i in np.array_split(np.arange(9000), 30)
                ]
            )
        np.save(d / "rank.npy", np.stack([local, nn]).astype("int16"))
    else:

        def enc(x):
            return encode(m, s, x).astype(float)

        np.save(d / "rank.npy", np.load(O / "ranks" / f"{m}_{s}.npy").astype("int16"))
    if not m.startswith("FM"):
        cross = []
        y = enc(x)
        for j, fam in enumerate(families):
            v = y[:, [0, 1 + j * 2, 2 + j * 2]]
            for pair, arr in [("OA", v), ("AB", v[:, 1:])]:
                cross.append(dict(aug=fam, pair=pair, **retrieval(arr)))
        store("cross", cross, d)
        cases = []
        for test in sorted(
            set().union(*(r.keys() for r in reps.values())) - {"original", "roadbase"}
        ):
            ref = "roadbase" if test.startswith("P3") else "original"
            ids = [i for i, r in reps.items() if test in r and i >= 0]
            if not ids:
                continue
            a, b = [enc(np.stack([reps[i][k] for i in ids])) for k in (ref, test)]
            v = (1 - sim(a, b)).clip(0)
            cases.append(
                dict(
                    test=test,
                    n=len(v),
                    mean=v.mean(),
                    median=np.median(v),
                    q05=np.quantile(v, 0.05),
                    q95=np.quantile(v, 0.95),
                )
            )
        store("controls", cases, d)
        zero = []
        for k, name in enumerate(["B", "R", "P", "DC", "Low", "Mid", "High"]):
            a = x[:, 0].copy().reshape(-1, 3, 257)
            if k < 3:
                a[:, k] = 0
            elif k == 3:
                a[:, :, 0] = 0
            else:
                a[:, :, 1:].reshape(-1, 3, 2, 8, 16)[
                    :, :, :, [slice(0, 3), slice(3, 6), slice(6, 8)][k - 4], :
                ] = 0
            zero.append(
                dict(
                    channel=name,
                    delta=(1 - sim(enc(a.reshape(-1, 771)), y[:, 0])).mean(),
                )
            )
        store("zero", zero, d)
    (d / "tested").touch()


def diag(job):
    m, s = job
    root = dest(m, s)
    ee = np.load(root / "emb.npy", mmap_mode="r")
    nn = np.load(root / "nn.npy")
    assert (dist[np.arange(9000)[None, :, None], nn] >= 2000).all()
    rows = []
    rng = np.random.default_rng(s)
    for e, (z, i) in enumerate(zip(ee, nn)):
        z = z.astype(float)
        if e == 0:
            init = z
            assert np.allclose(
                unit(z), np.load(O / "vectors" / f"G3-Init_{s}.npy"), atol=1e-5
            )
        q = rng.choice(9000, 12, replace=False)
        a = unit(z)
        expected = top(np.where(dist[q] >= 2000, a[q] @ a.T, -np.inf))
        if not np.array_equal(i[q], expected):
            assert np.allclose(
                (a[q, None] * a[i[q]]).sum(2),
                (a[q, None] * a[expected]).sum(2),
                atol=1e-11,
                rtol=0,
            )

        def overlap(j, k):
            return (i[:, :k, None] == nn[j, :, None, :k]).any(2).mean()

        rows.append(
            dict(
                epoch=e,
                **diagnostics(z),
                drift=1 - sim(init, z).mean(),
                overlap5=overlap(0, 5),
                overlap10=overlap(0, 10),
                turnover=1 - overlap(max(e - 1, 0), 5),
            )
        )
    store("diag", rows, root)


def process(task):
    m, s, e = task
    if e == "diag":
        diag((m, s))
        return
    d = A / "test" / f"{m}_{s}_{e}"
    d.mkdir(exist_ok=True, parents=True)
    analyze(m, s, e, d)


def tasks(m, s):
    if (m, s) in refs:
        return [(m, s, "ref")]
    best = json.loads((dest(m, s) / "done").read_text())["best"]
    return [(m, s, e) for e in sorted({best, 200})] + [(m, s, "diag")]


if __name__ == "__main__":
    x = inputs("evaluation")
    dist = cdist(coords, coords)
    reps = pickle.load(open(A / "controls.pkl", "rb"))
    todo = set(jobs)
    with mp.get_context("fork").Pool(16) as pool:
        pending = {t: pool.apply_async(process, (t,)) for j in refs for t in tasks(*j)}
        while todo or pending:
            for j in list(todo):
                if (dest(*j) / "done").exists():
                    for t in tasks(*j):
                        pending[t] = pool.apply_async(process, (t,))
                    todo.remove(j)
            for t, r in list(pending.items()):
                if r.ready():
                    r.get()
                    print(t, flush=True)
                    del pending[t]
            time.sleep(1)
