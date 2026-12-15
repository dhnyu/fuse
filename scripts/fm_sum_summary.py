"""Selected checkpoints and common-update results, §4.3 and §4.4."""

from supplementary.fm_sum import *
import pandas as pd, matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

D = ROOT / "diagnostics"
out = ROOT / "inspector_bundle"
img = out / "plots"
img.mkdir(exist_ok=True)
names = ["FM", "FM-Sum"]
modes = ["standard", "nonlocal"]
page = [
    """<!DOCTYPE html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>FM vs. FM-Sum · Comparison</title><style>body{font:16px/1.55 system-ui;color:#163548;margin:3% auto;padding:0 3%;max-width:1160px}a{color:#086565}table{border-collapse:collapse;width:100%;font-size:14px}td,th{padding:6px;border-bottom:1px solid #dae3e9;text-align:right}td:first-child,th:first-child{text-align:left}th{background:#eef5f8}section{overflow-x:auto}img{max-width:100%}h2{margin:2em 0 .5em}h1{line-height:1.15}.grid{display:grid;grid-template-columns:1fr 1fr;gap:2%}</style><a href="./">← Retrieval Inspector</a><h1>FM vs. FM-Sum</h1>9,000 Seoul scenes · 500 m windows · frozen evaluation · single seed"""
]


def table(title, t):
    page.append(
        "<h2>"
        + title
        + "</h2><section>"
        + t.to_html(index=False, float_format=lambda x: f"{x:.4f}")
        + "</section>"
    )


def save(fig, name):
    fig.tight_layout()
    fig.savefig(img / (name + ".png"), dpi=220)
    plt.close(fig)
    page.append(f'<img src="plots/{name}.png" alt="{name}">')


metrics = ["validation_retrieval_loss", "mean_source_separation_margin", "MRR", "HIT@1", "HIT@5", "HIT@10"]
fig, axes = plt.subplots(3, 3, figsize=(13, 9))
val = []
sel = []
for m in names:
    r = OWS / "model_runs/FM" if m == "FM" else ROOT / "model_runs" / m
    tr = pd.read_json(r / "training.jsonl", lines=True).drop_duplicates("update", keep="last")
    assert tr["update"].tolist() == list(range(1, len(tr) + 1))
    v = pd.DataFrame(read(r / "validation_history.json"))
    v["model"] = m
    val.append(v)
    se = read((REF / "FM" if m == "FM" else r) / "selected.json")["validation"]
    sel.append(dict(model=m, **se))
    for ax, k in zip(axes.ravel(), ["loss", "gradient_norm", "learning_rate"] + metrics):
        if k in metrics:
            ax.plot(v.completed_epoch, v[k], ".-", label=m)
        else:
            y = tr["CL" if k == "loss" and m == "FM" else k]
            ax.plot(tr["update"] / 76, y.rolling(76, min_periods=1).mean(), label=m)
        ax.set(title=k.replace("_", " "), xlabel="Epoch")
        ax.grid(alpha=0.15)
axes[0, 0].legend()
pd.concat(val).to_csv(D / "validation.csv", index=False)
common = val[0].merge(val[1], on="completed_epoch", suffixes=("_FM", "_Sum"))
common.to_csv(D / "matched_validation.csv", index=False)
table("Selected checkpoints", pd.DataFrame(sel)[["model", "completed_epoch", *metrics]])
page.append(
    "Training curves use 76-step moving averages. FM uses the verified rerun for two-rank loss averaging. Validation uses the original selection rule."
)
save(fig, "training")
fig, axs = plt.subplots(1, 3, figsize=(12, 3))
for ax, k in zip(axs, ["pool_max", "fusion_max", "peak_bytes"]):
    ax.plot(tr["update"], tr[k] / (2**30 if k == "peak_bytes" else 1), lw=0.5)
    ax.set(title=k if k != "peak_bytes" else "Peak allocated GiB", xlabel="FM-Sum update")
