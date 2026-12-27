import sys

from playwright.sync_api import sync_playwright
from run_obj import X

url = "http://127.0.0.1:8908/"
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--no-sandbox", "--disable-gpu"])
    p = b.new_page(viewport={"width": 1560, "height": 950})
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)

    def ready():
        p.wait_for_timeout(140)
        print(p.locator("#bad").inner_text(), errors, flush=True)
        p.wait_for_function(
            "document.querySelector('#status').textContent.includes('완료')",
            timeout=15000,
        )
        assert p.locator("article canvas").count() > 0
        print(p.url[:100], p.locator("article").count(), flush=True)

    p.goto(url + "?tab=epoch&q=20&model=O1")
    ready()
    p.locator("#slider").fill("37")
    ready()
    p.select_option("#model", "O2")
    ready()
    p.click("#play")
    p.wait_for_timeout(1650)
    p.click("#play")
    ready()
    assert int(p.input_value("#slider")) > 37
    p.fill("#list", "0,11,60,123,200")
    p.click("#apply")
    ready()
    p.check("#multi")
    ready()
    assert p.locator("article").count() == 9
    p.click("#models")
    ready()
    p.select_option("#n", "10")
    p.select_option("#mode", "0")
    p.select_option("#cp", "geometry")
    p.click("#all")
    ready()
    p.fill("#q", "8731")
    p.click("#go")
    ready()
    p.select_option("#style", "2")
    p.select_option("#filter", "48")
    ready()
    p.select_option("#filter", "all")
    p.select_option("#style", "all")
    p.click("#rel")
    ready()
    p.select_option("#model", "O4")
    p.select_option("#live", "1")
    ready()
    p.screenshot(path=X / "relations.png")
    p.click("#lookup")
    ready()
    p.select_option("#typ", "2")
    p.select_option("#cat", "4")
    ready()
    p.screenshot(path=X / "lookup.png")
    if "full" in sys.argv:
        for s in ["101", "202"]:
            p.goto(url + "?tab=epoch&multi=1&slider=199&seed=" + s + "&q=8999")
            ready()
        p.goto(url + "FINAL_REPORT.html")
        print(p.evaluate("Array.from(document.images,x=>x.naturalWidth)"))
        assert p.evaluate(
            "document.images.length>8 && Array.from(document.images).every(x=>x.naturalWidth>100)"
        )
        p.screenshot(path=X / "report.png")
    assert not errors, errors
    b.close()
