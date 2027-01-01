source python/supplementary/spatial_relation/env.sh
export CT=python/supplementary/context_ae
export CX=${CX:-$FUSE_EXPERIMENT_ROOT/entity_context_20270101_0356}
export CPAPER=${CPAPER:-20270101_0356_entity_context}
export PYTHONPATH=$PWD/$CT:$PYTHONPATH
