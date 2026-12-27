"""Playwright exercises real maps, URL state, ranked scores and playback."""

import os
from pathlib import Path

import numpy as np
from playwright.sync_api import sync_playwright

out = Path(os.environ["OUT"])
base = "http://127.0.0.1:8911/"
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--no-sandbox", "--disable-gpu"])
    p = b.new_page(viewport={"width": 1540, "height": 1080})
    errors = []
    p.on("pageerror", lambda x: errors.append(str(x)))

    def ready():
        p.wait_for_function(
            'document.querySelector("#status").textContent.startsWith("완료")',
            timeout=30000,
        )
        assert not errors, errors

    def at(key, a):
        p.evaluate(
            '(x)=>{let el=document.getElementById(x[0]);el.value=x[1];el.dispatchEvent(new Event("change"))}',
            [key, str(a)],
        )
        ready()

    p.goto(base + "?tab=epoch&q=20&slider=5&pinretrieval=0")
    ready()
    assert p.locator("#now").inner_text() == "E5"
    p.screenshot(path=str(out / "epoch.png"))
    for i in range(12):
        at("mode", p.locator("#mode option").nth(i).text_content())
        assert p.evaluate(
            'new Set(document.querySelector("article canvas").getContext("2d").getImageData(0,0,500,500).data).size>10'
        )
    p.check("#rel")
    at("op", 50)
    p.uncheck("#type1")
    p.check("#type1")
    p.locator("figure canvas").first.click()
    assert p.locator("dialog").is_visible()
    p.keyboard.press("Escape")
    at("model", "FM1")
    assert int(p.locator("#slider").get_attribute("max")) <= 119
    p.locator("#slider").focus()
    p.keyboard.press("ArrowRight")
    ready()
    assert p.locator("#now").inner_text() == "E6"
    at("step", 2)
    p.click("#next")
    ready()
    assert p.locator("#now").inner_text() == "E8"
    p.click("#prev")
    ready()
    at("speed", 0.5)
    p.click("#play")
    p.wait_for_function("Number(document.querySelector('#slider').value)>=8")
    p.click("#play")
    ready()
    p.check("#multi")
    ready()
    at("more", "2,3")
    assert p.locator("article").count() >= 5
    at("metric", "turnover")
    p.locator("#plot").click(position={"x": 110, "y": 25})
    ready()
    at("nl", 0)
    at("k", 10)
    assert p.locator("article").first.locator("figure").count() == 11
    at("q", p.evaluate("meta.ids[8999]"))
    assert "#8999" in p.locator("#status").inner_text()
    p.click("#random")
    ready()
    val = p.locator("#q").input_value()
    p.reload()
    ready()
    assert val == p.locator("#q").input_value()
    p.goto(base + "?tab=compare&q=20&extra0=1,5&extra1=3")
    ready()
    p.uncheck("#refGS2")
    ready()
    p.check("#refGS2")
    ready()
    at("mode", "벡터 + LC")
    p.screenshot(path=str(out / "compare.png"))
    url = base + "rows?q=20&list=FM0:5,FM1:3&mode=1&k=5"
    for a in p.request.get(url).json():
        r = np.load(out / "main" / a["m"] / ("r%d.npz" % a["e"]))
        assert [t["i"] for t in a["items"]] == r["id"][1, 20, :5].tolist()
        assert [t["cos"] for t in a["items"]] == r["score"][1, 20, :5].tolist()
    print(
        "OK",
        p.evaluate("Object.values(meta.history).map(a=>a.length)"),
        p.locator("article").count(),
        errors,
    )
    assert not errors
    if p.evaluate("meta.history.FM0.length===201 && meta.history.FM1.length===120"):
        p.goto(base + "?tab=epoch&q=20&slider=200&all=1&multi=1")
        ready()
        assert p.locator("article").count() == 321
        assert p.locator("#now").inner_text() == "E200"
        last = p.locator("article").last.locator("canvas").last
        last.scroll_into_view_if_needed()
        p.wait_for_function(
            "Array.from(document.querySelectorAll('article canvas')).at(-1).onclick!==null"
        )
        assert not errors
    b.close()
