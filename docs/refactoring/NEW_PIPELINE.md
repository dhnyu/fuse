# Implemented canonical pipeline

Current scope: legacy thesis compatibility, retrieval, real checkpoint inference regression and prepared-data DDP smoke. This is not the complete raw-to-thesis production pipeline.

`_targets.R` sources `R/canonical_pipeline.R` and `targets/canonical_research.R`. `config/thesis_pipeline.yml` selects final 256-dimensional models and explicit rgeo Python. `_targets_ablation10.R` is a compatibility alias. Maintenance remains separate. The default store is external and distinct from historical stores.

The implemented graph contains 17 targets and 34 edges: configuration file/scoped values, model branches, external legacy files, checksum/configuration adoption, scoped evaluation and inference sources, prepared manifests, retrieval, inference regression, training smoke and experiment completion manifest. GPU work serializes under one controller and shared locks. No raw/scene/bank producers are depicted as implemented.

See [FINAL_REPORT.md](FINAL_REPORT.md), the Phase 1 machine-readable manifest/edges/results and `artifacts/targets-network-canonical/targets-network.html` for current execution evidence. Full training, geographic preprocessing, descriptors and thesis/Inspector output integration remain pending.
