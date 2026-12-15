"""Reuse FM native bundle; shared geographic assets, unchanged palettes."""

import sys, re
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
from supplementary.fm_sum import *

base = RANDOM / "inspector_bundle"
out = ROOT / "inspector_bundle"
assert not out.exists() or not any(out.iterdir()), "Refuse to overwrite nonempty Inspector bundle"
out.mkdir(exist_ok=True)
cfg = read(base / "comparison.json")
cfg["models"] = ["FM", "FM-Sum"]
cfg["labels"] = {"FM": "FM · Attention pooling", "FM-Sum": "FM-Sum · Sum pooling"}
cfg["random_models"] = []
cfg["provenance"] = {"study": "FM-Sum"}
ids = read(ROOT / "retrieval/scene_ids.json")
xy = np.load(ROOT / "retrieval/centres.npy")
n = len(ids)
for p in base.iterdir():
    if p.name not in [
        "reports",
        "legacy",
        "five-model",
        "poi_audit",
        "comparison.json",
        "comparison_data",
        "compare.js",
        "index.html",
        "diagnostics",
        "comparison_figures",
        "human_evaluation",
        "figures.html",
        "review_cohort.json",
    ]:
        (out / p.name).symlink_to(p.resolve(), target_is_directory=p.is_dir())
(out / "comparison_data").mkdir()
for p in (base / "comparison_data").glob("descriptors_*.json"):
    (out / "comparison_data" / p.name).symlink_to(p.resolve(), target_is_directory=p.is_dir())
DT = np.dtype(
    {
        "names": [
            "candidate",
            "flags",
            "cosine",
            "distance",
            "duplicate_eligible",
            "rank",
            "eligible",
            "percentile",
        ],
        "formats": ["<u2", "<u2", "<f4", "<f8", "<u2", "<u2", "<u2", "<u2"],
        "offsets": [0, 2, 4, 8, 16, 18, 20, 22],
        "itemsize": 24,
    }
)
nav = {}
for mode in ["standard", "nonlocal"]:
    new = np.zeros((9000, 2, 10), DT)
    pct = np.zeros((9000, 2, 3), DT)
    for j, name in enumerate(["FM", "FM-Sum"]):
        inv = np.load(ROOT / "retrieval" / f"{name}_duplicate_groups.npy")
        groups = {g: np.flatnonzero(inv == g) for g in np.unique(inv)}
        ranks = np.load(ROOT / "retrieval" / f"{name}_{mode}_rank_positions.npy", mmap_mode="r")
        scores = np.load(ROOT / "retrieval" / f"{name}_cosines.npy", mmap_mode="r")
        for q in range(n):
            order = np.argsort(np.where(ranks[q] > 0, ranks[q], 65535), kind="stable")
            count = int((ranks[q] > 0).sum())
            pos = np.ceil(np.array([0.05, 0.5, 0.95]) * count).astype(int) - 1
            for target, pp, perc in [(new, np.arange(10), [0] * 10), (pct, pos, [5, 50, 95])]:
                for k, p in enumerate(pp):
                    ci = order[p]
                    tie = (p > 0 and scores[q, ci] == scores[q, order[p - 1]]) or (
                        p + 1 < count and scores[q, ci] == scores[q, order[p + 1]]
                    )
                    dup = int((ranks[q, groups[inv[ci]]] > 0).sum())
                    target[q, j, k] = (
                        ci + 1,
                        int(tie) | (2 if dup > 1 else 0),
                        scores[q, ci],
                        np.linalg.norm(xy[q] - xy[ci]),
                        dup,
                        int(p + 1) if perc[k] else 0,
                        count if perc[k] else 0,
                        perc[k],
                    )
    alltop = []
    for key, tag, depth, extra in [("shards", "top", 10, new), ("percentile_shards", "percent", 3, pct)]:
        prior = cfg[key][mode]
        cfg[key][mode] = []
        for i, s in enumerate(prior):
            raw = (base / s["path"]).read_bytes()
            assert sha(base / s["path"]) == s["sha256"]
            merged = extra[i * 100 : (i + 1) * 100]
            p = out / "comparison_data" / f"sum2_{mode}_{tag}_{i:03d}.bin"
            p.write_bytes(merged.tobytes())
            cfg[key][mode].append(dict(path=str(p.relative_to(out)), sha256=sha(p)))
            if key == "shards":
                alltop.extend(merged["candidate"][:, :, 0].tolist())
    nav[mode] = [len(set(x)) for x in alltop]
write(out / "comparison_data/sum_navigation.json", nav)
cfg["navigation"] = dict(
    path="comparison_data/sum_navigation.json", sha256=sha(out / "comparison_data/sum_navigation.json")
)
write(out / "comparison.json", cfg)
import pandas as pd, yaml

D = ROOT / "diagnostics"
desc = (
    pd.read_parquet(
        Path(yaml.safe_load(Path("config/study.yml").read_text())["descriptor_root"])
        / "descriptors.parquet"
    )
    .set_index("scene_id")
    .loc[ids]
)
counts = np.load(ROOT / "embeddings/FM/counts.npy")
idx = read(base / "index.json")
rows = pd.DataFrame(idx["rows"], columns=idx["columns"])
assert rows.scene_id.tolist() == ids and np.allclose(rows[["center_x", "center_y"]], xy)
assert np.array_equal(counts, rows[["n_buildings", "n_roads", "n_pois"]])
stats = np.c_[counts, desc[["building_coverage", "road_density", "poi_density"]], xy]
assert np.isfinite(stats).all()
lc = np.stack(desc.landcover_composition)
over = (
    pd.read_parquet(D / "query_comparison.parquet")
    .query("mode=='nonlocal' and K==10")
    .set_index("query_scene_id")
    .loc[ids]
    .overlap_ratio.values
)
q = (
    pd.read_parquet(D / "count_Q.parquet")
    .query("mode=='nonlocal'")
    .groupby(["scene_id", "model"])
    .Q.mean()
    .unstack()
    .loc[ids]
)
diff = (q["FM-Sum"] - q.FM).values
cohort = []


