import pathlib, json, subprocess, os, re, hashlib, shutil
import pandas as pd
from PIL import Image

A = pathlib.Path(
    "/mnt/hdd002/dhnyu/fusedata/analysis_data/downstream_prediction/20261130_0145_phase2/academic_report"
)
M = A / "manuscript"
paths = json.loads((A / "manifest/MANUSCRIPT_PATHS.json").read_text())
pandoc = "/members/dhnyu/.conda/envs/rgeo/bin/pandoc"
args = [
    pandoc,
    str(M / "report_source.md"),
    "--citeproc",
    "--bibliography=" + str(M / "references.bib"),
    "--csl=/members/dhnyu/dhnyu-masters-dissertation/template/bibliography/apa-7-thesis.csl",
]
subprocess.run(args + ["-t", "gfm", "-s", "-o", paths["academic_report"]], check=True)
p = pathlib.Path(paths["academic_report"])
s = p.read_text()
s = re.sub(r"^---\n.*?\n---\n", "", s, count=1, flags=re.S)
p.write_text(
    "# Evaluating the Downstream Predictive Utility of Learned Spatial Scene Representations: A Spatial Cross-Validation Study\n\n*Supplementary research report for dissertation defense. Created 30 November 2026, 02:55 Asia/Seoul.*\n\n"
    + s
)
ast = json.loads(subprocess.check_output(args + ["-t", "json"]))


def clean(x):
    if isinstance(x, list):
        return [clean(z) for z in x]
    if isinstance(x, dict):
        if x.get("t") == "Cite":
            return {"t": "Span", "c": [["", [], []], clean(x["c"][1])]}
        return {k: clean(v) for k, v in x.items()}
    return x


ast = clean(ast)


def convert(blocks):
    q = {**ast, "blocks": blocks, "meta": {}}
    return subprocess.check_output(
        [pandoc, "-f", "json", "-t", "typst"], input=json.dumps(q).encode()
    ).decode()


blocks = []
figcount = 0
for b in ast["blocks"]:
    if b["t"] == "Table":
        caption = []
        if blocks and blocks[-1]["t"] == "Para" and convert([blocks[-1]]).startswith("#strong[Table"):
            caption = [blocks.pop()]
        txt = convert(caption + [b])
        raw = (
            '#page(paper: "a3", flipped: true, margin: 18mm)[\n#set text(size: 10pt)\n#set table(inset: 4pt, stroke: .25pt + luma(80%))\n'
            + txt
            + "\n]"
        )
        blocks.append({"t": "RawBlock", "c": ["typst", raw]})
    elif b["t"] == "Figure":
        figcount += 1
        leading = convert([blocks.pop()]) if blocks and blocks[-1]["t"] == "Header" else ""
        txt = leading + convert([b])
        match = re.search(r'image\("([^"]+)"', txt)
        if match:
            im = Image.open(match.group(1))
            wide = im.width >= im.height
        else:
            wide = True
        # Pandoc emits width=100%; constrain height to avoid clipping captions.
        txt = txt.replace('image("', 'image("', 1)
        txt = re.sub(r'(image\("[^"]+")', r"\1, width: 100%", txt)
        txt = re.sub(
            r"width: 100%",
            "width: 100%, height: " + ("225mm" if wide else "325mm") + ', fit: "contain"',
            txt,
        )
        raw = (
            '#page(paper: "a3", flipped: '
            + str(wide).lower()
            + ", margin: 18mm)[\n#set text(size: 10pt)\n"
            + txt
            + "\n]"
        )
        blocks.append({"t": "RawBlock", "c": ["typst", raw]})
    else:
        blocks.append(b)
body = (
    convert(blocks).replace("topupright", "top upright").replace("sect ", "∩ ").replace("= diameter", "= ∅")
)
header = """#set document(title: "Evaluating the Downstream Predictive Utility of Learned Spatial Scene Representations")
#set page(paper: "a4", margin: (x: 22mm, y: 22mm), numbering: "1")
#set text(font: "New Computer Modern", size: 10.5pt, lang: "en")
#set par(justify: true, leading: .65em)
#set heading(numbering: none)
#set math.equation(numbering: "(1)")
#set figure(numbering: none)
#set table(inset: 4pt, stroke: .25pt + luma(80%))
#show link: set text(fill: rgb("235572"))
#show raw: set text(size: 8pt)
#let horizontalrule = line(length: 100%)
#align(center)[
#set par(justify: false)
#set text(hyphenate: false)
#v(45mm)
#text(size: 23pt, weight: "bold")[Evaluating the Downstream Predictive Utility of Learned Spatial Scene Representations]
#v(10mm)
#text(size: 17pt)[A Spatial Cross-Validation Study]
#v(22mm)
Supplementary research report for dissertation defense
#v(8mm)
30 November 2026
#v(22mm)
#text(size: 10pt)[Frozen representations · Independent external targets · Buffered nested spatial validation]
#v(10mm)
#text(size: 9pt)[This standalone report does not modify the dissertation or its official experimental scope. Wide tables and detailed figures use A3 foldout pages to retain legibility.]
]
#pagebreak()
#outline(title: [Contents], depth: 2)
#pagebreak()
"""
(M / "report.typ").write_text(header + body)
print("Figures wrapped", figcount)
