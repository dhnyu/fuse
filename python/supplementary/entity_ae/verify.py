"""Check reuse without a decoder and report affine MACs per entity."""

import numpy as np
import pandas as pd
import torch
from data import kinds, load, parts, raw, root, take
from encoder import load_entity_encoder, position
from evaluate import restore
from panel import modern, splits
from reference import batches, network
from scene_encoder import sinusoidal_position_features
from torch import nn


def params(mod):
    return sum(p.numel() for p in mod.parameters())


def mac(mod):
    return sum(p.weight.numel() for p in mod.modules() if isinstance(p, nn.Linear))


def block(net, keys, fn):
    return sum(fn(getattr(net, key)) for key in keys)


def cost():
    net = network("E0")
    geom = ["magnitude_encoder", "phase_encoder", "geometry_fusion"]
    base = geom + [
        "position_encoder",
        "object_raster_encoder",
        "type_embedding",
        "gates",
        "entity_norm",
    ]
    sem = [
        ["building_numerical", "building_fusion"],
        ["road_numerical", "road_fusion"],
        ["poi_projections", "poi_score", "poi_fusion"],
    ]
    h0 = block(
        net,
        base + [name for group in sem for name in group] + ["poi_embeddings", "category_embeddings"],
        params,
    )
    print("FM", params(net), params(net) - params(net.contrastive_projection))
    rows = []
    for k, keys in zip(kinds, sem):
        rows.append(
            {
                "model": "FM",
                "kind": k,
                "encoder": h0,
                "geom_params": block(net, geom, params),
                "geom_mac": block(net, geom, mac),
                "encoder_mac": block(net, base + keys, mac)
                + (5 * mac(net.poi_score) if k == "P" else 0),
            }
        )
    for v in modern:
        e, d = restore(v, 0, "cpu")
        geom = ["geometry"] + (["mag", "phase"] if v == "E5" else [])
        for k in kinds:
            gm = 0 if k == "P" else block(e, geom, mac)
            cost = block(e, ["pos", "env", "fuse"], mac) + mac(e.sem[k]) + gm
            dc = mac(d.xy) + mac(d.bg) + mac(d.sem[k]) + (0 if k == "P" else mac(d.geo))
            rows.append(
                {
                    "model": v,
                    "kind": k,
                    "encoder": params(e),
                    "geom_params": block(e, geom, params),
                    "geom_mac": gm,
                    "encoder_mac": cost,
                    "decoder": params(d),
                    "decoder_mac": dc,
                }
            )
    pd.DataFrame(rows).to_csv(root / "cost.csv", index=False)


@torch.inference_mode()
def verify():
    net = network("E0")
    for v in modern:
        hist = pd.read_csv(root / v / "history.csv")
        assert hist.epoch.tolist() == list(range(61)) and np.isfinite(hist.values).all()
        ep = hist.val_loss.idxmin()
        enc = load_entity_encoder(root / v / "encoder.pt")
        assert load(root / v / "encoder.pt")["epoch"] == ep
        full, _ = restore(v, ep, "cpu")
        assert not any(p.requires_grad for p in enc.parameters())
        assert torch.equal(enc.wave, net.wavelengths)
        for split in splits:
            x, g = next(batches(split))
            a = x["entities"]
            h = enc((x, g))
            assert h.shape == (len(a["local_entity_id"]), 128) and torch.equal(h, full((x, g)))
            assert torch.equal(
                sinusoidal_position_features(a["relative_position_m"], net.wavelengths),
                position(a["relative_position_m"], enc.wave),
            )
            for k, name in kinds.items():
                rows = a[name + "_row_index"]
                b = parts(x, g, k)
                for j in torch.where(torch.isin(x["entity_scene_index"][rows], torch.tensor([0, 1])))[
                    0
                ][:3]:
                    separate = enc.encode_type(k, take(b, j.reshape(1)))["fused"]
                    torch.testing.assert_close(
                        h[rows[j]].reshape(1, -1), separate, atol=2e-5, rtol=1e-4
                    )
            if split == "evaluation":
                for k, name in kinds.items():
                    b = parts(x, g, k)
                    for key, t in b.items():
                        torch.testing.assert_close(t, raw(split, k)[key][: len(t)].to(t.dtype))
            print(v, split, ep, len(h))
    print("PASS")


if __name__ == "__main__":
    cost()
    verify()
