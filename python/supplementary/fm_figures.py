"""FM-sum comparison using the original map palette."""

import hashlib, json
from pathlib import Path
import numpy as np, pandas as pd

REPO = Path(__file__).resolve().parents[1]
STUDY = Path("/mnt/hdd002/dhnyu/fusedata/experiments/ablation10_20261119")
INSPECTOR = STUDY / "viewer_percentiles_7db01fac802e5b8ba11b"
OLD = Path("/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/s11_representation/df3b397b64b6aeebde547b2e")
VIZ = OLD.parent.parent / "s11_visualization_only"
VAR = OLD.parent.parent / "embedding_variogram/20260924_171000"
DISS = Path("/members/dhnyu/dhnyu-masters-dissertation/template")
KEYS = [
    "building_coverage",
    "road_orientation_dispersion",
    "building_use_composition",
    "mean_relational_degree",
    "poi_density",
    "landcover_composition",
]
EXPECTED_EMBEDDING = "5bf36f518cd24bb8384f3732287a8f7a9df62e0a4375f735183c49c7b64bae9e"
EXPECTED_CHECKPOINT = "b4a8e6f224536525679d83c574d5458f4887ed262b5914bcafbf9446304fed22"


def sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(8 << 20), b""):
            h.update(block)
    return h.hexdigest()


def read(path):
    return json.loads(Path(path).read_text())


import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import colors
from matplotlib.patches import Patch

NAMES = [
    "representation_space_descriptors",
    "representation_and_scene_illustration",
    "representation_and_scene_illustration_seoul",
    "variogram",
]
from supplementary.fm_sum import write


def save(base, fig, name, size, meta):
    for t in fig.texts:
        if "Insets" in t.get_text():
            t.set_text("Independent projection · " + base.name)
    for ext in ["png", "svg"]:
        fig.savefig(base / (name + "." + ext), dpi=300, facecolor="white")
    plt.close(fig)
    write(base / (name + ".json"), meta)


from matplotlib.colors import hsv_to_rgb


def palette(cm, name, uv):
    if name == "OpponentHueDisk":
        dx = uv[:, 0] - 0.5
        dy = uv[:, 1] - 0.5
        r = np.sqrt(dx * dx + dy * dy) / np.sqrt(0.5)
        h = (np.arctan2(dy, dx) / (2 * np.pi) + 0.08) % 1
        ss = 0.92 * r
        vv = 0.94 - 0.22 * r + 0.06 * dy
        return np.rint(hsv_to_rgb(np.column_stack([h, ss, vv])) * 255).astype(np.uint8)
    if name == "HueChromaSweep":
        h = 0.02 + 0.78 * uv[:, 0] + 0.12 * uv[:, 1]
        s = 0.45 + 0.50 * uv[:, 1]
        v = 0.95 - 0.18 * uv[:, 1]
        return np.rint(hsv_to_rgb(np.column_stack([h, s, v])) * 255).astype(np.uint8)
    cmap = getattr(cm, "ColorMap2D" + name)(range_x=(0.0, 1.0), range_y=(0.0, 1.0))
    return np.array([cmap(float(x), float(y)) for x, y in uv])


def inside(xy, b):
    return (xy[:, 0] >= b[0]) & (xy[:, 0] <= b[1]) & (xy[:, 1] >= b[2]) & (xy[:, 1] <= b[3])


def projection(ax, xy, rgba, layout, point=0.65):
    windows = layout["viewports"]
    b = windows["main"]
    mask = inside(xy, b)
    sc = ax.scatter(xy[mask, 0], xy[mask, 1], c=rgba[mask], s=point, linewidths=0)
    assert np.array_equal(np.asarray(sc.get_offsets()), xy[mask]) and np.array_equal(
        sc.get_facecolors(), rgba[mask]
    )
    ax.set(xlim=b[:2], ylim=b[2:], aspect="equal")
    ax.tick_params(labelsize=7, length=2, pad=2)
    ax.spines[["top", "right"]].set_visible(False)
    for number, (key, rect) in enumerate(layout["insets"].items(), 1):
        sub = ax.inset_axes(rect)
        b = windows[key]
        mask = inside(xy, b)
        sc = sub.scatter(xy[mask, 0], xy[mask, 1], c=rgba[mask], s=point * 0.65, linewidths=0)
        assert np.array_equal(np.asarray(sc.get_offsets()), xy[mask]) and np.array_equal(
            sc.get_facecolors(), rgba[mask]
        )
        sub.set(xlim=b[:2], ylim=b[2:], aspect="equal", xticks=[], yticks=[])
        for spine in sub.spines.values():
            spine.set_linewidth(0.4)
        sub.text(
            0.04, 0.95, ["i", "ii"][number - 1], transform=sub.transAxes, ha="left", va="top", fontsize=6
        )
    return sc


