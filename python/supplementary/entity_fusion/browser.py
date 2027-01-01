import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from fuse_paths import browser_target

origin, proof = browser_target("entity_fusion")
with sync_playwright() as w:
    b = w.chromium.launch(args=["--no-sandbox"])
    p = b.new_page(
        viewport={"width": 1860, "height": 1220}, permissions=["clipboard-write", "clipboard-read"]
    )
    p.set_default_timeout(90000)
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))

    def loaded(fn):
        with p.expect_response("**/api?*") as resp:
            fn()
        assert resp.value.ok, resp.value.text()[:250]
        p.wait_for_function("document.querySelector('#status').textContent.includes('평가 장면')")

    def select(key, val):
        loaded(lambda: p.select_option("#" + key, val))

    def click(s):
        loaded(lambda: p.locator(s).first.click())

    def shot(label):
        if label in ("building", "road"):
            # Show the two documented ranks and the corresponding GS and Fused top hits.
            geo, sem = (2, 5) if label == "building" else (4, 1)
            css = f"""
            #cards article:not(:nth-child(2),:nth-child(3),:nth-child(4),:nth-child(8)) {{display:none}}
            article:nth-child(2) .hit:not(:nth-child({geo + 1})),
            article:nth-child(3) .hit:not(:nth-child({sem + 1})),
            article:nth-child(4) .hit:not(:nth-child(2)),
            article:nth-child(8) .hit:not(:nth-child(2)) {{display:none}}
            """
            p.screenshot(path=proof / (label + ".png"), style=css)
        else:
            p.screenshot(path=proof / (label + ".png"))
        print(label, p.url[:110])

    loaded(lambda: p.goto(origin + "?mode=auditFlow&k=B&count=5"))
    click("#buildingCase")
    assert p.locator("article").count() == 8
    assert p.evaluate("result.results[1].neighbors[1].row") == 2463161
    assert p.evaluate("result.results[2].neighbors[4].row") == 1005673
    shot("building")
    click("#roadCase")
    assert p.evaluate("result.results[1].neighbors[3].row") == 157312
    assert p.evaluate("result.results[2].neighbors[0].row") == 221634
    shot("road")
    key = p.input_value("#entity")
    for mode, n in [
        ("auditInit", 3),
        ("auditDrop", 4),
        ("auditDims", 4),
        ("auditPair", 4),
        ("auditCustom", 2),
    ]:
        select("mode", mode)
        assert p.locator("article").count() == n and p.input_value("#entity") == key
        print(mode, n)
    click("#addPanel")
    for role, x in [
        ("who", "E8-48"),
        ("representation", "normalized"),
        ("panelSeed", "202"),
        ("moment", "24"),
    ]:
        loaded(lambda role=role, x=x: p.locator("." + role).first.select_option(x))
    assert "E8-48" in p.locator("article h3").first.inner_text()
    p.click("#share")
    link = p.evaluate("navigator.clipboard.readText()")
    loaded(lambda: p.goto(link))
    assert p.locator(".moment").first.input_value() == "24"
    assert p.input_value("#entity") == key
    for ext in ("png", "csv"):
        with p.expect_download() as file:
            p.click("#" + ext)
        target = proof / ("compare." + ext)
        file.value.save_as(target)
        assert target.stat().st_size > 2000
    select("mode", "auditDims")
    select("seed", "101")
    select("epoch", "0")
    select("epoch", "60")
    select("epoch", "best")
    select("scale", "unit")
    select("count", "3")
    click("#map")
    click("#lookup")
    click("#finder button:first-of-type")
    if p.locator("#query button").count():
        click("#query button")
    click("#random")
    select("k", "P")
    count = p.evaluate("result.n")
    select("policy", "exclude5")
    assert p.evaluate("result.n") <= count
    select("policy", "exclude6")
    select("mode", "auditInit")
    select("auditModel", "E8-112")
    select("auditStage", "normalized")
    p.click('[data-tab="recon"]')
    assert p.locator(".rec").count() == 2
    shot("poi")
    p.click('[data-tab="search"]')
    select("mode", "auditDrop")
    shot("comparison")
    p.click('[data-tab="dash"]')
    p.wait_for_selector("#paretoRows td")
    for key, val in [
        ("runPart", "E8-48_202"),
        ("entityPart", "P"),
        ("sourcePart", "evaluation"),
        ("statePart", "final"),
        ("seedPart", "202"),
    ]:
        p.select_option("#" + key, val)
    assert p.locator("#auditRows tr").count() > 25
    shot("dashboard")
    assert not errors, errors
    print("PASS")
    b.close()
