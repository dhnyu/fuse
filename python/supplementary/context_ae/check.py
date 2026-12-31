"""Independent E8 replay and all-layer leakage checks on the selected models."""

import numpy as np
import torch
from batches import Data, config
from data import raw
from dimensions import fixed_data
from independent import load_entity_encoder
from independent import root as cf
from inputs import array
from links import base
from network import load_context_encoder
from runtime import load_model


@torch.inference_mode()
def check():
    for split in ["training", "validation", "evaluation"]:
        for k in "BRP":
            a = raw(split, k)
            row = array(split, k)
            i = np.linspace(0, len(row) - 1, 1500).astype(int)
            for ef, orig in [("h", "e60"), ("h0", "e0")]:
                model = load_entity_encoder(cf / "E8-96" / (orig + ".pt"))
                x = model(k, fixed_data(k, split, i, model.cfg, a))
                y = torch.from_numpy(array(split, ef)[row[i]])
                torch.testing.assert_close(x, y, atol=1e-5, rtol=1e-5)
                print(split, k, ef, (x - y).abs().max().item())
    for f in base.glob("C*/done"):
        name = f.parent.name
        cfg = config(name)
        d = Data("validation", cfg["graph"], "cpu", cfg["pre"], 0, 4)
        for state in ["init", "best", "final"]:
            m = d.masks()
            v = d.args(m, 0, 4)
            net = load_model(name, state)
            h = d.h.clone()
            h[m, 64:] = 50 * torch.randn_like(h[m, 64:])
            z = net.encoder(*v)[0]
            alter = net.encoder(h, *v[1:])[0]
            for x, y in zip(z, alter):
                assert torch.equal(x, y)
            enc = load_context_encoder(f.parent / (state + "_encoder.pt"))
            out = enc.encode(d.h, d.t, v[3:], d.xy)
            assert torch.equal(d.h, out["contextualized_entity_embedding"][:, :96])
            assert torch.equal(enc(*v)[0][-1], z[-1])
            assert torch.equal(
                enc.encode(d.h, d.t, v[3:], d.xy, m)["context_embedding"], z[-1]
            )
        print(name, "PASS", flush=True)


if __name__ == "__main__":
    check()
