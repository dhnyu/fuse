# Supplemental S10 retrieval viewer

## Current serving: official-color publication, port 8765 only

The official-color presentation reuses the accepted **100-query, 28-model**
scientific baseline `viewer_eb2cd9af73816e89b1390ded`, acceptance
`s10_acceptance_e41bb7c33d2ae4171a1f2c59`, query manifest
`s10_queries_d8875a530a769040d5ec7fb3`. Scientific baseline files remain immutable.
The active presentation is selected by `config/retrieval_publication_viewer.json`
after complete output QC and real HTTP browser validation. Its config, presentation
receipt, population QC, and browser validation hashes are pinned there.

```sh
python scripts/serve_s10_viewer.py
python scripts/serve_s10_viewer.py --check
```

Open **http://127.0.0.1:8765/?model=main&mode=standard**. The helper starts a
foreground localhost server if the port is free, or verifies an identical
existing server. It never kills another listener or selects a fallback port.
Use a fresh tab or Ctrl+Shift+R when replacing a previously loaded presentation.
For remote access, retain port 8765 and use SSH forwarding as before.

Validation of a new full presentation (fresh validation output paths required):

```sh
python scripts/validate_retrieval_publication_release.py --viewer /path/to/new/viewer
python scripts/validate_retrieval_publication_release.py --viewer /path/to/new/viewer --browser
```

The second command uses the actual server on 127.0.0.1:8765 and requires HTTP
config bytes to match the specified output. No browser interception is used for
release validation. The earlier query-revision validator remains a tool for the
immutable scientific baseline, not the new presentation receipt format.

## Historical publication contracts

The sections below document earlier 30-query generations, not the current
serving workflow. Their publishers and scientific validators are not needed to
serve or validate the current 100-query viewer. Legacy browser validators also
bind only 8765 and fail if it is occupied; do not run them against the current
production server or stop it to reproduce historical displays.

The historical band publication entrypoint is `build_bands.py`. It publishes **separate supplemental
band evidence**, then an artifact-only viewer. It never executes formal S10,
loads checkpoints, runs inference/Fourier features, or preprocesses original data.
The parent remains `s10_acceptance_5471f74031f267c4253df231`.

## Full-order bands

Band positions and the five-column comparison DOM/strip come from the historical
retrieval inspector at `10c02e4`. Its source CSS is preserved as
`legacy_retrieval_10c02e4.css`; only comparison rules are copied into the output.
Live augmentation-inspector header/control styles and the existing detailed
summary renderer are retained.

The default columns are Query | Rank 1 / Most similar | Top band (10) |
Middle band (10) | Bottom band (10). Each band has the original 5×2 compact strip;
clicking a thumbnail replaces that column's vector/raster/attribute/detail scene.

For each model/query/mode, accepted normalized vectors are ordered over the full
9,000 evaluation gallery by cosine descending, scene ID ascending. Self is
excluded; non-local additionally requires geographic distance ≥2,000m. If the
eligible count is N:

- Rank 1: full eligible rank 1.
- Top: ranks 2–11.
- Middle: 10 ranks starting at `floor((N−10)/2)+1` (legacy definition).
- Bottom: ranks N−9 through N.

All formal Top50 rows must match exactly before publication. Only the 31 selected
rows per model/query/mode are published, with eligible count, actual full rank,
scene ID, cosine score and geographic distance. `band_evidence_receipt.json`
binds accepted embedding IDs, source hashes and band-selection implementation;
it does **not** replace formal acceptance. The browser cannot reconstruct ranks.

## Display sources and raster scaling

Existing scene JSONs from `viewer_f8d14a826a75bc8451f219c5` are reused unchanged.
New band scenes read the already persisted S10 original-input tensors and exact
SHA-bound P3 parent vector records. Previously clipped observed geometry is only
serialized to SVG using the existing renderer; no clipping, reprojection, input
tensorization, spatial join or scientific raster derivation is performed.

