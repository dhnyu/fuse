"""Read only. Select from validation logs, prior to evaluation."""

import hashlib
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from reduced import R, challenge, load, reference, rt, score

out = Path(os.environ["OUT"])
report = Path(os.environ["REPORT"])
old = Path(rt.parameters("FM")[2]["payload"]).parents[1]
historical = {
    json.load(open(p))["completed_epoch"]: p.with_name("checkpoint.pt")
    for p in old.glob("*/checkpoint_manifest.json")
}
historical[0] = (
    Path(os.environ["D"])
    / "experiments/post_defense/fm_negative_weighting/v1/model_runs/FM/initial.pt"
)
init = load(R / "FM0-152973715/e0.pt")
fresh = rt.state_content_digest(init)
print(fresh, sorted(historical), flush=True)
tab = reference()
selection = {}
records = []
v = rt.load_values("FM")
net = rt.MomentumModel(v["model_config"], v["vocabulary_sizes"], "FM").online.eval()
assert sum(p.numel() for p in net.parameters()) == 5347606
for name, last in [("FM0", 200), ("FM1", 119)]:
    d = R / (name + "-152973715")
    p = pd.read_csv(d / "progress.csv").set_index("epoch")
    assert {int(x.stem[1:]) for x in d.glob("e*.pt")} == set(range(last + 1))
    ck = load(d / "latest.pt")
    assert ck["epoch"] == last
    best = None
    wait = 0
    stop = None
    rows = []
    for e in range(last + 1):
        path = d / f"e{e}.pt"
        data = load(path)
        net.load_state_dict(data, strict=True)
        assert all(torch.isfinite(t).all() for t in data.values())
        log = json.load(open(d / f"log{e}.json"))
        assert log["epoch"] == e and log["init"] == fresh
        if e == 0:
            assert not log["train"] and rt.state_content_digest(data) == fresh
        else:
            assert len(log["train"]) == 76 and log["train"][-1]["update"] == 76 * e
        if e == last:
            assert all(torch.equal(x, ck["online"][k]) for k, x in data.items())
        diff = None
        if e in historical:
            hist = torch.load(historical[e], map_location="cpu", weights_only=False)[
                "online_model"
            ]
            diff = max((x - hist[k]).abs().max().item() for k, x in data.items())
            if name == "FM0":
                assert diff == 0
        records.append(
            dict(
                model=name,
                epoch=e,
                bytes=path.stat().st_size,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                tensor_digest=rt.state_content_digest(data),
                historical_max_abs=diff,
                updates=76 * e,
                latest_equal=True if e == last else None,
            )
        )
        z = np.load(d / f"v{e}.npy")
        ch = challenge(torch.from_numpy(z))
        geo = score(z, tab)
        for k, x in geo.items():
            assert abs(p.loc[e, k] - x) < 1e-6
        for a in ch:
            for key, x in ch[a].items():
                assert abs(x - log["val"][a][key]) < 1e-5
        a = log["val"]["a0"]
        if e and e % 5 == 0 and not stop:
            cand = dict(
                validation_retrieval_loss=a["ce"],
                mean_source_separation_margin=a["margin"],
                completed_epoch=e,
            )
            wait = 0 if rt.qualifies_patience_reset(cand, best, 1e-4) else wait + 1
            if rt.evaluate_selection_candidate(cand, best, 1e-4)[0]:
                best = cand
            if wait >= 4:
                stop = e
        rows.append(
            dict(
                model=name,
                epoch=e,
                train=np.mean([r["loss"] for r in log["train"]]) if e else None,
                **{"val_" + k: x for k, x in geo.items()},
                **{k: np.mean([r[k] for r in log["val"].values()]) for k in a},
                **{
                    tag + "_" + k: x
                    for tag, vv in log["val"].items()
                    for k, x in vv.items()
                },
            )
        )
    h = pd.DataFrame(rows)
    assert np.allclose(p.ce, h.ce) and np.allclose(p.hit1, h.hit1)
    h.to_csv(report / f"{name}_validation.csv", index=False)
    a = h.iloc[1:]
    selection[name] = dict(
        init=0,
        original=best["completed_epoch"],
        retrieval=int(a.ce.idxmin()),
        geometry=int(a.val_G.idxmax()),
        semantic=int(a.val_J.idxmax()),
        raster=int(a.val_raster.idxmax()),
        final=last,
        virtual_stop=stop,
    )
    print(name, selection[name], flush=True)
    if name == "FM0":
        assert selection[name] == json.load(open(d / "selection.json"))
pd.DataFrame(records).to_csv(report / "inventory.csv", index=False)
(report / "selection.json").write_text(json.dumps(selection, indent=2))