def descriptors(base, xy, desc, dictionary):
    metadata = read(VIZ / "20260924_0003_main_six_revision/figure_metadata.json")
    codebook = pd.read_csv(
        VIZ / "20260923_1518_publication_v4_lcdem_compactlegend/category_code_mapping.csv"
    )
    layout = read(base / "manifests/umap_layout.json")
    fig = plt.figure(figsize=(130 / 25.4, 205 / 25.4))
    titles = [
        "(a) Building coverage",
        "(b) Road-orientation\ndispersion",
        "(c) Dominant building use",
        "(d) Mean relational\ndegree",
        "(e) POI density",
        "(f) Dominant land cover",
    ]
    color_records = {}
    for i, (key, title) in enumerate(zip(KEYS, titles)):
        col = i % 3
        row = i // 3
        x = 0.085 + col * 0.31
        y = 0.66 if row == 0 else 0.20
        ax = fig.add_axes([x, y, 0.255, 0.25])
        spec = next(d for d in dictionary if d["id"] == key)
        values = desc[key].tolist()
        good = np.array([v is not None and not (np.isscalar(v) and pd.isna(v)) for v in values])
        rgba = np.tile(colors.to_rgba("#b0b0b0"), (9000, 1))
        if spec["kind"] == "scalar":
            a = np.array([float(v) if ok else np.nan for v, ok in zip(values, good)])
            norm = colors.Normalize(*metadata["scalar_full_range_limits"][key], clip=False)
            rgba[good] = plt.get_cmap("viridis")(norm(a[good]))
            cbax = fig.add_axes([x, y - 0.05, 0.255, 0.012])
            cb = fig.colorbar(
                plt.cm.ScalarMappable(norm=norm, cmap="viridis"), cax=cbax, orientation="horizontal"
            )
            cb.solids.set_rasterized(False)
            cb.ax.tick_params(labelsize=6.8, length=2, pad=2)
            cb.set_label(
                {
                    "building_coverage": "Fraction",
                    "road_orientation_dispersion": "1 − R",
                    "mean_relational_degree": "Neighbors/entity",
                    "poi_density": "POIs/km²",
                }[key],
                fontsize=7,
                labelpad=2,
            )
        else:
            rows = metadata["categorical_codes"][key]
            palette = {r["dictionary_index"]: r["color"] for r in rows}
            dom = np.full(9000, -1)
            dom[good] = [int(np.argmax(v)) for v, ok in zip(values, good) if ok]
            rgba[good] = np.array([colors.to_rgba(palette[int(j)]) for j in dom[good]])
            labels = [r["code"] for r in rows]
            handles = [Patch(facecolor=r["color"], edgecolor="none") for r in rows] + [
                Patch(facecolor="#b0b0b0", edgecolor="none")
            ]
            labels += ["NA"]
            ax.legend(
                handles,
                labels,
                loc="upper left",
                bbox_to_anchor=(-0.12, -0.20),
                ncol=3 if key == "building_use_composition" else 4,
                frameon=False,
                fontsize=7.2,
                handlelength=0.65,
                handletextpad=0.3,
                columnspacing=0.45,
                labelspacing=0.30,
                borderaxespad=0,
            )
        rgba[:, 3] = 0.8
        projection(ax, xy, rgba, layout, point=0.48)
        ax.set_title(title, loc="left", fontsize=7.5, pad=6)
        ax.set_xlabel("UMAP 1", fontsize=7, labelpad=2)
        ax.set_ylabel("UMAP 2", fontsize=7, labelpad=2)
        color_records[key] = hashlib.sha256(rgba.tobytes()).hexdigest()
    fig.text(
        0.5,
        0.015,
        "Insets retain coordinates and shared scales; spacing is not preserved.",
        ha="center",
        fontsize=7,
    )
    codebook.to_csv(base / "tables/descriptor_category_codebook.csv", index=False)
    save(
        base,
        fig,
        NAMES[0],
        (130, 205),
        dict(
            descriptor_order=KEYS,
            palettes="exact prior V5 scalar limits/viridis/category colors, including grayNA",
            rgba_sha256=color_records,
            viewport=layout,
            layout_change="130mm with readable fixed-size7–7.5pt typography; codes preserved and codebook supplied",
        ),
    )


