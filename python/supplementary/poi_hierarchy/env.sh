source python/supplementary/entity_ae/env.sh
export H=python/supplementary/poi_hierarchy
export PH=${PH:-$FUSE_EXPERIMENT_ROOT/poi_20270101_0202}
export PYTHONPATH=$PWD/$H:$PYTHONPATH
export TITLE=20270101_0202_poi_hierarchy
