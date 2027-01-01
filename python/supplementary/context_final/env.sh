source python/supplementary/context_ae/env.sh
export FC=python/supplementary/context_final
export PRIOR=${PRIOR:-$FUSE_EXPERIMENT_ROOT/entity_context_20270101_0356}
export CX=${FINAL_ROOT:-$FUSE_EXPERIMENT_ROOT/context_final_20270101_0442}
export PAPER=20270101_0442_context_final
export PYTHONPATH=$PWD/$FC:$PYTHONPATH
