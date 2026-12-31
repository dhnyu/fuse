#!/usr/bin/env bash
set -eu
source python/supplementary/entity_fusion/env.sh
test "$(ls "$CF"/*/done|wc -l)" = 9
python "$C/probes.py" B 1 gpu > "$CF/B-mlp1.log" 2>&1 &
pid=$!
python "$C/efficiency.py"
python "$C/probes.py" B 0 gpu > "$CF/B-mlp0.log" 2>&1
wait "$pid"
