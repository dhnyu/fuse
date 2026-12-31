"""Validate the tables against epoch records and the saved encoder interface."""

import json
import os
from pathlib import Path

import pandas as pd
import torch
from batches import Data
from links import base
from network import load_context_encoder
from playwright.sync_api import sync_playwright


def verify():
    runs = pd.read_csv(base / "runs.csv")
    pred = pd.read_csv(base / "prediction.csv")
    gallery = pd.read_csv(base / "retrieve.csv")
    probes = pd.read_csv(base / "probes.csv")
    assert runs.name.is_unique and len(runs) == 28
    maxgap = 0.0
    for row in runs.itertuples():
        folder = base / row.name
        h = pd.read_csv(folder / "history.csv")
        assert h.epoch.tolist() == list(range(61)) and h.val_loss.idxmin() == row.best
        assert all((folder / f"e{j}.pt").is_file() for j in range(61))
        for state in ["init", "best", "final"]:
            test = pred[
                (pred.name == row.name) & (pred.group == "all") & (pred.state == state)
            ]
            if row.region == "all":
                for s in ["validation", "evaluation"]:
                    assert len(test[test.split == s]) == 11
                    z = gallery[
                        (gallery.name == row.name)
                        & (gallery.split == s)
                        & (gallery.state == state)
                    ]
                    assert len(z[z.stage != "entity"]) == 3 * 3 * 4 * 4
                    assert z["sem"].between(0, 1.00001).all()
                assert (
                    len(
                        probes[
                            (probes.name == row.name)
                            & (probes.state == state)
                            & (probes.group == "all")
                            & (probes.stage == "masked")
                        ]
                    )
                    == 6
                )
            for item in test.itertuples():
                if item.split == "evaluation" or item.target in ["lanes", "path"]:
                    continue
                maxgap = max(
                    maxgap,
                    abs(item.acc - h.loc[item.ep, "val_" + item.target + "_acc"]),
                )
    print("maximum absolute native accuracy difference vs validation history", maxgap)
    assert maxgap < 0.0001
    d = Data("evaluation", 4, "cpu", True, start=1127, end=1128)
    net = load_context_encoder(base / "C5-3L_4_3_1_152973715_all" / "best_encoder.pt")
    result = net.encode(d.h, d.t, (d.i, d.j, d.r), d.xy)
    assert torch.equal(result["contextualized_entity_embedding"][:, :96], d.h)
    print({key: list(v.shape) for key, v in result.items()})
    assert len(json.loads((base / "dashboard.json").read_text())) >= 8
    page = Path("reports", os.environ["CPAPER"] + ".html")
    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=["--no-sandbox"])
        p = browser.new_page()
        p.goto(page.resolve().as_uri())
        print(
            "report", p.title(), p.locator("table").count(), p.locator("math").count()
        )
        assert p.locator("table").count() >= 10 and p.locator("h2").count() == 14
        assert p.evaluate(
            "document.images.length===5 && [...document.images].every(i=>i.naturalWidth>0)"
        )
        p.goto("http://127.0.0.1:8953/?tab=context")
        p.wait_for_selector("#cxCards canvas")
        p.click("#cxStats summary")
        p.wait_for_selector("#cxNumbers table")
        assert p.locator("#cxNumbers table").count() >= 8
        browser.close()
    print("PASS")


if __name__ == "__main__":
    verify()
