"""Exercise the live integrated tab, with the same query across the presets."""

import json
from urllib.parse import parse_qs, urlsplit

from fuse_paths import browser_target
from playwright.sync_api import sync_playwright

origin,root=browser_target("spatial_relation")
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--no-sandbox"])
    p = b.new_page(
        viewport={"width": 1710, "height": 1120},
        permissions=["clipboard-write", "clipboard-read"],
    )
    errors = []
    p.on("pageerror", lambda err: (errors.append(str(err)), print(err)))
    p.set_default_timeout(15000)

    def run(fn):
        with p.expect_response(
            lambda r: "/spatial?" in r.url and "stats=" not in r.url
        ) as response:
            fn()
        assert response.value.ok, response.value.text()[:200]
        p.wait_for_function(
            """!document.querySelector('#srAnchor').innerText.includes('계산') && document.querySelector('#srCards canvas')"""
        )
        print(p.inner_text("#srAnchor")[:85])
        assert "오류" not in p.inner_text("#srAnchor")

    def url():
        return parse_qs(urlsplit(p.url).query)

    run(lambda: p.goto(origin+"?tab=relation&srScene=1127&srEntity=844"))
    p.wait_for_selector("#srCity")
    p.screenshot(path=root / "overview.png")
    for j, count in enumerate([4, 3, 3, 4, 2, 2, 3]):
        run(lambda j=j: p.select_option("#srPreset", str(j)))
        assert (
            p.locator("#srCards canvas").count() == count
            and p.input_value("#srEntity") == "844"
        )
        print("preset", j, json.loads(url()["spec"][0]))
        if j == 5:
            for _ in range(2):
                p.click("#srZoom")
            p.screenshot(path=root / "poi.png")
            p.click("#srReset")
    run(lambda: p.locator("#srCards select").first.select_option("4"))
    run(lambda: p.select_option("#srBits", "1"))
    run(lambda: p.select_option("#srBits", "31"))
    for bg in ["LC", "DEM", "벡터"]:
        p.select_option("#srBg", bg)
    for j in range(6):
        p.click("#srL" + str(j))
        p.click("#srL" + str(j))
    p.click("#srLink")
    old = url()
    run(lambda: p.reload())
    assert url() == old
    c = p.locator("#srCards canvas").first
    c.hover()
    p.mouse.wheel(0, -120)
    p.mouse.down()
    p.mouse.move(425, 531, steps=5)
    p.mouse.up()
    run(lambda: c.click(position={"x": 145, "y": 108}))
    for ext in ["Png", "Csv"]:
        with p.expect_download() as d:
            p.click("#sr" + ext)
        assert d.value.path().stat().st_size > 150
    for k in "BRP":
        run(lambda k=k: p.select_option("#srKind", k))
    run(lambda: p.select_option("#srSplit", "evaluation"))
    assert "scn_207b10" in p.inner_text("#srAnchor")
    run(lambda: p.select_option("#srSplit", "training"))
    p.fill("#srScene", "scn_0001e1ea41cf9fe111b1ca35")
    p.fill("#srEntity", "POI010000006K4H18")
    run(lambda: p.click("#srGo"))
    assert p.input_value("#srEntity") == "908"
    run(lambda: p.locator("#srExamples button").first.click())
    run(lambda: p.select_option("#srPreset", "0"))
    p.evaluate("window.scrollTo(0,0)")
    p.screenshot(path=root / "hub.png")
    run(lambda: p.locator("#srExamples button").last.click())
    p.fill("#srScene", "5")
    p.click("#srGo")
    p.wait_for_function(
        "document.querySelector('#srAnchor').innerText.includes('없는 장면')"
    )
    p.click("[data-tab=search]")
    p.wait_for_selector("#work article")
    assert not errors, errors
    print("PASS")
