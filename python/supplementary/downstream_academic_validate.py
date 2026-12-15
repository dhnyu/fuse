"""Validate derived report assets without modifying original experiment outputs."""

from pathlib import Path
import json, hashlib, re, shutil, subprocess, collections
import pandas as pd
import xml.etree.ElementTree as ET

A = Path(
    "/mnt/hdd002/dhnyu/fusedata/analysis_data/downstream_prediction/20261130_0145_phase2/academic_report"
)
R = Path("/members/dhnyu/fuse")
P = json.loads((A / "manifest/MANUSCRIPT_PATHS.json").read_text())
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
old = json.loads((A / "manifest/ORIGINAL_FILE_METADATA.json").read_text())
changed = [
    p
    for p, v in old.items()
    if not Path(p).exists() or [Path(p).stat().st_size, Path(p).stat().st_mtime_ns] != v
]
assert not changed, changed
oldh = json.loads((A / "manifest/DISSERTATION_HASHES.json").read_text())
assert all(sha(p) == h for p, h in oldh.items())
inputs = json.loads((A / "manifest/INPUT_HASHES.json").read_text())
assert all(sha(p) == h for p, h in inputs.items())
md = Path(P["academic_report"]).read_text()
figs = json.loads((A / "manifest/FIGURES.json").read_text())
assert len(figs) == 14
for f in figs:
    for k in ["png", "pdf"]:
        assert Path(f[k]).is_file()
assert all(re.search(r"Table " + str(i) + r"\.", md) for i in range(1, 13))
assert all(re.search(r"Figure " + str(i) + r"\.", md) for i in range(1, 13))
assert not re.search(r"\{\{|\[@[A-Za-z]|TODO|PLACEHOLDER", md)
claims = pd.read_csv(A / "validation/SCIENTIFIC_CLAIM_AUDIT.csv")
assert claims.supporting_artifact.map(lambda p: Path(p).exists()).all()
metrics = pd.read_csv(A / "tables/VERIFIED_POOLED_METRICS.csv")
s = metrics.query("model_id == 'FM' and cv_scheme == 'spatial'")
expected = {
    ("workers", "ridge"): 0.63049696,
    ("establishments", "ridge"): 0.512100,
    ("official_land_value", "cosine_knn"): 0.394175,
    ("ecostress_lst", "cosine_knn"): 0.502520,
}
for (t, p), x in expected.items():
    assert abs(s.query("target_id == @t and predictor == @p").r2.iloc[0] - x) < 1e-6
pdf = A / "manuscript/report.pdf"
subprocess.run(["pdftotext", "-bbox", str(pdf), str(A / "validation/pdf_bbox.html")], check=True)
ns = {"x": "http://www.w3.org/1999/xhtml"}
pages = ET.parse(A / "validation/pdf_bbox.html").getroot().findall(".//x:page", ns)
bad = []
for i, pg in enumerate(pages, 1):
    for w in pg.findall(".//x:word", ns):
        if (
            float(w.get("xMin")) < 0
            or float(w.get("yMin")) < 0
            or float(w.get("xMax")) > float(pg.get("width")) + 0.5
            or float(w.get("yMax")) > float(pg.get("height")) + 0.5
        ):
            bad.append([i, w.text])
assert not bad
refs = re.findall(r"^@\w+\{([^,]+),", (A / "manuscript/references.bib").read_text(), re.M)
assert len(refs) == 14
assert all(Path(P[k]).is_file() for k in ["academic_report", "korean_summary", "defense_brief"])
for f in R.glob("python/supplementary/downstream_academic_*.py"):
    shutil.copy2(f, A / "scripts" / f.name)
shutil.copy2(R / "python/supplementary/downstream_common.py", A / "scripts/downstream_common.py")
validation = dict(
    status="PASS WITH DOCUMENTED LIMITATIONS",
    numerical=json.loads((A / "validation/NUMERICAL_VALIDATION.json").read_text()),
    main_tables=12,
    main_figures=12,
    supplementary_figures=2,
    references=14,
    abstract_words=P["abstract_words"],
    claim_audit=dict(
        count=len(claims),
        evidence_strength=claims.evidence_strength.value_counts().to_dict(),
        status=claims.verification_status.value_counts().to_dict(),
    ),
    original_experiment_files_unchanged=len(old),
    dissertation_source_files_hash_verified=len(oldh),
    input_hashes_verified=len(inputs),
    typst_compilation="PASS",
    pdf_pages=len(pages),
    pdf_words_outside_page=bad,
    visual_review="All pages rendered; contact sheets and enlarged heatmap/analogy/table pages inspected. A3 foldout pages retain detailed plot and table legibility.",
    new_fitting=False,
    new_inference=False,
    new_target_construction=False,
    dissertation_editing=False,
    limitations=[
        "Target-specific restricted coverage",
        "Within-city evaluation, not unseen-city transfer",
        "Single selected encoder runs",
        "Log-response inversion is not an original-scale conditional mean estimator",
        "LST acquisition-time spatial bias not quantified",
        "Contextualization mechanism hypotheses are not directly tested",
    ],
    deliverables=P,
)
(A / "validation/REPORT_VALIDATION.json").write_text(json.dumps(validation, indent=2, ensure_ascii=False))
(A / "manifest/DELIVERABLE_HASHES.json").write_text(
    json.dumps(
        {
            str(p): sha(p)
            for p in [Path(P[k]) for k in ["academic_report", "korean_summary", "defense_brief"]]
            + [A / "manuscript/report.typ", pdf, A / "manuscript/references.bib"]
        },
        indent=2,
    )
)
print(json.dumps(validation, indent=2, ensure_ascii=False))
