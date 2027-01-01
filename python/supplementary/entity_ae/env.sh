# Source from the selected code snapshot. Experiment paths are independent of the login home.
if [[ $(hostname -s) == songlab ]]; then
    echo "Research computation on the Controller is disabled. Use scripts/remote/run_worker.sh." >&2
    exit 74
fi
: "${FUSE_ROOT:?Set FUSE_ROOT to the Worker project directory}"
export FUSE_EXPERIMENT_ROOT=${FUSE_EXPERIMENT_ROOT:-$FUSE_ROOT/experiments}
export FUSE_DATA_ROOT=${FUSE_DATA_ROOT:-$FUSE_ROOT/data}
export FUSE_RUNTIME_ROOT=${FUSE_RUNTIME_ROOT:-$FUSE_ROOT/runtime}
export FUSE_PYTHON=${FUSE_PYTHON:-$FUSE_ROOT/env/bin/python}
export FUSE_RSCRIPT=${FUSE_RSCRIPT:-$FUSE_ROOT/report-env/bin/Rscript}
export S=python/supplementary/entity_ae
export AE=${AE:-$FUSE_EXPERIMENT_ROOT/entity_ae_20270101_0117}
export D=${D:-$FUSE_DATA_ROOT/fusedata}
export IP=${IP:-$FUSE_EXPERIMENT_ROOT/ip_seoul_20261231_2102}
export W=${W:-$D/experiments/post_defense/entity_inspector/20261228_1312}
export BASE=${BASE:-$D/experiments/post_defense/fm500/20261227_1551/FM0-152973715}
export FUSE_FM=${FUSE_FM:-$FUSE_ROOT/code/fuse-fm500}
export PYTHONPATH=$FUSE_FM/python:$PWD/$S:$PWD/python/supplementary/common:$PWD/python
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 ARROW_NUM_THREADS=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
export CUBLAS_WORKSPACE_CONFIG=:4096:8
export REPORT=20270101_0133_entity_ae
