# CONFIGURATION SCHEMA

Current executed schema: config/ablation10.yml schema_version 1, ten model identifiers, output_root/store/log_root, prepared/canonical caches, parent study, configuration IDs and display aliases. Scientific settings include d=d_c=256, K_aug=8, EMA=.999, peak LR=.001, world_size=2, per_rank_batch=16, maximum_epochs=200, validation_interval=5 and patience=4. Thesis results/01 source confirms these principal settings, global batch 32, FIFO capacity 8192, AdamW decay 1e-4, clipping 1.0 and warmup 10 epochs.

Existing training configurations must be resolved without replacing original model-specific seeds. Strict new schema and inheritance are pending; no new default values or experimental methods introduced.

Execution time: 2026-12-09T13:53:21.297074+09:00. Input commit: 94081aac4af8c3542cef9675dadc331fe77645d4. Prompt scope: preserve thesis methods/results while refactoring and validating FUSE; promote only after all gates.
