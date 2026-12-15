#!/bin/bash
set -euo pipefail
export PYTHONPATH=python NUMBA_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
py=/members/dhnyu/.conda/envs/rgeo/bin/python
for stage in infer rank descriptors probe; do
 "$py" "scripts/fm_sum_${stage}.py"
done
"$py" scripts/fm_sum_space.py FM-Sum
"$py" scripts/fm_sum_bundle.py
"$py" scripts/fm_sum_summary.py
