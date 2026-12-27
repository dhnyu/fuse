"""Use the exact browser renderer, stored gallery indices and full-gallery ranks."""

import base64
import os
from pathlib import Path

import numpy as np
import pandas as pd
from playwright.sync_api import sync_playwright

out = Path(os.environ["OUT"])
report = Path(os.environ["REPORT"])
folder = report / "figures"
folder.mkdir(exist_ok=True)
js = """async rows=>{
const c=document.createElement('canvas'),m=document.createElement('canvas');
const w=302,h=368
c.width=6*w;c.height=h*rows.length;m.width=m.height=500
let ctx=c.getContext('2d')
ctx.fillStyle='white';ctx.fillRect(0,0,c.width,c.height)
for(let [i,row] of rows.entries()){
 $('mode').selectedIndex=row.mode;$('rel').checked=row.relative;$('op').value=78
 let y=i*h
 ctx.fillStyle='#113944';ctx.font='bold 22px sans-serif'
 ctx.fillText(row.name,7,y+25)
 let data=await Promise.all(row.ids.map(tile))
 for(let [j,z] of data.entries()){
   map(m,z)
   let x=j*w+6
   ctx.drawImage(m,x,y+34,290,290)
   ctx.fillStyle='#163643';ctx.font='18px sans-serif';ctx.fillText(row.notes[j],x,y+349)
 }
}
return c.toDataURL('image/png').split(',')[1]
}"""


def panel(name, lines):
    data = []
    for q, label, mode in lines:
        if label.startswith(("FM0-", "FM1-")):
            model, e = label.split("-")
            path = out / "main" / model / f"r{e}.npz"
        else:
            path = out / f"{label}.npz"
        with np.load(path) as r:
            ids = [q] + r["id"][1, q, :5].tolist()
            notes = [f"Query #{q}"] + [
                f"{j + 1}  #{i}   {s:.4f}   {d / 1000:.1f} km"
                for j, (i, s, d) in enumerate(
                    zip(ids[1:], r["score"][1, q], r["distance"][1, q])
                )
            ]
        caption = {
            0: "Vector",
            6: "Categories",
            7: "Land cover",
            8: "DEM (0–600 m)",
            10: "Vector + LC",
            11: "Vector + local relief",
        }[mode]
        if label.startswith(("FM0-", "FM1-")):
            label = label.replace("-", " E")
        data.append(
            dict(
                ids=ids,
                notes=notes,
                name=f"{label}    /    {caption}",
                mode=mode,
                relative=mode == 11,
            )
        )
    (folder / f"{name}.png").write_bytes(base64.b64decode(page.evaluate(js, data)))


with sync_playwright() as pw:
    b = pw.chromium.launch(args=["--no-sandbox", "--disable-gpu"])
    page = b.new_page()
    page.goto("http://127.0.0.1:8911/?tab=epoch&q=20")
    page.wait_for_function(
        "document.querySelector('#status').textContent.startsWith('완료')"
    )
    for model, last in [("FM0", 200), ("FM1", 119)]:
        panel(
            model,
            [
                (20, f"{model}-{i}", 0)
                for i in [0, 1, 3, 5, 10, 20, 50, 60, 71, 100, 119, 150, 200]
                if i <= last
            ],
        )
    panel(
        "selection",
        [
            (20, m, 10)
            for m in [
                "FM0-0",
                "FM0-3",
                "FM0-9",
                "FM0-60",
                "FM0-71",
                "FM0-117",
                "FM0-200",
                "FM1-3",
                "FM1-31",
                "FM1-80",
                "FM1-100",
                "FM1-119",
            ]
        ],
    )
    panel(
        "terrain",
        [(20, m, i) for m in ["FM0-0", "FM0-60", "FM1-80"] for i in [7, 8, 11]],
    )
    panel(
        "references",
        [(20, m, 6) for m in ["FM", "FM0-9", "FM1-80", "G0-equal", "G5", "GS1", "GS2"]],
    )
    examples = pd.read_csv(report / "cases.csv").groupby("case")["query"].first()
    panel(
        "change",
        [
            (int(examples[k]), m, 10)
            for k in ["gain", "loss", "median"]
            for m in ["FM0-0", "FM0-60"]
        ],
    )
    panel(
        "contrast",
        [
            (int(examples[k]), "FM0-60", i)
            for k in ["geometry", "environment"]
            for i in [0, 10, 11]
        ],
    )
    b.close()
