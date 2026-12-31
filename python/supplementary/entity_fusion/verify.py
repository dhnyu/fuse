import pandas as pd
import torch
from dimensions import fixed_data, load_encoder, out
from panel import indices
from stages import data, extract, prior, root


@torch.inference_mode()
def audit():
    rows = []
    for v in prior:
        print(v)
        e = load_encoder(out / v / "e0.pt")
        batches = {
            k: fixed_data(
                k, "validation", indices("validation", k)["ix"][:512], e.cfg, data("validation", k)
            )
            for k in "BRP"
        }
        for ep in range(61):
            e = load_encoder(out / v / f"e{ep}.pt")
            for k, b in batches.items():
                z = extract(e, k, b)
                assert torch.equal(e(k, b), z["fused"])
                assert all(t.isfinite().all() for t in z.values())
                rows.append(
                    dict(
                        model=v,
                        epoch=ep,
                        kind=k,
                        max_error=0,
                        **{key: t.norm(dim=1).mean().item() for key, t in z.items()},
                    )
                )
    pd.DataFrame(rows).to_csv(root / "verified.csv", index=False)


if __name__ == "__main__":
    audit()
