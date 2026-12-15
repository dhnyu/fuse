"""Validate both stored Top-10 arrays, browser bindings and native maps."""

from supplementary.fm_sum import *
from playwright.sync_api import sync_playwright
from PIL import Image, ImageDraw, ImageFont
import sys, io

out = ROOT / "inspector_bundle"
ret = ROOT / "retrieval"
ids = read(ret / "scene_ids.json")
xy = np.load(ret / "centres.npy")
cfg = read(out / "comparison.json")
modes = ["standard", "nonlocal"]
names = cfg["models"]
assert names == ["FM", "FM-Sum"]
ranks = {}
scores = {}
dt = np.dtype(
    {
        "names": ["candidate", "cosine", "distance"],
        "formats": ["<u2", "<f4", "<f8"],
        "offsets": [0, 4, 8],
        "itemsize": 24,
    }
)
for mode in modes:
    a = np.concatenate(
        [np.fromfile(out / s["path"], dtype=dt).reshape(100, 2, 10) for s in cfg["shards"][mode]]
    )
    for j, m in enumerate(names):
        top = np.load(ret / f"{m}_{mode}_top100.npy")[:, :10]
        ranks[m, mode] = top
        scores[m] = np.load(ret / f"{m}_cosines.npy", mmap_mode="r")
        assert np.array_equal(top + 1, a["candidate"][:, j])
        np.testing.assert_allclose(a["cosine"][:, j], scores[m][np.arange(9000)[:, None], top])
        np.testing.assert_allclose(a["distance"][:, j], np.linalg.norm(xy[:, None] - xy[top], axis=2))
url = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:18808/"
dest = ROOT / "examples"
dest.mkdir(exist_ok=True)
errors = []
cases = []
with sync_playwright() as p:
    b = p.chromium.launch(headless=True, args=["--no-sandbox"])
    page = b.new_page(viewport=dict(width=1820, height=1200), device_scale_factor=2)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("pageerror", lambda e: print("page error", e, flush=True))
    page.on(
        "response", lambda r: print("HTTP error", r.status, r.url, flush=True) if r.status >= 400 else None
    )

    def check(q, mode, k):
        page.wait_for_function(
            "([q,m,n])=>window.comparisonState?.ready&&(!q||comparisonState.query===q)&&comparisonState.mode===m&&comparisonState.items.length===n",
            arg=[q, mode, 1 + 2 * k],
            timeout=90000,
        )
        state = page.evaluate("comparisonState")
        i = state["query"] - 1
        assert (
            state["items"][0]["gallery_scene_id"] == ids[i]
            and page.locator(".countLabel").count() == 2 * k + 1
        )
        for a in state["items"][1:]:
            m = a["model"]
            j = ranks[m, mode][i, a["rank"] - 1]
            assert a["gallery_scene_id"] == ids[j] and abs(a["similarity"] - scores[m][i, j]) < 2e-6
        return state

    page.goto(url, timeout=90000)
    check(1, "standard", 5)
    page.select_option("#mode", "nonlocal")
    check(1, "nonlocal", 5)
    page.fill("#search", ids[-1])
    page.click("#searchGo")
    check(9000, "nonlocal", 5)
    page.click("#mapPanel summary")
    page.locator("#picker").click(position={"x": 220, "y": 200})
    page.wait_for_function("comparisonState.query!==9000 && comparisonState.ready")
    check(None, "nonlocal", 5)
    page.click("#mapPanel summary")
    page.select_option("#matrixK", "1")
    check(None, "nonlocal", 1)
    page.locator("#descriptorPanel").evaluate("e=>e.open=true")
    page.wait_for_function('document.querySelectorAll("[data-descriptor]").length===22', timeout=60000)
    page.locator("#descriptorPanel").evaluate("e=>e.open=false")
    leg = b.new_page()
    leg.goto(url + "legends.html")
    assert leg.locator("main section").count() >= 4
    summary = b.new_page()
    summary.goto(url + "figures.html", timeout=90000)
    assert summary.locator("table").count() >= 7 and summary.evaluate(
        "Array.from(document.images).every(i=>i.naturalWidth>0)"
    )
    if len(sys.argv) == 1:
        font = ImageFont.truetype("DejaVuSans.ttf", 28)
        for mode in modes:
            page.select_option("#mode", mode)
            check(None, mode, 1)
            for num, case in enumerate(read(out / "review_cohort.json")):
                page.evaluate("go", case["query"])
                state = check(case["query"], mode, 1)
                tiles = [
                    Image.open(
                        io.BytesIO(
                            page.locator("#comparison>.column")
                            .nth(i)
                            .locator(".composite-map")
                            .screenshot()
                        )
                    ).convert("RGB")
                    for i in range(3)
                ]
                size = max(t.width for t in tiles)
                canvas = Image.new("RGB", (size * 3, size + 175), "white")
                draw = ImageDraw.Draw(canvas)
                draw.text((10, 8), case["label"] + " | " + mode, font=font, fill="black")
                for i, (tile, item) in enumerate(zip(tiles, state["items"])):
                    draw.text(
                        (size * i + 10, 52),
                        "Query"
                        if i == 0
                        else f"{item['model']} rank 1 · cos {item['similarity']:.4f} · {item['geographic_distance_m'] / 1000:.2f} km",
                        font=font,
                        fill="black",
                    )
                    draw.text((size * i + 10, 97), item["gallery_scene_id"], font=font, fill="black")
                    canvas.paste(tile.resize((size, size)), (size * i, 175))
                file = dest / f"{mode}_{num + 1:02d}.png"
                canvas.save(file, dpi=(300, 300))
                cases.append(dict(case=case, mode=mode, path=str(file), items=state["items"]))
    b.close()
assert not errors, errors
write(
    ROOT / ("public.json" if len(sys.argv) > 1 else "local.json"),
    dict(status="PASS", url=url, cases=cases, all_top10_slots=360000, errors=errors),
)
