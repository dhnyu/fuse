from playwright.sync_api import sync_playwright
from scene import U

url = "http://127.0.0.1:8907/"
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--no-sandbox", "--disable-gpu"])
    p = b.new_page(viewport={"width": 1560, "height": 970})
    errors = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)

    def ready():
        p.wait_for_function(
            "document.querySelector('#status').textContent.includes('완료')",
            timeout=20000,
        )
        assert p.locator("article canvas").count() > 0
        print(p.url[:120], p.locator("article").count(), errors, flush=True)

    try:
        p.goto(url + "?tab=epoch&q=20&model=A")
        ready()
        p.locator("#slider").fill("37")
        ready()
        p.select_option("#model", "Dp")
        ready()
        p.click("#play")
        p.wait_for_timeout(1650)
        p.click("#play")
        ready()
        assert int(p.input_value("#slider")) > 37
        p.fill("#list", "0,11,60,123,200")
        p.click("#apply")
        ready()
        p.click("#models")
        ready()
        p.select_option("#cp", "semantic")
        ready()
        p.select_option("#n", "10")
        ready()
        p.select_option("#mode", "0")
        ready()
        p.fill("#q", "33")
        p.click("#go")
        ready()
        p.select_option("#style", "0")
        ready()
        p.select_option("#filter", "0")
        ready()
        p.select_option("#filter", "all")
        ready()
        p.click("#weight")
        ready()
        p.locator("#w").fill("0.75")
        ready()
        p.select_option("#wm", "Dp")
        ready()
        p.click("#perturb")
        ready()
        p.select_option("#pm", "B")
        ready()
        p.screenshot(path=str(U / "inspect.png"))
        print(p.locator("#ablate").text_content())
        assert not errors
    finally:
        print(errors, p.locator("#bad").text_content())
        b.close()
