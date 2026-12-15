"""§4.3 selected geographic examples on separate UMAP coordinates."""

from supplementary.fm_sum import *
import pandas as pd, matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image

cases = read(ROOT / "local.json")["cases"]
cohort = read(ROOT / "inspector_bundle/review_cohort.json")
for m in ["FM", "FM-Sum"]:
    base = ROOT / "space" / m
    t = pd.read_parquet(base / "umap/umap_coordinates.parquet")
    fig = plt.figure(figsize=(130 / 25.4, 135 / 25.4), layout="constrained")
    grid = fig.add_gridspec(4, 4)
    for i in range(2):
        a = fig.add_subplot(grid[0:2, i * 2 : i * 2 + 2])
        a.scatter(t.UMAP_1, t.UMAP_2, s=0.55, c=t[["R", "G", "B"]].values / 255, linewidth=0)
        a.set_title(m + " · " + ["Geographic cases", "Retrieval extremes"][i], fontsize=7)
        a.set_aspect("equal")
        a.tick_params(labelsize=6)
        for j, case in enumerate(cohort):
            if (j >= 9) != bool(i):
                continue
            row = t.iloc[case["query"] - 1]
            assert row.scene_id == case["scene_id"]
            a.annotate(
                str(j + 1),
                (row.UMAP_1, row.UMAP_2),
                fontsize=6,
                bbox=dict(boxstyle="circle,pad=.12", fc="white", ec="#253e52", lw=0.45),
            )
    for j, k in enumerate([0, 1, 2, 6, 9, 10, 11, 12]):
        a = fig.add_subplot(grid[2 + j // 4, j % 4])
        case = cases[k]
        im = Image.open(case["path"])
        side = im.width // 3
        a.imshow(im.crop((0, 175, side, 175 + side)))
        a.set_axis_off()
        a.set_title(f"{k + 1} · {case['case']['query']}", fontsize=7)
    fig.savefig(base / "representative_scenes.png", dpi=450)
    plt.close(fig)
out = ROOT / "inspector_bundle"
links = ""
for m in ["FM", "FM-Sum"]:
    f = out / "plots" / f"{m}_examples.png"
    if not f.exists():
        f.symlink_to(ROOT / "space" / m / "representative_scenes.png")
    links += f'<a href="plots/{f.name}">{m} · UMAP and examples</a> &nbsp; '
if not (out / "examples").exists():
    (out / "examples").symlink_to(ROOT / "examples", target_is_directory=True)
p = out / "figures.html"
s = p.read_text()
if "UMAP and examples" not in s:
    s = s.replace("<h2>Cases", links + "<h2>Cases")
    for i, case in enumerate(cohort, 1):
        for mode in ["standard", "nonlocal"]:
            a = f'<a href="./?query={case["query"]}&mode={mode}&k=5">{mode}</a>'
            s = s.replace(a, a + f' <a href="examples/{mode}_{i:02d}.png">[PNG]</a>')
    p.write_text(s)
