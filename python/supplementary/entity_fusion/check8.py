"""Verify every saved state, independent minima, fixed Type and E8-48 reuse."""

import pandas as pd
import torch
from data import load
from dimensions import fixed_data, out
from independent import epochs, load_entity_encoder, restore
from stages import fresh, root, run_name, seed_of


def audit():
    rows = []
    for v in fresh:
        folder = root / v
        h = pd.read_csv(folder / "history.csv")
        assert h.epoch.tolist() == list(range(61))
        ref = load(out / run_name("E7-96", seed_of(v)) / "e0.pt")["encoder"]
        for ep in range(61):
            ck = load(folder / f"e{ep}.pt")
            assert ck["epoch"] == ep and torch.equal(
                ck["encoder"]["type_code.weight"], ref["type_code.weight"]
            )
            if v.startswith("E8-48"):
                source = load(root / v.replace("48", "64") / f"e{ep}.pt")
            for module in ["encoder", "decoder"]:
                for name, t in ck[module].items():
                    assert t.isfinite().all()
                    if v.startswith("E8-48") and name.startswith(("sem.", "lookup.")):
                        assert torch.equal(source[module][name], t)
                    if module == "encoder" and ep == 0 and name in ref and t.shape == ref[name].shape:
                        assert torch.equal(t, ref[name])
        g, s, j = [int(h[key].idxmin()) for key in ["val_geo", "val_sem", "val_loss"]]
        assert (folder / "joint.pt").samefile(folder / f"e{j}.pt")
        assert (folder / "final.pt").samefile(folder / "e60.pt")
        b = load(folder / "encoder.pt")
        assert "decoder" not in b and (b["geometry_epoch"], b["semantic_epoch"]) == (g, s)
        solo = load_entity_encoder(folder / "encoder.pt")
        assert not solo.training and not any(p.requires_grad for p in solo.parameters())
        heads = [restore(v, ep) for ep in [g, s, epochs(v)["best"]]]
        for k in "BRP":
            a = fixed_data(k, "evaluation", slice(0, 10000, 10), solo.cfg)
            z = solo.encode_type(k, a)
            for (e, d), key in zip(heads, ["geometry", "semantic"]):
                assert torch.equal(z[key], e.encode_type(k, a)[key])
            assert torch.equal(solo(k, a), heads[-1][0](k, a))
            if v.startswith("E8-96"):
                for norm in (False, True):
                    assert torch.equal(solo(k, a, norm), solo(k, a, norm, True)[:, :96])
        rows.append(
            {
                "model": v,
                "geometry": g,
                "semantic": s,
                "joint": j,
                "geo_loss": h.val_geo.min(),
                "sem_loss": h.val_sem.min(),
                "seconds": h.seconds.sum(),
                "GB": h.GB.max(),
            }
        )
        print(rows[-1])
    pd.DataFrame(rows).to_csv(root / "checkpoints.csv", index=False)


if __name__ == "__main__":
    audit()
