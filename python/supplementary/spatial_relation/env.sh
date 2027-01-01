source python/supplementary/entity_fusion/env.sh
export SR=python/supplementary/spatial_relation
export REL=${REL:-$FUSE_EXPERIMENT_ROOT/spatial_relation_20270101_0322}
export DOC=${DOC:-20270101_0322_spatial_relation}
export PYTHONPATH=$PWD/$SR:$PYTHONPATH