Every scene uses the same display path: LC 22×100×100 stored fractions become the
same fraction-blended 100×100 PNG as earlier; DEM uses the stored standardized
17×17 values. Previously generated PNG bytes are reused whenever present. No
new dominant-class assignment or normalization occurs. LC scene-comparison
canvases use device-pixel-sized backing stores with `imageSmoothingEnabled=false`;
DEM images use continuous browser display scaling. Scientific values are never
resampled or changed. Fraction-mixture colours already exist in the stored
display; nearest scaling does not remove those colours.

Detailed summaries are unchanged: actual stored SVG entities coloured by POI L1,
building use/structure, road rank, and raw LANES, plus the existing LC display and
legends. Unknown categories remain gray. Lane values come directly from the
accepted parent payload, verified against ordered road entity IDs; they are not
recovered from standardized values. All models show common original scene
context, including modalities a selected model may not consume.

## Publish and inspect

```sh
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python tools/retrieval_inspector/supplemental/build_bands.py \
  --generation /mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10/s10gen_a24b979d4c1557387cbbec35 \
  --output-root /mnt/hdd002/dhnyu/fusedata/retrieval_data/reduced/s10_viewers
```

Use the current serving instructions above. Localhost/HTTPS is required for browser checksum
verification; file:// is unsupported. Missing/corrupt artifacts fail closed.
`--smoke` publishes a noncanonical one-query/main preview, using the same complete
eligible ordering. Existing directories are never overwritten. Only a complete
`viewer_receipt.json` marks a finished publication; interrupted outputs must not
be served. Scientific and previous supplemental generations are immutable.

```sh
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python scripts/validate_s10_bands_viewer.py \
  --viewer /path/printed/by/publisher --generation /path/to/accepted/generation \
  --audit-output /tmp/s10-bands-validation.json
pytest -q tests/python/test_s10_retrieval_bands.py
```

The earlier `build.py` and its tests remain available for reproducing prior
six-column display contracts; new band views use `build_bands.py`. Neither invokes
the targets graph. No target store or network change is required.

## Scene-center locations (metadata-only publication)

For the accepted legacy-band viewer `viewer_f33db05a1507064733ee8702`, use the
separate location publisher. **Do not rerun `build_bands.py` to add locations**:
that older publisher reconstructs bands from embedding arrays. The location
publisher has no model/scientific imports and consumes existing band bytes only.

```sh
python tools/retrieval_inspector/supplemental/build_locations.py
python scripts/validate_s10_locations_viewer.py \
  --viewer /path/printed/by/location/publisher \
  --audit-root /mnt/hdd002/dhnyu/fusedata/tmp/fuse/location-browser-audit
python -m pytest -q tests/python/test_s10_viewer_locations.py
```

`config/s10_viewer_locations.json` pins the parent acceptance, viewer receipt,
band receipt, accepted gallery, and all five shapefile components for each of the
2025-06-30 district and administrative-dong sources. Existing pins must not be
silently refreshed when a source changes. Source checksum mismatch fails closed.

The R `sf` helper reads the accepted gallery's full-precision EPSG:5186 easting /
northing centers, transforms once to OGC:CRS84 longitude/latitude and EPSG:5179,
and uses `st_covered_by` against the boundaries. PROJ network access is disabled.
Zero matches and shared-boundary matches have explicit unavailable/ambiguous
metadata, with all candidate names/codes retained and no nearest fallback.
Hierarchy mismatch fails. This Seoul publication requires 9,000 unique matches
at both levels before publishing; exceptions are not filled automatically.

`location_metadata.json` contains one row keyed by each of the 9,000 gallery
scene IDs, independently of model/query/mode. `ADM_NM` is preserved as an
administrative-dong name, e.g. 독산1동, never converted to a legal-dong name or
street address. Geographic coordinates remain full precision in the sidecar;
only browser text rounds them to five decimals. Every visible column has the
same location slot before Vector data, updated from its selected scene ID.

The publisher verifies every parent display-file checksum, copies assets as
unchanged bytes (not writable hard links), and writes a **new** immutable viewer
directory. Parent scenes, band query JSON, SVG and embedded raster bytes remain
identical. A new supplemental receipt binds the location sidecar, source/library
versions, code and output hashes; it is not a new S10 scientific acceptance.
The receipt is written last. Never serve incomplete directories without it.
An existing identical generation is validated/reused; differing bytes fail.

