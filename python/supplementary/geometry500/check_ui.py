import json
import os
from pathlib import Path

import numpy as np
import requests
from playwright.sync_api import sync_playwright

W = Path(os.environ["W"])
F = Path(os.environ["F"])
url = "http://127.0.0.1:8905/"
meta = requests.get(url + "meta").json()
assert len(meta["ids"]) == 9000
errors = []
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--no-sandbox", "--disable-gpu"])
    p = b.new_page(viewport={"width": 1450, "height": 1100}, device_scale_factor=1.7)
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)

    def ready():
        p.wait_for_function(
            "document.querySelector('#status').textContent.startsWith('완료')",
            timeout=45000,
        )
        assert not errors, errors

    p.goto(url)
    ready()
    for k in ["next", "prev", "random", "all", "init", "b", "p", "r", "b", "p", "r"]:
        p.click("#" + k)
        ready()
    for k, v in [
        ("seed", "101"),
        ("mode", "0"),
        ("n", "10"),
        ("seed", "152973715"),
        ("n", "3"),
        ("mode", "1"),
    ]:
        p.select_option("#" + k, v)
        ready()
    p.fill("#q", meta["ids"][-1])
    p.press("#q", "Enter")
    ready()
    assert p.evaluate("idx") == 8999
    for j, i in enumerate(meta["examples"]):
        p.select_option("#cases", str(i))
        ready()
        p.evaluate(
            "setModels",
            ["FM", "G0", "G0-equal", "G2", "G4-Z"]
            if j != 3
            else ["FM", "G0", "G0-P", "G3", "G4-Q"],
        )
        ready()
        assert p.locator("#board canvas").count() == 20
        assert p.evaluate(
            "document.querySelector('#board canvas').getContext('2d').getImageData(0,0,1000,1000).data.some(v=>v)"
        )
        p.locator("#board").screenshot(path=str(F / f"figures/case{j}.jpg"), quality=93)
    p.click("summary")
    p.wait_for_selector("#effects:not(:empty)")
    for label in ["P4_90", "P5_x", "P3_100"]:
        with p.expect_response(
            lambda r: "/change?" in r.url and label in r.url
        ) as response:
            p.select_option("#pt", label)
        assert response.value.ok
    assert not errors
    b.close()
n = 0
for i in meta["examples"] + [
    0,
    8999,
    int(np.flatnonzero(~np.any(meta["counts"], axis=1))[0]),
]:
    for mode in (0, 1):
        for seed in (101, 202, 152973715):
            rows = requests.get(
                url + "search",
                params=dict(models=",".join(meta["models"]), i=i, mode=mode, seed=seed),
            ).json()
            for r in rows:
                key = r["name"] + "_" + str(seed)
                if not (W / "vectors" / f"{key}.npy").exists():
                    key = r["name"] + "_0"
                z = np.load(W / "vectors" / f"{key}.npy", mmap_mode="r")
                ids = [t["i"] for t in r["hits"]]
                assert np.allclose(z[ids] @ z[i], [t["cos"] for t in r["hits"]])
                assert np.array_equal(
                    np.load(W / "ranks" / f"{key}.npy", mmap_mode="r")[mode, i], ids
                )
                n += 1
print(n, errors)
(F / "browser.json").write_text(json.dumps(dict(rank_checks=n, errors=errors)))
