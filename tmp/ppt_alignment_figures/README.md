# Temporary PPT figures: geographic-characteristic alignment

## Purpose and scope

Create visually different presentation options for Section 4.4.2 and Tables 4-7/4-8, using the supplied table values to validate existing accepted results. This is a presentation-only task, not dissertation editing. All figure text is English. No retrieval, descriptor extraction, Spearman calculation, model inference, training, or experiment pipeline was rerun.

Created (Asia/Seoul): 2026-10-20T01:35:30.895563+09:00

## Data sources

The figures use **existing, full-precision machine-readable results**, not manually transcribed rounded values:

`/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/s11_representation/df3b397b64b6aeebde547b2e/alignment_summaries/summaries/summary.parquet`

The accepted summary has 220 rows: 22 descriptors × 2 modes × 5 regions (rho plus Rank 1, Upper, Middle and Lower). Only stored descriptor-level summaries were read.

Supporting inputs:

- `manifest.json` beside the summary: verified source SHA-256.
- `/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/s11_representation/df3b397b64b6aeebde547b2e/descriptor_acceptance/accepted/dictionary.json`: descriptor IDs, groups, and units.
- `/mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/s11_revalidation/s11rv_c41x8mg_/receipt.json`: PASS receipt and independently recorded payload hash.
- `/members/dhnyu/dhnyu-masters-dissertation/template/sections/chapters/results/04-representation-analysis.typ`: read-only methodology and interpretation check. Tables are identified by their content and labels `fm-geographic-alignment` / `fm-rank-region-alignment`; the requested Table 4-7/4-8 names are used for output filenames.

The user's 88 Table 4-7 medians/IQR widths, 48 Table 4-8 values, and 22 valid-query counts were used as validation targets. All match the accepted results at their supplied decimal precision. There was no need for a manually transcribed fallback dataset. Prompt values are embedded in the plotting script solely for this cross-check.

Clean, reproducible inputs are saved here:

- `data/table47_alignment.csv`: 22 rows, full-precision medians and IQR widths, counts and group names.
- `data/table48_rank_regions.csv`: 48 rows for six representatives × two modes × four regions.
- `data/provided_value_checks.csv`: 136 successful numerical comparisons.
- `data/group_mean_strength.csv`: presentation-only unweighted group averages.
- `data/rank_region_gap_over_standard_lower.csv`: presentation-only normalized gaps.
- `data/validation.json`: source hashes, validations, figure sizes and visual-review status.

## Figures

Every figure has PNG, SVG and PDF versions. PNGs use 300 dpi and an opaque white background; widths range from 3,840 to 5,760 pixels. The composite is 5,760 × 3,240 (16:9). Taller aspect ratios are used for the full 22-descriptor charts to preserve label readability. SVG labels are paths for portability; PDFs embed fonts. Font: DejaVu Sans. Standard: green `#26834A`; Non-local: red `#BF3D3D`. Neutral colors identify support or joint descriptor comparisons; heatmaps have explicitly labeled scales.

Each figure has a short explanatory `.txt` file in `notes/`.

| PNG | Resolution | Message and use |
|---|---|---|
| [table47_dumbbell_ranked.png](figures/table47_dumbbell_ranked.png) | 4800 × 3300 | All 22 descriptors sorted by Standard median rho. A gray connector shows the small mode gap; a group label on each row provides thematic context. The top three are mean elevation, building use and land cover. |
| [table47_groupedbar_alignment_strength.png](figures/table47_groupedbar_alignment_strength.png) | 4800 × 3300 | All 22 descriptors sorted by Standard rho; paired bars compare modes. Strength is exactly -median rho; no pooling of query-level correlations. Larger values indicate stronger correspondence. |
| [table47_groupedbar_median_rho.png](figures/table47_groupedbar_median_rho.png) | 4800 × 3300 | All 22 descriptors sorted by Standard rho; paired bars compare modes. More negative values indicate stronger correspondence. |
| [table47_heatmap.png](figures/table47_heatmap.png) | 4800 × 3300 | All 22 descriptors in original group order. Cell numbers are original negative median rho; color intensity is -rho. White separators and right-side labels distinguish descriptor groups. |
| [table47_standard_vs_nonlocal_scatter.png](figures/table47_standard_vs_nonlocal_scatter.png) | 3840 × 2700 | One point per descriptor (22 total), against the equality line. Points above the line have a less negative Non-local median. Five key strong and weak descriptors are labeled. |
| [table47_group_summary.png](figures/table47_group_summary.png) | 4200 × 2400 | A descriptive, unweighted average of -median rho within each of six groups, computed from existing summaries. It is not a pooled Spearman coefficient or a measure weighted by valid-query count. |
| [table47_valid_query_counts.png](figures/table47_valid_query_counts.png) | 4800 × 3300 | All 22 descriptor support counts, common to both modes, with percentage of 9,000 evaluation queries. Undefined descriptors remain missing and are not imputed as zero. |
| [table48_rank_region_lines.png](figures/table48_rank_region_lines.png) | 5100 × 3000 | Six representative descriptors in their original units. Values are medians across queries of the mean valid descriptor difference within each region. All six stored profiles are nondecreasing in both modes; differences between modes are largest at Rank 1. |
| [table48_heatmap_dualmode.png](figures/table48_heatmap_dualmode.png) | 4800 × 2550 | Two mode heatmaps for all six representative descriptors. Each row uses a common denominator across both modes: the maximum of that descriptor’s eight stored values. Exact displayed values remain in original units, so no cross-unit absolute magnitude comparison is implied. |
| [table48_nonlocal_minus_standard.png](figures/table48_nonlocal_minus_standard.png) | 4800 × 2550 | Cell numbers are raw Non-local minus Standard differences. Diverging colors use gap divided by the descriptor’s Standard Lower value to compare patterns across incompatible units; this denominator is fixed within each row. Tiny negative Middle/Lower gaps are retained, not clipped. |
| [alignment_summary_multipanel.png](figures/alignment_summary_multipanel.png) | 5760 × 3240 | Four views: descriptive group mean strength, all 22 descriptor medians compared between modes, land-cover rank-region lines in original units, and normalized mode gaps for all six representative descriptors. Panel (d) uses percentage of each descriptor’s Standard Lower difference, not percentage change from each region’s own value. |

