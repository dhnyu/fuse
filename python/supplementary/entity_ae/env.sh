export S=python/supplementary/entity_ae
export AE=${AE:-$HOME/entity_ae_20270101_0117}
export D=/mnt/hdd002/dhnyu/fusedata
export IP=$HOME/ip_seoul_20261231_2102
export W=$D/experiments/post_defense/entity_inspector/20261228_1312
export BASE=$D/experiments/post_defense/fm500/20261227_1551/FM0-152973715
export PYTHONPATH=$HOME/fuse-fm500/python:$PWD/$S
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 ARROW_NUM_THREADS=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
export CUBLAS_WORKSPACE_CONFIG=:4096:8
export REPORT=20270101_0133_entity_ae
