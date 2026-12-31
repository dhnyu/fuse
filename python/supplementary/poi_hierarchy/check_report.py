import os
from pathlib import Path

import pandas as pd
from playwright.sync_api import sync_playwright

name = os.environ["TITLE"]
html = Path("reports", name + ".html").resolve()
folder = html.with_name(name + "_files")
original = pd.read_csv(folder / "classification.csv", dtype=str, keep_default_na=False)
assert len(original) == 2329 and original["실제입력코드"].is_unique
assert original["학습원천"].astype(int).sum() == 1573538
assert original["평가관측"].astype(int).sum() == 5763072
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--no-sandbox"])
    p = b.new_page()
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto(html.as_uri())
    print(p.locator("table").count(), p.locator("math").count())
    assert not p.locator("body").inner_text().count("@examples")
    for href in p.locator("a").evaluate_all("els=>els.map(a=>a.getAttribute('href'))"):
        if href and not href.startswith(("http", "#")):
            assert (html.parent / href).is_file(), href
    p.goto((folder / "classification.html").as_uri())
    print(errors, p.inner_text("#num"))
    assert "2948" in p.inner_text("#num")
    p.get_by_text("모두 펼치기").click()
    assert p.locator("details[open]").count() > 500
    p.get_by_text("전체 표", exact=True).click()
    assert p.locator("tr").count() == 2330
    p.fill("#find", "체인화편의점")
    assert "203046020000" in p.inner_text("#view")
    p.get_by_text("경로 트리").click()
    assert "상호명" in p.inner_text("#view")
    assert not errors
    print("PASS")
