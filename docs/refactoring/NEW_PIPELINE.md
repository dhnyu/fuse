# Phase 2 implemented pipeline

`_targets.R` selects thesis/adopt, validation, raw-pilot, augmentation-pilot, train/resume or descriptor profiles. `scripts/run_pipeline.R` accepts a profile and optional YAML. Default thesis profile launches no training/smoke. Config-driven fresh producer supports existing model factories and rejects unsupported settings.

Actual graphs: default 12 targets/21 edges; prepared fresh producer 17 targets/27 edges; raw-road pilot 10/11; bank 8/8; descriptors 8/8. Registry and actual edges are stored in phase2_results.json. Separate external stores and immutable stage namespaces preserve historical assets.

Raw road ZIP conversion and clipping are real, but do not yet produce multimodal model inputs. New P4 bank production is real, but its output does not yet feed a new prepared-cache adapter. Fresh/resume training therefore uses accepted prepared data. It performs selection, original evaluation inference, retrieval and diagnostic outputs. Independent 22-descriptor generation uses original P3 geography and current pinned Appendix/table definitions.

Full B/R/P/raster/relations/Fourier producer integration, full raw end-to-end execution, UMAP/variogram/MC1–MC8 and native Inspector bundle generation remain pending. See FINAL_REPORT.md for the latest measured scope; do not infer completion from a target definition alone.
