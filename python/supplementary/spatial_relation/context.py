"""Read-only FM attention diagnostics and equality with the tensor cache."""

import pickle

import numpy as np
import pandas as pd
import torch
from data import ip, load
from graph import root, scenes
from reference import forward, network
from scene_encoder import relation_set_embedding
from torch.nn import functional as F


@torch.inference_mode()
def inspect():
    ids = dict(zip(scenes.scene_id, scenes.index))
    models = {name: network(name) for name in ["E0", "E1", "E2-60"]}
    stats = []
    checked = []
    for file in sorted(ip.glob("orig/*.pt")):
        for x, g in load(file):
            num = ids[x["scene_ids"][0]]
            a, e, _ = pickle.loads((root / "input" / str(num)).read_bytes())
            src, dst = x["edges"]["edge_index"]
            mask = x["edges"]["relation_mask"]
            assert (
                np.array_equal(a.local_entity_id, x["entities"]["local_entity_id"])
                and np.array_equal(src, e.source_local_entity_id)
                and np.array_equal(dst, e.destination_local_entity_id)
                and np.array_equal(mask, e.relation_mask)
            )
            checked.append(num)
            if not len(src) or num % 24:
                continue
            deg = src.bincount(minlength=len(a))
            take = deg >= 2
            for name, net in models.items():
                h = forward(net, x, g)
                z = h["fused"]
                rel = relation_set_embedding(
                    mask.to(torch.uint8), net.relation_embedding
                )
                for j, l in enumerate(net.relation_layers):
                    from training_support import deterministic_relation_layer

                    y = deterministic_relation_layer(
                        l, z, x["edges"]["edge_index"], rel
                    )
                    q = l.query(z).reshape(len(a), l.heads, -1)
                    k = l.key(z).reshape_as(q)
                    v = (q[src] * k[dst]).sum(
                        -1
                    ) / l.head_dimension**0.5 + rel @ l.relation_bias.T

                    def agg(d, how="sum", deg=deg):
                        return torch.segment_reduce(d, how, lengths=deg)

                    w = (v - agg(v, "max")[src]).exp()
                    w = w / agg(w)[src]

                    def cosine(a, b):
                        return F.cosine_similarity(a, b).mean().item()

                    stats.append(
                        {
                            "scene": num,
                            "model": name,
                            "layer": j + 1,
                            "n": len(a),
                            "change": 1 - cosine(z, y),
                            "before": cosine(z[src], z[dst]),
                            "after": cosine(y[src], y[dst]),
                            "entropy": (
                                -agg(w * w.clamp_min(1e-30).log())[take]
                                / deg[take, None].log()
                            )
                            .mean()
                            .item(),
                            "peak": agg(w, "max")[take].mean().item(),
                        }
                    )
                    z = y
                torch.testing.assert_close(z, h["context"])
        print(len(checked))
    assert sorted(checked) == list(range(2421))
    pd.DataFrame(stats).to_csv(root / "attention.csv", index=False)


inspect()
