## Canonical research pipeline (Phase 3)

`_targets.R` is the common research entrypoint. The default adopts verified
thesis assets; it launches no raw-data rebuild, GPU training or smoke test.
`config/thesis_pipeline.yml` specifies all **9,000** evaluation queries.
The six-query runs below are functional pilots, not thesis performance results.

```sh
Rscript scripts/run_pipeline.R adopt
Rscript scripts/run_pipeline.R e2e config/e2e_pilot.yml
Rscript scripts/run_pipeline.R geographic config/geographic_pilot.yml
Rscript scripts/run_pipeline.R inspector
```

The connected `e2e` profile reads actual accepted multimodal P3 observations:
32 training, six validation and six evaluation scenes at 500 m. It generates
32 × two fresh P4 views, tensorizes those new deltas with the existing model-data
kernel, trains for one update on two GPUs, selects a checkpoint, infers the
unaugmented evaluation scenes, regenerates 22 descriptors, retrieves scenes and
writes diagnostic outputs plus a resolved experiment manifest. Training tensors
come from the new bank. Fixed P5 validation queries and the same parent release's
training-fitted normalization/vocabulary/augmentation resources remain explicit,
hashed inputs. This is a bounded subset of that release, not a new dataset fit.

For a supported pilot, copy only `config/e2e_pilot.yml`; change `experiment_id`,
`output_root`, augmentation profile and supported training settings. Pipeline
code stays shared. Profiles are `main_1.0x`, `weak_0.5x`, `strong_2.0x`; the
current DDP path requires two GPUs, global batch 32 and d=d_c=256. Use at least
32 distinct training scenes, two views and two validation scenes. Unsupported
pooling/dimension/sampling options fail; they are not implemented pilot methods.
The explicit pilot `nccl_p2p_disable` setting makes no production speed claim.

An incomplete connected run resumes with the identical configuration/identity:

```sh
FUSE_TRAIN_MODE=resume Rscript scripts/run_pipeline.R e2e config/e2e_pilot.yml
```

Completed identities are checksum-verified and reused. The older `train` and
`resume` profiles intentionally consume the accepted prepared cache; use `e2e`
when testing a newly generated bank. Every profile has an external targets store.
Python is explicitly selected in `config/thesis_pipeline.yml`; rgeo is retained.
Subprocess errors fail the target and are recorded under `logs/`.

`geographic` recomputes building/road/POI membership and clipping, environmental
backgrounds, scene rasters and relation graphs from the five manifest-verified
Seoul preprocessing outputs. Its explicit centers/splits and 500/250 m windows
are configuration-driven. The 250 m run establishes technical compatibility
only. The numeric observation bundle is not yet connected to new P3 acceptance,
training-fitted resources, fixed queries and prepared training. **E2E-B remains
incomplete**; nationwide raw ZIP reconstruction is not part of this profile.

`inspector` invokes the existing native ten-model Composite C bundle producer in
an isolated namespace. It verifies 1.8 million Standard/Non-local ranking rows,
shares existing geometry assets, and never starts/stops the server. The pilot
CSV/PNG/HTML produced by `e2e` is a separate diagnostic output.

Current UMAP, PCA/Moran, variogram, Top-10/Random and final MC1–MC8 regeneration
are not yet unified in this DAG. The retained historical ten-model analysis has
seven contrasts and must not be relabeled as the dissertation's eight contrasts.
Existing accepted analyses and user-owned revision scripts remain preserved.

Inspect the actual implemented graph without execution:

```sh
FUSE_PROFILE=e2e FUSE_PRODUCER_CONFIG=config/e2e_pilot.yml Rscript -e 'targets::tar_manifest(); targets::tar_validate()'
```

Updated HTML networks are under `artifacts/targets-network-canonical/`.
Timestamped Phase 3 results, promotion blockers and exact executed scope are in
`reports/`; machine-readable evidence is in `docs/refactoring/phase3_results.json`.
No main merge or remote push is performed.

# fuse

`fuse` implements the current reduced-lineage spatial scene representation
pipeline. The dissertation `reduced` branch is the scientific authority.

## Layout

- `R/`: reusable R methodology and pipeline-support functions.
- `targets/`: thin stage-oriented target declarations.
- `python/`: current model, training, and evaluation libraries.
- `scripts/`: operator-facing entrypoints and explicit retirement guards.
- `config/`: current scientific, runtime, and schema contracts.
- `tests/`: current unit/contract tests and minimal fail-closed guard tests.
- `reports/`: audits and validation records.
- `blueprint/targets_implementation_blueprint.md`: current target architecture.

