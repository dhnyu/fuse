import os
import shutil
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

d = Path(os.environ["T"])
with tempfile.TemporaryDirectory() as temp, sync_playwright() as pw:
    local = Path(temp) / "FINAL_REPORT.html"
    shutil.copy(d / local.name, local)
    b = pw.chromium.launch(args=["--no-sandbox", "--disable-gpu"])
    for url in [local.as_uri(), "http://127.0.0.1:8906/FINAL_REPORT.html"]:
        p = b.new_page(viewport={"width": 1440, "height": 950})
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)
        p.goto(url)
        print(
            url,
            p.locator("table").count(),
            p.locator("img").count(),
            p.locator("h2").count(),
        )
        assert p.evaluate(
            "document.images.length===14 && [...document.images].every(i=>i.src.startsWith('data:image/') && i.naturalWidth>0)"
        )
        assert p.locator("h2").count() == 20
        p.locator("nav a").last.click()
        assert p.url.endswith("#s20")
        p.locator(".zoom").last.click()
        p.wait_for_selector("dialog[open] img")
        p.keyboard.press("Escape")
        p.wait_for_selector("dialog img", state="detached")
        links = p.locator("main a").evaluate_all('a=>a.map(x=>x.getAttribute("href"))')
        for link in links:
            if link.startswith("#"):
                assert p.locator(link).count()
            elif not link.startswith("http"):
                assert (d / link).is_file(), link
        assert not errors, errors
        p.close()
    b.close()
