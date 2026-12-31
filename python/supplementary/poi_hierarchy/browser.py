import os
from pathlib import Path

from playwright.sync_api import sync_playwright

base = Path(os.environ["PH"])
with sync_playwright() as pw:
    browser = pw.chromium.launch(args=["--no-sandbox"])
    p = browser.new_page(viewport={"width": 1550, "height": 1100})
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.goto("http://127.0.0.1:8954/")
    p.wait_for_function("rows.length>0", timeout=8000)
    assert "체인화편의점" in p.inner_text("#path") and "유실" in p.inner_text("#compare")
    p.screenshot(path=base / "inspect.png")
    p.locator("#map").click()
    p.click("#clear")
    assert p.locator(".node").count() == 4
    p.locator("[data-toggle]").first.click()
    assert p.locator(".node").count() > 4
    p.locator("#levels button").last.click()
    assert p.locator(".node").count() == 2948
    p.fill("#search", "초등학교")
    p.locator("[data-id]").filter(has_text="초등학교").first.click()
    p.select_option("#cap", "4")
    assert "교육부" in p.inner_text("#capTitle") and "중학교" in p.inner_text("#diff")
    p.select_option("#cap", "5")
    assert "초등학교" in p.inner_text("#capTitle")
    p.click("#clear")
    p.select_option("#filter", "oov")
    assert p.locator(".node").count() == 2
    p.select_option("#unit", "evaluation_obs")
    p.locator("[data-id]").first.click()
    p.wait_for_function("rows.length>0")
    p.screenshot(path=base / "oov.png")
    p.select_option("#filter", "rare")
    assert p.locator(".node").count() == 280
    p.select_option("#cap", "6")
    assert p.locator(".node").count() == 361
    p.click("#clear")
    p.fill("#search", "103001020901")
    p.locator("[data-id]").first.click()
    assert "일반대학원" in p.inner_text("#compare")
    link = p.url
    p.reload()
    p.wait_for_function("rows.length>0")
    assert p.url == link and "일반대학원" in p.inner_text("#compare")
    with p.expect_download() as download:
        p.locator("a[download]").first.click()
    assert download.value.path().stat().st_size > 100000
    print(errors)
    assert not errors
    print("PASS", browser.version)