The main research graph is `_targets.R`, with stages s00-s08. It is separate
from the Seoul canonical-data maintenance graph in `_targets_maintenance.R` and
its independent targets store.

Dedicated current entrypoints are:

- `_targets_training.R` for the s09 campaign in the dedicated
  `/mnt/hdd002/dhnyu/fusedata/targets/fuse-training-s09` store. The guarded
  operator command is `Rscript scripts/run_training_targets.R campaign`.
  Append-only campaign/per-run progress and separate worker streams are written
  under `logs/s09/`; `logs/s09/current_status.txt` is updated atomically.
- `_targets_retrieval_visualization.R` for S10 deterministic retrieval visualization
  over the 28 accepted S09 models (30 fixed queries, common 9,000-scene gallery).
- `_targets_evaluation.R` for S11 evaluation, currently fail-closed pending separate
  lineage repair. S10 does not select models or alter the S11 protocol.

The previous s11 downstream implementation is retired pending a from-scratch
redesign; no active s11 target entrypoint is retained. P9 v1 execution remains
fail-closed through the centralized R/Python retirement guards and the
operator-facing retirement CLIs. Obsolete root retirement entrypoints are not
retained as executable files.

## Current scientific contract

- Off-grid scenes: 10,000 total, 1,000 validation and 9,000 evaluation.
- Main model dimensions: `d = d_c = 128`.
- Objective: symmetric scene-level contrastive learning only.
- Formal study: 11 unique OFAT configurations and 17 compared models.
- Information-preservation and reconstruction subsystems are absent.

See `config/current_methodology.yml` and the current P0 methodology authority
for the complete machine-readable contract.

## Validation

### S09 SSD read replica

The canonical HDD cache remains the immutable authority. An optional SSD copy
changes only physical prepared/geometry/DS reads, for training and validation.
P1 scene centers and lineage metadata still resolve from current accepted parents.
No bind mount, symlink, targets-store editing, or scientific cache rebuild is needed.

```bash
CANONICAL=/mnt/hdd002/dhnyu/fusedata/models/reduced/formal_training/prepared_cache/s09cache_dc4e9e271e40ffe8ae17967c
REPLICA="$HOME/fuse-cache/s09cache_dc4e9e271e40ffe8ae17967c"
python scripts/s09_cache_replica.py plan --canonical-root "$CANONICAL"
python scripts/s09_cache_replica.py copy --canonical-root "$CANONICAL" --read-root "$REPLICA"
python scripts/s09_cache_replica.py verify --canonical-root "$CANONICAL" --read-root "$REPLICA"
```

Copy is sequential and verifies every destination byte against accepted hashes
before creating `replica_verified.json`. It preserves the HDD original. Existing
complete destination files are verified and reused, never overwritten. Corrupt
files or an interrupted `.copying` file stop the operation and remain evidence;
use a fresh destination parent or explicitly investigate before retrying. Space
checking reserves an additional 1 GiB. A full copy/verify is substantial HDD I/O;
schedule it separately from competing raster jobs.

Only after full replica verification and separate training authorization:

```bash
FUSE_S09_CACHE_READ_ROOT="$REPLICA" Rscript scripts/run_training_targets.R campaign
```

An unset variable preserves canonical reads; an explicitly empty, missing,
unverified or mismatched root fails closed before formal GPU launch. There is no
automatic HDD fallback. Startup verifies all inventory sizes and metadata hashes;
prepared payloads are hashed at consumption, and geometry/DS retain their existing
payload hash checks. The runtime records physical placement in per-run
`.cache_read.jsonl` evidence. `verify` explicitly rehashes the entire replica.

Placement does not change S08 or the accepted cache identity. The implementation
is S09 runtime-bound and requires fresh campaign authorities after this repair;
do not reuse the interrupted old campaign's results/checkpoints. No scientific
target declarations or S01-S08 paths change. Verify main-store currentness before
any future formal launch. Do not commit replica data, receipts or logs.

Inspect a graph without executing targets:

```bash
Rscript -e 'targets::tar_manifest(script = "_targets.R")'
Rscript -e 'targets::tar_validate(script = "_targets.R")'
Rscript tools/targets-network/render_targets_network.R
```

Run unit tests:

```bash
Rscript -e 'testthat::test_dir("tests/testthat")'
pytest -q
```

Production execution is deliberately separate from validation. Do not run a
large or GPU target until its fixture/pilot checks and current authority gates
pass. Immutable artifacts are published only after staging and QC; historical
artifacts are never rewritten or relabeled.