save(fig, "activations")
p = pd.read_csv(D / "probing.csv")
table(
    "Count probes · pooled out-of-fold predictions · 4 km blocks",
    p.query("protocol=='block' and fold==-1 and stage=='unit'")[
        ["model", "target", "r2", "rmse", "mae", "pearson", "spearman"]
    ],
)
page.append(
    'B = buildings, R = road segments, P = POIs. Log targets use log1p. Each training fold fits scaling, 32 PCs and Ridge. <a href="diagnostics/probing.csv">All stages and folds</a>'
)
c = pd.read_parquet(D / "count_Q.parquet").pivot(
    index=["mode", "target", "scene_id"], columns="model", values="Q"
)
c["paired ΔQ"] = c["FM-Sum"] - c.FM
table("Supplementary object count Q", c.groupby(["mode", "target"]).median().reset_index())
a = pd.read_csv(D / "aggregate_comparison.csv")
table("Retrieval agreement", a.query("K<=20")[["mode", "K", "overlap_ratio", "full_eligible_Spearman"]])
fig, axs = plt.subplots(1, 2, figsize=(11, 4))
dist = []
for m in names:
    base = ROOT / "space" / m
    v = pd.read_csv(base / "tables/variogram_bin_statistics.csv")
    axs[0].plot(v.mean_distance_m / 1000, v.mean_semivariance, "o-", label=m)
    scores = np.load(ROOT / "retrieval" / f"{m}_cosines.npy", mmap_mode="r")
    pairs = scores[np.triu_indices(9000, 1)]
    h, e = np.histogram(pairs, bins=200, range=(-1.00001, 1.00001), density=True)
    axs[1].plot((e[1:] + e[:-1]) / 2, h, label=m)
    for mode in modes:
        top = pd.read_parquet(ROOT / "retrieval" / f"{m}_{mode}_top100.parquet")
        for k in [1, 10]:
            g = top[top["rank"] <= k]
            cuts = [0, 250, 500, 750, 1000, 2000, 3000, 5000, 10000, 20000, 30000, np.inf]
            for label, x in [
                ("distance", g.geographic_distance_m),
                ("cosine", g.cosine_similarity),
                ("pairwise", pairs),
            ]:
                dist.append(
                    dict(
                        model=m,
                        mode=mode,
                        K=k,
                        measure=label,
                        **dict(
                            zip(
                                ["p05", "q25", "median", "q75", "p95"],
                                np.quantile(x, [0.05, 0.25, 0.5, 0.75, 0.95]),
                            )
                        ),
                    )
                )
            counts = np.histogram(g.geographic_distance_m, bins=cuts)[0]
            pd.DataFrame(dict(lower=cuts[:-1], upper=cuts[1:], count=counts, share=counts / len(g))).to_csv(
                D / f"{m}_{mode}_{k}_frequency.csv", index=False
            )
for ax, title in zip(axs, ["Mean semivariance by distance (km)", "Cosine density · all unordered pairs"]):
    ax.set_title(title)
    ax.legend()
pd.DataFrame(dist).to_csv(D / "distributions.csv", index=False)
table(
    "Rank 1 · distance in metres and cosine",
    pd.DataFrame(dist).query("K==1 and measure!='pairwise'").drop(columns="K"),
)
save(fig, "dependence")
page.append(
    "<p>40,495,500 pairs per model. Cosine magnitudes do not establish retrieval quality. Q compares Top-10 descriptor differences with the exact eligible random expectation. Negative paired ΔQ indicates closer correspondence. Descriptors share inputs with the model and are not independent ground truth.</p>"
)
q = pd.read_csv(D / "descriptor_Q_pairwise.csv")
for mode in modes:
    table(mode + " · common valid queries", q[q["mode"] == mode].drop(columns=["left", "right", "mode"]))
page.append(
    '<a href="diagnostics/descriptor_Q_summary.csv">All valid queries · Q quartiles and fraction below 1</a><h2>Representation space</h2>Independent UMAP fits. Axes and colors are local to each projection. Gray indicates missing values.<div class="grid">'
)
for m in names:
    base = ROOT / "space" / m
    page.append(
        f"<div><h3>{m}</h3>Trustworthiness (k=30) {read(base / 'manifests/color_mapping_manifest.json')['trustworthiness']:.4f}"
    )
    for f in [
        "representation_and_scene_illustration_seoul",
        "representation_space_descriptors",
        "variogram",
    ]:
        dest = img / f"{m}_{f}.png"
        if not dest.exists():
            dest.symlink_to(base / (f + ".png"))
        page.append(f'<a href="plots/{dest.name}"><img src="plots/{dest.name}" alt="{m} {f}"></a>')
    page.append("</div>")
page.append("</div><h2>Cases · geographic proxies and retrieval extremes</h2>")
for case in read(out / "review_cohort.json"):
    page.append(
        "<p>"
        + case["label"]
        + " · "
        + " · ".join(f'<a href="./?query={case["query"]}&mode={mode}&k=5">{mode}</a>' for mode in modes)
        + "</p>"
    )
(out / "figures.html").write_text("".join(page) + "</html>")
