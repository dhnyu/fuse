#!/usr/bin/env bash
# Run from the repository root. Use a fresh directory to avoid mixing runs.
set -euo pipefail
export REL=${REL:-$HOME/spatial_relation_$(date +%Y%m%d_%H%M%S)}
source python/supplementary/spatial_relation/env.sh
mkdir "$REL"
mkdir "$REL/input" "$REL/measure"
python "$SR/extract.py" 1
python "$SR/extract.py" 96
python "$SR/features.py"
python "$SR/measure.py" 5 0 1 5 1127 1803
python "$SR/measure.py" 32
python "$SR/overlap.py" & overlap=$!
python "$SR/context.py" & context=$!
python "$SR/detail.py"
python "$SR/buffer.py"
python "$SR/aggregate.py"
wait "$context"
python "$SR/check.py"
python "$SR/bridges.py"
python "$SR/edge_types.py"
python "$SR/validation.py"
python "$SR/benchmark.py"
wait "$overlap"
echo "$REL"
