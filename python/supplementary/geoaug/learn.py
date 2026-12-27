import copy
import fcntl
import hashlib
import json
import sys
import time
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from torch import nn
from torch.nn.functional import normalize
from fit import seeds, model, objective, rt, training_learning_rate, W, train
from bank import A
from scipy.spatial.distance import cdist

strategy = {"G3": 0, "G5": 1, "G6": 1, "G7": 2, "G8": 3, "G9": 2, "G10": 3}
oa = ["G5", "G7", "G8"]
jobs = [(m, s) for s in seeds for m in strategy]
families = ["A0", "S1", "S2", "S3"]


def inputs(split):
    y = np.load(W / (split + "_features.npy"))
    x = np.load(A / (split + "_features.npy"))
    return np.concatenate([y, x.reshape(len(y), -1, 771)], 1)


def metrics(z):
    n = len(z)
    u = normalize(z.double(), dim=-1)
    q = u[:, 1:].reshape(-1, u.size(-1))
    out = []
    ids = torch.arange(n, device=z.device)
    for a in range(0, len(q), 1500):
        scores = q[a : a + 1500] @ u[:, 0].T
        ix = torch.arange(len(scores), device=z.device)
        i = (ix + a) // (z.shape[1] - 1)
        pos = scores[ix, i]
        r = (
            1
            + (scores > pos[:, None]).sum(1)
            + ((scores == pos[:, None]) & (ids < i[:, None])).sum(1)
        )
        neg = (scores.sum(1) - pos) / (n - 1)
        ce = torch.logsumexp(scores * 10, 1) - 10 * pos
        scores[ix, i] = -torch.inf
        out.append(
            torch.stack(
                [ce, pos, neg, pos - scores.amax(1), 1 / r, r == 1, r <= 5, r <= 10], 1
            )
        )
    return torch.cat(out).reshape(n, -1, 2, 8).mean((0, 2)).cpu().numpy()


cols = "ce positive negative margin mrr hit1 hit5 hit10".split()


@torch.no_grad()
def rank(z, mask):
    u = normalize(z.double(), dim=1)
    ranks = []
    for i in range(0, len(u), 3000):
        scores = u[i : i + 3000] @ u.T
        scores.masked_fill_(mask[i : i + 3000], -torch.inf)
        v, j = scores.topk(11)
        tie = (v[:, 1:] == v[:, :-1]).any(1)
        if tie.any():
            j[tie] = torch.argsort(scores[tie], dim=1, descending=True, stable=True)[
                :, :11
            ]
        ranks.append(j[:, :10])
    return torch.cat(ranks).int().cpu().numpy()


