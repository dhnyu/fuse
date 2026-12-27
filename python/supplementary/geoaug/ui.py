from playwright.sync_api import sync_playwright
from bank import A, T
import sys

url = "http://127.0.0.1:8906/"
with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--no-sandbox", "--disable-gpu"])
    p = b.new_page(viewport={"width": 1560, "height": 940}, device_scale_factor=1.4)
    errors = []
    p.on("console", lambda m: print(m.text, flush=True) if m.type == "error" else None)
    p.on("pageerror", lambda e: errors.append(str(e)))
    p.on("response", lambda r: errors.append(r.url) if r.status >= 400 else None)

    def ready():
        p.wait_for_function(
            "document.querySelector('#status').textContent.startsWith('완료')",
            timeout=30000,
        )
        assert not errors, errors

    def visit(q):
        p.goto("about:blank")
        p.goto(url + q)
        ready()

    def click(k):
        p.click("#" + k)
        ready()

    def select(k, v):
        p.select_option("#" + k, str(v))
        ready()

    def capture(k):
        p.locator("#board").screenshot(path=T / "figures" / (k + ".jpg"), quality=92)

    visit("?tab=epoch&q=20")
    print("opened", flush=True)
    p.screenshot(path=A / "inspect.png")
    for key in ["forward", "back", "next", "prev", "random", "p", "p"]:
        click(key)
    p.fill("#q", "8999")
    click("go")
    p.locator("#slider").fill("84")
    ready()
    assert p.inner_text("#current") == "E84"
    click("play")
    p.wait_for_timeout(1400)
    click("play")
    assert p.inner_text("#current") != "E84"
    p.locator("#curve").click()
    ready()
    select("step", "5")
    click("pins")
    p.fill("#list", "1,2,3")
    click("apply")
    assert p.locator("article").count() == 3
    click("models")
    click("all")
    select("n", 10)
    select("mode", 0)
    select("cp", "0")
    select("cp", "200")
    select("cp", "best")
    click("aug")
    select("d", 10)
    click("inflow")
    assert p.locator("article").count() == 9
    if "final" in sys.argv:
        click("epoch")
        select("step", 1)
        click("pins")
        for seed in [152973715, 101, 202]:
            select("seed", seed)
            for m in ["G3", "G5", "G6", "G7", "G8", "G9", "G10"]:
                select("model", m)
                p.locator("#slider").fill("199")
                ready()
                assert "Final" in p.inner_text("#board")
        p.reload()
        ready()
        assert p.inner_text("#current") == "E199"
        visit("?tab=epoch&q=20&model=G5&list=0,1,5,10,20,50,100,150,200")
        capture("epochs")
        visit("?tab=models&q=20&models=FM,G0,G0-equal,G1,G3-Init,G3,G5,G6,G7,G8,G9,G10")
        capture("models")
        import pandas as pd

        for r in pd.read_csv(T / "cases.csv").itertuples():
            visit(f"?tab=models&q={r.row}&models=G0-equal,G3-Init,G3,G5")
            capture(r.case)
        visit("?tab=aug&q=20&d=15")
        capture("views")
        from PIL import Image

        imgs = []
        for d in [5, 10, 15, 20]:
            visit(f"?tab=aug&q=20&d={d}&family=A3")
            name = A / f"rot{d}.png"
            p.locator("#board").screenshot(path=name)
            imgs.append(Image.open(name).convert("RGB"))
        w, h = imgs[0].size
        canvas = Image.new("RGB", (w, h * 4))
        for i, v in enumerate(imgs):
            canvas.paste(v, (0, i * h))
        canvas.save(T / "figures/strength.jpg", quality=92)
    assert not errors, errors
    print("OK")
    b.close()