## Top three recommendations

1. **table47_groupedbar_alignment_strength.png** — Best first slide for descriptor-wise variation. Positive strength makes the top three (mean elevation, building use, land cover), weak orientation/location descriptors, and small mode gaps easy to scan. All 22 descriptors remain visible.
2. **table48_rank_region_lines.png** — Best explanation of rank-region behavior. Six panels preserve original units and show both the Rank 1 separation and convergence in Middle/Lower. Use the whole slide for this chart.
3. **table48_nonlocal_minus_standard.png** — Best emphasis on the Standard vs Non-local difference. Its Rank 1 column stands out for all six descriptors, while Middle/Lower remain near zero. Explain that numbers are raw differences and colors are normalized by each descriptor's Standard Lower value.

For a single recap slide, use **alignment_summary_multipanel.png**. For an audience focused on signed correlation coefficients, the ranked dumbbell is an alternative to the positive-strength bars. For a broad thematic overview, the six-group summary is simpler than displaying 22 labels.

Quick comparison: `notes/contact_sheet.png`.

## Validation findings

- All 22 descriptors appear in Table 4-7 overview charts; all six representatives appear in the Table 4-8 line and heatmap charts.
- All 44 median rho values are negative. Standard is slightly more negative for all 22 descriptors, not merely on average.
- The strongest three Standard descriptors are mean elevation, building use composition, and land cover composition. Building orientation, road orientation, and location-dispersion descriptors occupy the weak end.
- All six representative profiles are nondecreasing across Rank 1 → Upper → Middle → Lower under both modes. This statement is only about the selected six; the dissertation reports exceptions among the full set of 22.
- For each of the six representatives, the largest absolute mode difference is at Rank 1. Middle/Lower differences are much smaller, with small negative differences retained.
- All 136 provided numerical values agree after rounding, and all 22 valid-query counts agree exactly.
- Source files and the inspected dissertation source have unchanged SHA-256 hashes. Canvas-bound checks and opaque-background checks passed. All PNGs were inspected in a contact sheet; key charts and the composite were opened individually. Overlapping draft headings were corrected before final export.

## Interpretation and limitations

1. Table 4-7 gives medians and **IQR widths**, not full distributions. No density, violin, invented observations, or median ± IQR/2 error bars were constructed. IQR widths are preserved in the clean CSV; these charts focus on median alignment.
2. A more negative rho means stronger correspondence. The positive-strength alternative is precisely `-median rho`, with larger values stronger. It is not an absolute correlation computed from new data.
3. Group summaries are simple unweighted means of descriptor-level strengths. They are neither pooled correlations nor valid-query-weighted estimates; groups also contain different numbers of descriptors. They do not establish inferential significance.
4. Table 4-8 values are medians across queries of the mean valid descriptor difference in each rank region. They are not the difference of query medians, individual samples, or region-wide pooled distances.
5. Units differ. The dual-mode heatmap colors divide each descriptor's values by its largest value across both modes and all four regions. This common per-descriptor scale preserves cross-mode comparison while avoiding comparison of POI counts directly with fractions. Cell labels retain original units.
6. The difference heatmap subtracts the full-precision Standard summary from the full-precision Non-local summary. Color is that difference divided by the same descriptor's Standard Lower summary. The composite displays this normalized quantity as percentages. These percentages are **not** percentage change relative to each rank region. All transformations are documented in the script and CSVs.
7. Differences computed before rounding may differ slightly from subtracting the printed tables. For example, the building-use Rank 1 difference rounds to +0.137 using the accepted values, whereas subtracting printed 0.241−0.103 gives 0.138. These are rounding effects, not altered input values. Tiny values displayed as +0.000 or −0.0% are rounding displays, not evidence of exact equality; full precision remains in the CSVs.
8. Missing/undefined descriptors were not replaced by zero. Support counts vary, from 7,739 to 9,000 valid queries in Table 4-7.
9. These are descriptive, post hoc alignment summaries from model-input characteristics, not independent ground truth or a causal analysis. The line connections link discrete rank regions, not equally spaced numerical ranks.

## Reproduction

```bash
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python /members/dhnyu/fuse/tmp/ppt_alignment_figures/scripts/render_alignment.py --output /members/dhnyu/fuse/tmp/ppt_alignment_figures_new
```

Use a new output directory. Existing PNGs are protected from overwrite. Dependencies: Python, numpy, pandas, pyarrow, matplotlib, Pillow. No GPU, model or targets execution is required.

## Final status

PASS. Eleven figure designs, each in PNG/SVG/PDF, plus clean CSVs, per-figure notes, plotting code and validation records. Dissertation files, accepted artifacts and original research results were not edited. No commit or push. No unresolved data mismatch. Research-pipeline tests were not run because this task only reads stored summaries and generates presentation files.
