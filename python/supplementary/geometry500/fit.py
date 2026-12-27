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
from audit import retrieval
from sec_3_5_contrastive_learning_of_the_scene_encoder import optimization as rt
from sec_3_5_contrastive_learning_of_the_scene_encoder.schedule import (
    training_learning_rate,
)
from source500 import W, train
from torch import nn
from torch.nn.functional import cross_entropy, normalize

seeds = [152973715, 101, 202]


def model(kind, seed):
    torch.manual_seed(seed)
    encoder = (
        nn.Linear(771, 128)
        if kind == "G2"
        else nn.Sequential(
            nn.Linear(771, 256), nn.LayerNorm(256), nn.GELU(), nn.Linear(256, 128)
        )
    )
    head = (
        nn.Sequential(nn.Linear(128, 128), nn.GELU(), nn.Linear(128, 64))
        if kind == "G4"
        else nn.Identity()
    )
    return nn.Sequential(encoder, head)


def objective(q, k, i, bank, ids, allowed):
    # Order within each pair is A,B. Each opposite key is the sole positive.
    pos = (q * k.flip(1)).sum(2)
    neg = q.flatten(0, 1) @ torch.cat([k.flatten(0, 1), bank]).T
    mask = allowed[i[:, None], torch.cat([i.repeat_interleave(2), ids])]
    neg = neg.masked_fill(~mask.repeat_interleave(2, 0), -torch.inf)
    logits = torch.cat([pos.reshape(-1, 1), neg], 1) / 0.1
    return cross_entropy(
        logits, torch.zeros(len(logits), dtype=torch.long, device=q.device)
    ), mask


def run(kind, seed, dev, smoke):
    dest = W / ("smoke" if smoke else "runs") / f"{kind}-{seed}"
    if (dest / "done").exists():
        return
    dest.mkdir(exist_ok=True, parents=True)
    torch.cuda.reset_peak_memory_stats()
    online = model(kind, seed)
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
    a = torch.tensor(
        np.load(W / "training_features.npy"), device=dev, dtype=torch.float
    )
    val = torch.tensor(
        np.load(W / "validation_features.npy"), device=dev, dtype=torch.float
    )
    centers = torch.tensor(
        pd.read_csv(W / "training.csv")[["center_x", "center_y"]].values,
        device=dev,
        dtype=torch.float,
    )
    ok = torch.linalg.norm(centers[:, None] - centers, dim=2) >= 750
    shared = torch.tensor(np.load(W / "shared.npy"), device=dev)
    bank = a.new_zeros((8192, 64 if kind == "G4" else 128))
    ids = torch.full((8192,), -1, device=dev, dtype=torch.long)
    op = list(online.parameters())
    tg = list(target.parameters())
    best = None
    wait = 0
    hist = []
    t = time.time()
    for e in range(1, 201):
        logs = []
        for h in range(76):
            step = (e - 1) * 76 + h
            i, left, right = order[e - 1, h].T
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
        if e % 5 == 0 or smoke:
            with torch.no_grad():
                v = retrieval(online[0](val).cpu().numpy())
            rec = dict(
                validation_retrieval_loss=v["ce"],
                mean_source_separation_margin=v["margin"],
                completed_epoch=e,
            )
            wait = 0 if rt.qualifies_patience_reset(rec, best, 1e-4) else wait + 1
            if rt.evaluate_selection_candidate(rec, best, 1e-4)[0]:
                torch.save(online.state_dict(), dest / "best.pt")
                best = rec
            row.update(v)
            print(
                kind,
                seed,
                e,
                v["ce"],
                v["hit1"],
                wait,
                round(time.time() - t, 2),
                flush=True,
            )
        hist.append(row)
        if wait >= 4 or (smoke and e == 2):
            break
    torch.save(online.state_dict(), dest / "final.pt")
    pd.DataFrame(hist).to_csv(dest / "history.csv", index=False)
    meta = dict(
        model=kind,
        seed=seed,
        device=str(dev),
        init_hash=init,
        parameters=sum(p.numel() for p in op),
        epochs=e,
        best=best["completed_epoch"],
        seconds=time.time() - t,
        MiB=torch.cuda.max_memory_allocated() / 2**20,
    )
    (dest / "done").write_text(json.dumps(meta))


if __name__ == "__main__":
    rank = int(sys.argv[1])
    smoke = "smoke" in sys.argv
    with open(
        Path(train["runtime"]["gpu_lock_root"]) / f"gpu{rank}.lock", "a+"
    ) as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        dev = rt.configure_process(train, rank)
        jobs = [(m, s) for s in seeds for m in ["G2", "G3", "G4"]]
        for m, s in jobs[:3] if smoke else jobs[rank::2]:
            run(m, s, dev, smoke)
