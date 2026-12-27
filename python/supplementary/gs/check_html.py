import os
from pathlib import Path

from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--no-sandbox", "--disable-gpu"])
    p = b.new_page(viewport={"width": 1440, "height": 920})
    issues = []
    p.on("pageerror", lambda e: issues.append(str(e)))
    p.on("response", lambda r: issues.append(r.url) if r.status >= 400 else None)
    base = "http://127.0.0.1:8907/"
    for url in [
        base + "FINAL_REPORT.html",
        (Path(os.environ["V"]) / "FINAL_REPORT.html").resolve().as_uri(),
    ]:
        p.goto(url)
        p.wait_for_function(
            "document.images.length===10 && Array.from(document.images).every(i=>i.complete && i.naturalWidth>0 && i.src.startsWith('data:'))"
        )
        assert p.locator("h2").count() == 23
        print(
            url,
            p.locator("math").count(),
            p.locator("table").count(),
            p.locator("nav a").count(),
        )
        p.locator("img").first.click()
        assert p.locator("img.big").count() == 1
        p.locator("img").first.click()
        p.evaluate("scrollTo(0,0)")
        p.screenshot(path=str(Path(os.environ["U"]) / "report.png"))
    p.goto(base + "?tab=epoch&q=20&model=Ext&style=ext&seed=202&slider=200")
    p.wait_for_function(
        "document.querySelector('#status').textContent.includes('완료')"
    )
    print(p.locator("#status").text_content())
    assert p.locator("article canvas").count() >= 18
    print(issues)
    assert not issues
    b.close()