def choose(label, score, quantile, mask=None):
    choose_from = np.flatnonzero(mask) if mask is not None else np.arange(n)
    vals = score[choose_from]
    target = np.quantile(vals, quantile)
    i = int(choose_from[np.argmin(abs(vals - target))])
    cohort.append(
        dict(
            label=label, scene_id=ids[i], query=i + 1, quantile=quantile, value=score[i], eligible=len(vals)
        )
    )


choose("Building count · high", counts[:, 0], 0.99)
choose("Building count · low positive", counts[:, 0], 0.05, counts[:, 0] > 0)
choose("Commercial ≥25% · high POI", counts[:, 2], 0.99, lc[:, 2] >= 0.25)
choose("Few POIs", counts[:, 2], 0.02)
for label, v in [("high", 0.95), ("low", 0.05)]:
    choose("Residential ≥50% · " + label + " building count", counts[:, 0], v, lc[:, 0] >= 0.5)
choose("Dense roads", stats[:, 4], 0.99)
choose("Forest cover", lc[:, 11:14].sum(1), 0.99)
choose("Inland water · river proxy", lc[:, 20], 0.5, (lc[:, 20] > 0.2) & (lc[:, 20] < 0.8))
for label, v in [("high", 0.99), ("low", 0.01)]:
    choose("Non-local Top-10 overlap · " + label, over, v)
for label, v in [("improved", 0.01), ("worsened", 0.99)]:
    choose("Non-local count Q · " + label, diff, v)
write(out / "review_cohort.json", cohort)
js = (base / "compare.js").read_text()
html = (base / "index.html").read_text()
for key, value in [
    ("modelGroups", "[['FM'],['FM-Sum']]"),
    ("groupLabels", "['Attention','Sum']"),
    ("modelPairs", "[['FM','FM-Sum']]"),
]:
    js = re.sub("const " + key + "=.*", "const " + key + "=" + value + ";", js)
js = re.sub(
    "comparisonConfig.models.join.*?\\)throw Error",
    "comparisonConfig.models.join('|')!=='FM|FM-Sum')throw Error",
    js,
)
js = (
    js.replace("['FM','fm_random_101','fm_random_202','fm_random_303']", "['FM','FM-Sum']")
    .replace("matrix?4", "matrix?2")
    .replace("params.get('k')||'1'", "params.get('k')||'5'")
    .replace(
        '${meta}</div><div class="scene-id">',
        '${meta}</div>${countLabel(item.scene_index)}<div class="scene-id">',
    )
    .replace(
        "inspection.mainReady=performance.now();window.comparisonState",
        "drawPicker();inspection.mainReady=performance.now();window.comparisonState",
    )
)
js = re.sub(
    r"\$\('provenanceText'\).textContent=`.*?`;",
    "$('provenanceText').textContent='FM and FM-Sum · 9,000 original scenes · Non-local ≥2 km · cosine · selected checkpoints';",
    js,
    flags=re.S,
)
js += (
    "\nconst sceneStats="
    + json.dumps(stats.tolist())
    + ";\n"
    + Path("tools/retrieval_inspector/fm_sum/map.js").read_text()
)
html = re.sub(
    'data-comparison-sha="[0-9a-f]+"', 'data-comparison-sha="' + sha(out / "comparison.json") + '"', html
)
html = re.sub(
    '(<select id="comparisonFocus">).*?</select>',
    r'\1<option value="trained_random">FM vs. FM-Sum</option><option value="full">Individual ranks</option></select>',
    html,
    flags=re.S,
)
html = (
    html.replace("random-encoder", "fm-sum")
    .replace("Blind trained/random comparison", "Blind pooling comparison")
    .replace("Trained and random encoders", "FM vs. FM-Sum")
    .replace("Trained/random depth", "Retrieval depth")
    .replace("thirteen", "two")
    .replace("Comparison figures", "Comparison summary")
    .replace("diagnostics/retrieval_validation.json", "diagnostics/ranking_validation.json")
    .replace("diagnostics/retrieval_agreement.csv", "diagnostics/aggregate_comparison.csv")
)
html = html.replace(
    "</header>",
    """<details id="mapPanel" style="position:relative"><summary style="cursor:pointer">Select on Seoul map · 9,000 centers</summary><canvas id="picker" width="820" height="660" style="position:absolute;top:100%;right:0;z-index:5000;width:min(80vw,540px);background:#f5f9fb;cursor:crosshair"></canvas></details><a href="figures.html">Comparison summary →</a></header>""",
).replace(
    "</head>",
    "<style>.countLabel{font-size:12px;line-height:1.55;color:#134d54}.column-head{height:auto!important}#mapPanel{background:white;padding:6px}</style></head>",
)
(out / "compare.js").write_text(js)
(out / "index.html").write_text(html)
(out / "diagnostics").mkdir()
for p in D.glob("*.csv"):
    (out / "diagnostics" / p.name).symlink_to(p)
(out / "diagnostics/ranking_validation.json").symlink_to(D / "ranking_validation.json")
