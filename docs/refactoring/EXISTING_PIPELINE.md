# EXISTING PIPELINE

Authoritative research: ~/dhnyu-masters-dissertation HEAD 886bc412db8f4046bcc3e4b912e4e4d6f3e7144c, current methodology and results Typst sources. User explicitly confirmed this source. Final models and runtime settings: config/ablation10.yml plus each model's effective_configuration.json and selected.json in /mnt/hdd002/dhnyu/fusedata/experiments/ablation10_20261119.

Current execution path: _targets_ablation10.R → targets/ablation10.R → R/ablation10_targets.R → scripts/ablation10.py → python/ablation10_pipeline.py / ablation10_runtime.py / ablation10_analysis.py. CLI stages prepare, smoke, train, infer, analyze, report. Prepare verifies ablation5 and ablation8 lineage and prepared caches. Five new/resumed model training stages are serialized through one GPU controller; execution uses two DDP ranks and GPU locks. Five parent models reuse frozen selected checkpoints and embeddings. Inference consumes original S10 scene inputs and emits normalized online pre-head 9000×256 arrays. Analysis writes retrieval and descriptor Parquet/CSV artifacts; report writes completion.json. Historical completion PASS is evidence of prior execution, not present refactoring acceptance.

Earlier main research stages: s00 authority → s01 scene index → s02 vector/raster observations and relations → s03 serialization → s04 augmentation / s05 queries → s06 model inputs → s08 plan. Maintenance is isolated. Full stage costs and complete executable lineage remain unmeasured.

Execution time: 2026-12-09T13:53:21.297074+09:00. Input commit: 94081aac4af8c3542cef9675dadc331fe77645d4. Prompt scope: preserve thesis methods/results while refactoring and validating FUSE; promote only after all gates.
