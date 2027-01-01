import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from fuse_paths import browser_target

origin, proof = browser_target("entity_ae")
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--no-sandbox"])
    p = b.new_page(
        viewport={"width": 1500, "height": 980}, permissions=["clipboard-write", "clipboard-read"]
    )
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))

    def loaded(fn):
        with p.expect_response("**/api?*") as r:
            fn()
        assert r.value.ok, r.value.text()[:200]
        p.wait_for_function("document.querySelector('#status').textContent.includes('평가 장면')")

    def click(s):
        p.locator(s).click()

    def select(s, v):
        loaded(lambda: p.select_option("#" + s, v))

    def shot(n):
        p.screenshot(path=proof / (n + ".png"))
        print(n, p.url)

    loaded(lambda: p.goto(origin + ""))
    assert p.locator("article").count() == 11
    shot("search")
    q = p.input_value("#entity")
    select("stage", "geometry")
    select("count", "3")
    assert p.input_value("#entity") == q
    loaded(lambda: click("#lookup"))
    loaded(lambda: click("#finder button:first-of-type"))
    loaded(lambda: click("#map"))
    loaded(lambda: click("#random"))
    loaded(lambda: click("#none"))
    for key in ["E3", "E4", "E5"]:
        loaded(lambda key=key: click('input[value="' + key + '"]'))
    select("epoch", "15")
    click('[data-tab="recon"]')
    assert p.locator(".rec").count() == 3
    shot("recon")
    for ext in ["png", "csv"]:
        with p.expect_download() as event:
            click("#" + ext)
        file = proof / ("export." + ext)
        event.value.save_as(file)
        assert file.stat().st_size > 2000
    click("#share")
    link = p.evaluate("navigator.clipboard.readText()")
    assert link == p.url
    loaded(lambda: p.goto("about:blank") or p.goto(link))
    assert p.locator(".rec").count() == 3
    click('[data-tab="search"]')
    select("epoch", "best")
    loaded(lambda: click("#all"))
    select("k", "R")
    shot("road")
    select("stage", "context")
    assert p.locator("article").count() == 4
    select("stage", "semantic")
    select("k", "P")
    shot("poi")
    assert p.locator('#stage option[value="geometry"]').is_disabled()
    loaded(lambda: p.locator(".hit button").first.click())
    select("stage", "environment")
    select("stage", "position")
    click('[data-tab="dash"]')
    p.wait_for_selector("#pt td")
    shot("dashboard")
    p.select_option("#layer", "geometry")
    assert p.locator("#pt tr").count() > 15
    print(errors)
    assert not errors
    print("PASS")
    b.close()
