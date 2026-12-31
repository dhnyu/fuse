"""Check the rendered cells against the independent per-object CSV summaries."""

import os
from pathlib import Path

import numpy as np
import pandas as pd
from graph import root
from playwright.sync_api import sync_playwright

file = Path("reports", os.environ["DOC"] + ".html").resolve()
with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox"])
    p = browser.new_page(viewport={"width": 1440, "height": 960})
    p.goto(file.as_uri())
    p.wait_for_function(
        "Array.from(document.images).every(a=>a.complete && a.naturalWidth>0)"
    )
    print(p.title(), p.locator("table").count(), p.locator("img").count())
    assert p.locator("img").count() == 7
    assert p.locator("table").count() >= 18
    assert "검토 중" not in p.inner_text("body")
    tables = p.eval_on_selector_all(
        "table",
        """ts=>ts.map(t=>Array.from(t.rows,r=>Array.from(r.cells,c=>c.innerText.trim())))""",
    )

    def find(name):
        return next(t[1:] for t in tables if name in t[0])

    def values(name, col):
        return np.array([float(r[col].replace(",", "")) for r in find(name)])

    assert len(find("신규")) == 3
    assert np.allclose(np.cumsum(values("신규", 1)), values("신규", 2), atol=0.002)
    assert np.array_equal(
        values("내부POI→도로%", 1), pd.read_csv(root / "cost.csv").edges
    )
    acc = pd.read_csv(root / "access.csv").query('group=="in"')
    assert np.allclose(values("도로1", 1), acc.h1R, atol=0.00051)
    assert np.allclose(values("도로1", 6), acc.h3other, atol=0.00051)
    assert np.allclose(
        values("공유율", 5), pd.read_csv(root / "overlap.csv").ratio, atol=0.000051
    )
    p.screenshot(path=root / "report.png")
    print("PASS")
