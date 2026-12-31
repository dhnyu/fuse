"""Full evaluation per-class contingency counts. P predictions at shared codes are expanded by frequency."""

import sys

import numpy as np
import pandas as pd
import torch
from common_dims import categorical, deltas, inputs, m, read_net, source_rows, states
from data import device, move, raw, take
from dimensions import out, runs
from native import decode_labels
from taxonomy import paths


@torch.inference_mode()
def detail(v, k, dev):
    split = "evaluation"
    a = raw(split, k)
    ix = slice(None)
    weights = None
    if k == "P" and v.startswith("E7"):
        _, ix, weights = np.unique(source_rows(split), return_index=True, return_counts=True)
    truth = categorical(k, split, ix, take(a, ix))
    records = []
    for ep in sorted(set(states(v).values())):
        e, d = read_net(v, ep, dev)
        batch = inputs(v, e, k, split, ix, a)
        labels = []
        for j in range(0, len(batch["cat"]), 32768):
            h = e.encode_type(k, move(take(batch, slice(j, j + 32768)), dev))["fused"]
            labels.append(torch.stack([y.argmax(1) for y in d(h, k)["cat"]], 1).cpu().numpy())
        for key, p in decode_labels(k, v, np.vstack(labels)).items():
            y = truth[key]
            names = (
                m["vocab"][key]["keys"]
                if k != "P"
                else [
                    " / ".join(n for c, n in t)
                    for t in sorted({t[: int(key[1])] for t in paths if len(t) >= int(key[1])})
                ]
            )

            size = len(names)

            def count(x, ok, width=size):
                return np.bincount(
                    x[ok], minlength=width, weights=None if weights is None else weights[ok]
                )

            support = count(y, y >= 0)
            hit = count(y, (y >= 0) & (y == p))
            guess = count(p, y >= 0)
            for i in np.flatnonzero(support):
                for state, epoch in states(v).items():
                    if epoch == ep:
                        records.append(
                            {
                                "model": v,
                                "kind": k,
                                "state": state,
                                "epoch": ep,
                                "key": key,
                                "code": i,
                                "label": names[i],
                                "n": support[i],
                                "tp": hit[i],
                                "pred": guess[i],
                                "accuracy": hit[i] / support[i],
                                "f1": 2 * hit[i] / (support[i] + guess[i]),
                            }
                        )
    return records


if __name__ == "__main__":
    rank = int(sys.argv[1])
    lock, dev = device(rank)
    for v in (["E3"] + runs)[rank::2]:
        print(v)
        df = pd.DataFrame([row for k in "BRP" for row in detail(v, k, dev)])
        deltas(df, ["model", "kind", "key", "code"]).to_csv(out / f"category_{v}.csv", index=False)
