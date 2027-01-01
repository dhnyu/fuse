import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from fuse_paths import browser_target

origin, dest = browser_target("context_ae")
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--no-sandbox"])
    p = b.new_page(
        viewport={"width": 1790, "height": 1260},
        permissions=["clipboard-write", "clipboard-read"],
    )
    p.set_default_timeout(120000)
    errors = []
    p.on("pageerror", lambda err: (print(err), errors.append(str(err))))

    def run(fn):
        with p.expect_response(
            lambda r: "/context?" in r.url and "panels=" in r.url
        ) as response:
            fn()
        r = response.value
        assert r.ok, r.text()[:100]
        p.wait_for_function(
            "!document.querySelector('#cxMsg').innerText.includes('추론 중') && document.querySelector('#cxCards canvas')"
        )
        z = r.json()
        print(p.inner_text("#cxMsg")[:67], len(z["panels"]), flush=True)
        return z

    def click(id):
        return run(lambda: p.click("#cx" + id))

    def choose(id, n):
        return run(lambda: p.select_option("#cx" + id, index=n))

    url = origin + "?tab=context"
    first = run(lambda: p.goto(url))
    for i, count in enumerate([4, 5, 5, 4, 4, 4]):
        v = first if not i else choose("preset", i)
        assert v["q"] == first["q"] and len(v["panels"]) == count
        if i == 0:
            p.screenshot(path=dest / "overview.png")
    choose("kind", 0)
    choose("kind", 1)
    choose("split", 0)
    click("Random")
    choose("split", 1)
    choose("split", 2)
    choose("preset", 0)
    for index in [1, 2, 3, 4, 5, 0]:
        v = run(lambda index=index: p.locator("#cxExamples button").nth(index).click())
        print(v["maps"][v["panels"][0]["map"]]["title"])
    v = choose("policy", 1)
    p.locator("#cxCards article details summary").first.click()
    p.screenshot(path=dest / "prediction.png")
    assert v["n"] >= 1
    a = run(lambda: p.locator("#cxCards [data-pair]").nth(1).click())
    assert all("second" in t for t in a["panels"])
    print("PAIR", [(q["stage"], q["cos"]) for q in a["panels"]])
    p.screenshot(path=dest / "pair.png")
    p.fill("#cxsecond", "")
    for i in (1, 2):
        choose("mode", i)
    p.locator("#cxCards article details summary").nth(1).click()
    if p.locator("#cxCards [data-removeid]").count():
        v = run(lambda: p.locator("#cxCards [data-removeid]").first.click())
        assert any(d["removed"] >= 0 for d in v["pred"].values())
    choose("policy", 0)
    v = run(
        lambda: p.locator("#cxCards canvas").first.click(
            position={
                "x": p.locator("#cxCards canvas").first.bounding_box()["width"] / 2,
                "y": p.locator("#cxCards canvas").first.bounding_box()["height"] / 2,
            }
        )
    )
    p.fill("#cxsource", v["maps"][v["panels"][0]["map"]]["source"])
    click("Go")
    click("masked")
    click("norm")
    choose("bg", 1)
    choose("bg", 2)
    choose("radius", 0)
    p.select_option("#cxhop", "3")
    p.select_option("#cxhead", "4")
    p.select_option("#cxlayer", "3")
    p.select_option("#cxpreset", index=6)
    p.select_option("#cxrun0", "C5-3L_4_3_1_101_all")
    p.select_option("#cxep0", "21")
    p.select_option("#cxrep0", "c")
    v = click("Apply")
    assert not v["full"] and v["panels"][0]["epoch"] == 21
    old = p.url
    v2 = run(lambda: p.goto(old))
    assert v2["q"] == v["q"] and v2["panels"] == v["panels"]
    for file in ["Png", "Csv"]:
        with p.expect_download() as d:
            p.click("#cx" + file)
        d.value.save_as(dest / d.value.suggested_filename)
        assert (dest / d.value.suggested_filename).stat().st_size > 50
    p.click("#cxStats summary")
    p.wait_for_selector("#cxCurve")
    p.locator("#cxCurve").scroll_into_view_if_needed()
    p.screenshot(path=dest / "dashboard.png")
    p.click("#srTab")
    p.wait_for_selector("#srCards canvas")
    p.click("#cxTab")
    assert not errors, errors
    print("PASS")
    b.close()