def run(kind, seed, dev, smoke):
    dest = A / ("smoke" if smoke else "runs") / f"{kind}-{seed}"
    if (dest / "done").exists():
        return
    dest.mkdir(exist_ok=True, parents=True)
    torch.cuda.reset_peak_memory_stats()
    online = model("G3", seed)
    init = hashlib.sha256(
        b"".join(p.detach().numpy().tobytes() for p in online[0].parameters())
    ).hexdigest()
    torch.save(online.state_dict(), dest / "init.pt")
    online.to(dev)
    target = copy.deepcopy(online).requires_grad_(False)
    optim = torch.optim.AdamW(
        online.parameters(), lr=0.001, weight_decay=1e-4, fused=True
    )
    order = torch.tensor(np.load(W / f"order{seed}.npy"), device=dev)
    a = banks[strategy[kind]]
    centers = torch.tensor(
        pd.read_csv(W / "training.csv")[["center_x", "center_y"]].values,
        device=dev,
        dtype=torch.float,
    )
    ok = torch.linalg.norm(centers[:, None] - centers, dim=2) >= 750
    shared = torch.tensor(np.load(W / "shared.npy"), device=dev)
    bank = a.new_zeros((8192, 128))
    ids = torch.full((8192,), -1, device=dev, dtype=torch.long)
    op = list(online.parameters())
    tg = list(target.parameters())
    best = None
    wait = 0
    hist = []
    t = time.time()
    assert (
        init
        == json.loads((W / "runs" / f"G3-{seed}" / "done").read_text())["init_hash"]
    )
    nsteps = 3 if smoke else 201
    zfile = np.lib.format.open_memmap(
        dest / "emb.npy", "w+", np.float32, (nsteps, 9000, 128)
    )
    idsfile = np.empty((nsteps, 9000, 10), np.int16)
    virtual = None

    @torch.no_grad()
    def evaluate(e, row):
        torch.save(online.state_dict(), dest / f"{e}.pt")
        scores = metrics(online(val))
        for fam, rec in zip(families, scores):
            row.update({fam + "_" + k: v for k, v in zip(cols, rec)})
        row.update(dict(zip(cols, scores.mean(0))))
        z = online(evaluation)
        zfile[e] = z.cpu().numpy()
        idsfile[e] = rank(z, mask2)
        row["seconds"] = time.time() - t
        hist.append(row)

    evaluate(0, dict(epoch=0))
    for e in range(1, nsteps):
        logs = []
        for h in range(76):
            step = (e - 1) * 76 + h
            i, left, right = order[e - 1, h].T
            if kind in oa:
                left = torch.zeros_like(left)
            x = a[i[:, None], torch.stack((left, right), 1)]
            optim.zero_grad(set_to_none=True)
            q = normalize(online(x), dim=-1)
            k = normalize(target(x), dim=-1)
            n = min(step * 64, 8192)
            loss, mask = objective(q, k, i, bank[:n], ids[:n], ok)
            if step in [0, 130]:
                ref = rt.empty_queue(dev, 8192, k.size(-1))
                ref.update(
                    values=bank[:n],
                    scene_ids=ids[:n],
                    centers=centers[ids[:n]],
                    valid_count=n,
                )
                with torch.no_grad():
                    val0, num = rt.local_infonce_sum(
                        q[:, 0],
                        q[:, 1],
                        k[:, 0],
                        k[:, 1],
                        centers[i],
                        centers[i],
                        i,
                        i,
                        ref,
                        0.1,
                        750,
                    )
                    assert torch.allclose(val0 / num, loss, atol=3e-6)
            loss.backward()
            norm = nn.utils.clip_grad_norm_(op, 1.0)
            lr = training_learning_rate(step + 1, 0.001)
            optim.param_groups[0]["lr"] = lr
            optim.step()
            with torch.no_grad():
                torch._foreach_mul_(tg, 0.999)
                torch._foreach_add_(tg, op, alpha=0.001)
                valid = mask[:, 64:]
                same = i[:, None] == ids[None, :n]
                logs.append(
                    torch.stack(
                        [
                            loss.detach(),
                            norm,
                            mask.float().sum(1).mean(),
                            same.float().sum(1).mean(),
                            (same & valid).sum(),
                            (shared[i[:, None], ids[:n]] & valid).float().sum(1).mean(),
                        ]
                    )
                )
                offset = (step * 64) % 8192
                bank[offset : offset + 64] = k.reshape(64, -1)
                ids[offset : offset + 64] = i.repeat_interleave(2)
        row = dict(
            epoch=e,
            lr=lr,
            **dict(
                zip(
                    [
                        "loss",
                        "grad",
                        "negatives",
                        "excluded_same",
                        "contamination",
                        "shared_keys",
                    ],
                    torch.stack(logs).mean(0).tolist(),
                )
            ),
        )
        assert np.isfinite(row["loss"]) and row["contamination"] == 0
        active = ids[ids >= 0]
        row.update(
            unique=len(active.unique()),
            duplicate=1 - len(active.unique()) / len(active),
            oldest_updates=min(128, step + 1),
        )
        evaluate(e, row)
        if e % 5 == 0:
            rec = dict(
                validation_retrieval_loss=row["ce"],
                mean_source_separation_margin=row["margin"],
                completed_epoch=e,
            )
            wait = 0 if rt.qualifies_patience_reset(rec, best, 1e-4) else wait + 1
            if rt.evaluate_selection_candidate(rec, best, 1e-4)[0]:
                best = rec
            if wait >= 4 and virtual is None:
                virtual = e
            if e % 25 == 0:
                print(kind, seed, e, row["ce"], row["seconds"], flush=True)
    zfile.flush()
    np.save(dest / "nn.npy", idsfile)
    best = min(hist[1:], key=lambda r: r["ce"])["epoch"]
    pd.DataFrame(hist).to_csv(dest / "history.csv", index=False)
    meta = dict(
        model=kind,
        seed=seed,
        best=best,
        virtual=virtual,
        device=str(dev),
        init=init,
        seconds=time.time() - t,
        MiB=torch.cuda.max_memory_allocated() / 2**20,
    )
    print(meta, flush=True)
    (dest / "done").write_text(json.dumps(meta))


if __name__ == "__main__":
    gpu = int(sys.argv[1])
    smoke = "smoke" in sys.argv
    with open(Path(train["runtime"]["gpu_lock_root"]) / f"gpu{gpu}.lock", "a+") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        dev = rt.configure_process(train, gpu)

        def tensor(x):
            return torch.tensor(x, dtype=torch.float, device=dev)

        a = tensor(np.load(W / "training_features.npy"))
        banks = [a] + [
            torch.cat([a[:, :1], tensor(v)], 1)
            for v in np.load(A / "training_features.npy").transpose(1, 0, 2, 3)
        ]
        val = tensor(inputs("validation"))
        evaluation = tensor(np.load(W / "evaluation_features.npy")[:, 0])
        coords = pd.read_csv(W / "evaluation.csv")[["center_x", "center_y"]].values
        mask2 = torch.tensor(cdist(coords, coords) < 2000, device=dev)
        for m, s in jobs[1:3] if smoke else jobs[gpu::2]:
            run(m, s, dev, smoke)