The historical location validator starts its own HTTP server on 127.0.0.1:8765 and Chromium, failing on conflicts. It
checks immutable byte reuse, gallery-center bindings, query/model/mode switches,
all three bands, the five documented examples, status rendering, layout,
rasters/thematic panels and controls. It does not load checkpoint/tensor payloads
or compute ranks. Browser screenshots and validation JSON belong outside Git.

## Publication presentation revision (November 2026; official palette selected)

`python/retrieval_publication.py` is the common map/Icicle renderer, using the
accepted 500 m SVG and SHA-bound P3 attributes. `retrieval_publication_sources.py`
reads the original population; `retrieval_publication_legends.py` exports the
same mappings as 300-DPI PNG, SVG and PDF. Configuration and frozen English
metadata are in `config/retrieval_publication_{style,english}.json`.
The scientific baseline root remains unchanged; the separate presentation is selected by the serving config.

The user selected **official colors** on 2026-11-19. Official 22-class colors
are now the default in both configuration and the builder. Accepted 22-channel
fractions, 100×100 alignment and mixture semantics remain unchanged. The earlier
comparison pilot documents that the old Inspector used a historical palette.
Explicit `--lc-policy compare` and `--lc-policy preserve` remain available for
reproducing that display audit; neither is the default.

Read-only population audit (one worker/native thread):

```sh
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python scripts/build_retrieval_publication.py \
  --audit-only --output /mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/retrieval_publication/NEW_AUDIT
```

Bounded official-color pilot (eight representative scenes plus the first accepted
query's 31 main/standard band scenes; 39 distinct scenes):

```sh
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python scripts/build_retrieval_publication.py \
  --audit /path/to/NEW_AUDIT/population_audit.json \
  --output /mnt/hdd002/dhnyu/fusedata/analysis_data/reduced/retrieval_publication/NEW_PILOT
python scripts/validate_retrieval_publication.py --directory /path/to/NEW_PILOT
python scripts/validate_retrieval_publication_ui.py --pilot-directory /path/to/NEW_PILOT
```

Every output path must be new. Browser validation uses Chromium interception
of the canonical localhost URL, starts no listener, and alters no production
files. It verifies the original 100-query/28-model controls, rank-1/band IDs,
selection updates, the full-path dialog, English labels and 300-DPI downloads.
The intercepted browser is a test harness, not a production publication.

After the pilot passes, `--publish-viewer --lc-policy official` generates a new
full presentation directory. It copies existing query/ranking evidence without
embedding or ranking imports. `publication_receipt.json` binds source/code/output
hashes; it is a presentation receipt, not scientific acceptance. The complete
release QC checks every scene and all ranking files; the live browser check
exercises query/model/mode changes, band selection, hierarchy and PNG exports.
Do not run historical ranking publishers to refresh presentation.

The global A9 selection counts each `source_entity_id` once across all 12,421
accepted originals, with source-code/category-key tie breaking. Colors are
opaque; missing is separate from valid `Other`. Roads use raw positive integer
LANES (1–8 observed), width `0.55 + 0.55 * LANES` in the 500-unit SVG frame;
invalid lanes use a separate dashed width. POI radius is 1.68 SVG units, 1.4×
the prior radius, without coordinate changes. DEM uses accepted `raw_mean_m`,
viridis, the full population valid-cell range, and a 19%-width bottom-right
inset. Flat urban terrain consequently has little color variation.

The English mapping retains all original labels/codes and distinguishes
source paths. A9 and L1/L2 labels are editorial translations; deeper POI
labels use frozen machine-assisted candidates with targeted terminology
corrections. Coverage, Korean leakage and duplicate-label checks pass, but
independent bilingual certification of every deep taxonomy term is not claimed.
No network translation occurs during rendering. The original Korean location
names remain in location metadata; publication panels show administrative codes
and coordinates in English.

Unified maps remain at the fixed 500 m extent. Existing detailed vector panels
retain their linked zoom behavior. Downloaded scene maps always export the
complete five-modality publication composition; graph JSON retains raw six-level
states and source/local entity IDs. No jitter, clustering, deduplication of POIs,
scientific raster resampling, target changes or inference is performed.