def seoul(base, xy, geo, rgba, layout):
    import geopandas as gpd

    cmap = palette
    source = Path("/mnt/hdd002/dhnyu/fusedata/koreaadmin/bnd_sigungu_00_2025_2Q.shp")
    boundary = gpd.read_file(source)
    boundary = boundary[boundary.SIGUNGU_CD.astype(str).str.startswith("11")]
    assert len(boundary) == 25 and boundary.geometry.is_valid.all()
    boundary = boundary.to_crs(5186)
    fig = plt.figure(figsize=(130 / 25.4, 105 / 25.4))
    left = fig.add_axes([0.09, 0.30, 0.35, 0.59])
    right = fig.add_axes([0.50, 0.20, 0.48, 0.73])
    projection(left, xy, rgba, layout, 0.7)
    left.set_title("(a) Representation space", fontsize=8, loc="left", pad=6)
    left.set_xlabel("UMAP 1", fontsize=7.5)
    left.set_ylabel("UMAP 2", fontsize=7.5)
    boundary.boundary.plot(ax=right, color="#dedede", linewidth=0.3, zorder=0)
    sc = right.scatter(geo[:, 0], geo[:, 1], c=rgba, s=0.95, linewidths=0, zorder=2)
    assert np.array_equal(np.asarray(sc.get_offsets()), geo) and np.array_equal(sc.get_facecolors(), rgba)
    right.set_aspect("equal")
    right.set_axis_off()
    right.set_title("(b) Seoul scene centers", fontsize=8, loc="left", pad=6)
    key = fig.add_axes([0.18, 0.12, 0.15, 0.14])
    n = 48
    u, v = np.meshgrid((np.arange(n) + 0.5) / n, (np.arange(n) + 0.5) / n)
    rgb = cmap(None, "OpponentHueDisk", np.c_[u.ravel(), v.ravel()]) / 255
    mesh = key.pcolormesh(
        np.linspace(0, 1, n + 1),
        np.linspace(0, 1, n + 1),
        np.arange(n * n).reshape(n, n),
        cmap=colors.ListedColormap(rgb),
        vmin=0,
        vmax=n * n - 1,
        shading="flat",
        rasterized=False,
    )
    key.set(xticks=[0, 1], yticks=[0, 1])
    key.set_xlabel("CDF(UMAP 1)", fontsize=7)
    key.set_ylabel("CDF(UMAP 2)", fontsize=7)
    key.tick_params(labelsize=7, length=2, pad=2)
    fig.text(
        0.5,
        0.015,
        "Insets retain coordinates; spacing to the main view is not preserved.",
        ha="center",
        fontsize=7,
    )
    save(
        base,
        fig,
        NAMES[2],
        (130, 105),
        dict(
            color_mapping_manifest_sha256=sha(base / "manifests/color_mapping_manifest.json"),
            same_scene_colors_in_all_views=True,
            geographic_centers="unchangedEPSG5186; no jitter",
            boundary=str(source),
            boundary_crs=str(boundary.crs),
            boundary_count=25,
            vector_color_key_grid=[48, 48],
            viewport=layout,
        ),
    )


def variogram(base):
    sample = pd.read_parquet(base / "umap/variogram_cloud_pairs.parquet")
    bins = pd.read_csv(base / "tables/variogram_bin_statistics.csv")
    fig, axes = plt.subplots(2, 1, figsize=(130 / 25.4, 145 / 25.4))
    fig.subplots_adjust(left=0.16, right=0.91, top=0.94, bottom=0.09, hspace=0.48)
    cloud = axes[0].hexbin(
        sample.geographic_distance_m / 1000,
        sample.semivariance,
        gridsize=90,
        bins="log",
        mincnt=1,
        cmap="viridis",
        rasterized=False,
    )
    assert abs(cloud.get_array().sum() - len(sample)) < 1e-8
    cbar = fig.colorbar(cloud, ax=axes[0], pad=0.035, fraction=0.035)
    cbar.set_label("Sample pairs", fontsize=8)
    cbar.ax.tick_params(labelsize=7.5)
    cbar.solids.set_rasterized(False)
    (line,) = axes[1].plot(
        bins.mean_distance_m / 1000, bins.mean_semivariance, "o-", color="#26728a", ms=3, lw=1, label="Mean"
    )
    assert np.array_equal(line.get_ydata(), bins.mean_semivariance)
    axes[1].fill_between(
        bins.mean_distance_m / 1000,
        bins.q1_semivariance,
        bins.q3_semivariance,
        color="#26728a",
        alpha=0.18,
        label="Pairwise IQR",
    )
    axes[1].legend(frameon=False, fontsize=8, loc="lower right")
    for ax, title in zip(axes, ["(a) Variogram cloud", "(b) Empirical embedding variogram"]):
        ax.set_title(title, loc="left", fontsize=9, pad=7)
        ax.set_xlabel("Geographic distance (km)", fontsize=9)
        ax.set_ylabel("Embedding semivariance", fontsize=9)
        ax.axvline(2, color="#9a9a9a", ls="--", lw=0.7)
        ax.grid(axis="y", alpha=0.2, lw=0.4)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(labelsize=8)
        ax.set_xlim(left=0)
        ax.set_ylim(bottom=min(0, float(sample.semivariance.min())))
    save(
        base,
        fig,
        NAMES[3],
        (130, 145),
        dict(
            pair_count=40495500,
            sample_count=1000000,
            pairwise_IQR_not_mean_CI=True,
            cloud_aggregation="original90hexagonal bins, log-count color; allsamplepairs included",
            no_theoretical_fit=True,
            pair_manifest_sha256=sha(base / "manifests/variogram_pair_sampling_manifest.json"),
        ),
    )
