import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from fuse_paths import browser_target

origin, proof = browser_target("entity_dims")
with sync_playwright() as w:
    b = w.chromium.launch(args=["--no-sandbox"])
    p = b.new_page(viewport={"width": 1640, "height": 1120})
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.set_default_timeout(75000)

    def check(fn):
        with p.expect_response("**/api?*") as response:
            fn()
        assert response.value.ok, response.value.text()[:300]
        p.wait_for_function("document.querySelector('#status').textContent.includes('평가 장면')")

    def pick(key, value):
        check(lambda: p.select_option("#" + key, value))

    def shot(name):
        p.screenshot(path=proof / (name + ".png"))
        print(name, p.url)

    check(lambda: p.goto(origin + "?mode=width&stage=fused&count=3&k=B"))
    shot("dimensions")
    query = p.input_value("#entity")
    for mode, n in [
        ("raw", 3),
        ("states", 3),
        ("zero", 4),
        ("final", 4),
        ("drop", 2),
        ("fix", 3),
        ("custom", 15),
    ]:
        pick("mode", mode)
        assert p.locator("article").count() == n and p.input_value("#entity") == query
        print(mode, n)
    pick("mode", "width")
    pick("seed", "101")
    pick("epoch", "37")
    pick("scale", "unit")
    assert "e37" in p.locator("article h3").first.inner_text()
    pick("k", "R")
    pick("stage", "geometry")
    p.click('[data-tab="recon"]')
    assert p.locator(".rec canvas").count() == 8
    shot("roads")
    pick("k", "P")
    pick("stage", "semantic")
    pick("mode", "fix")
    pick("epoch", "best")
    pick("policy", "exclude5")
    shot("poi-fixed")
    assert p.locator(".rec").count() == 3
    for ext in ["png", "csv"]:
        with p.expect_download() as event:
            p.click("#" + ext)
        event.value.save_as(proof / ("fixed." + ext))
        assert (proof / ("fixed." + ext)).stat().st_size > 1000
    link = p.url
    check(lambda: p.goto(link))
    assert p.input_value("#policy") == "exclude5"
    p.click('[data-tab="search"]')
    if p.locator("#query button").count():
        check(lambda: p.locator("#query button").first.click())
    check(lambda: p.click("#map"))
    check(lambda: p.click("#lookup"))
    p.click('[data-tab="dash"]')
    p.wait_for_selector("#studyTable td")
    p.select_option("#curve", "E7-64_202")
    p.select_option("#feature", "geometry")
    assert p.locator("#studyTable tr").count() > 20
    shot("study")
    assert not errors, errors
    print("PASS")
    b.close()
