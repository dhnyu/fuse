#!/usr/bin/env bash
# Run from the repository root with the rgeo environment active.
set -euo pipefail
: "${AE:?Set AE to a fresh external run directory}"
source python/supplementary/entity_ae/env.sh
mkdir "$AE"
python "$S/data.py" > "$AE/data.log"
python "$S/inventory.py" > "$AE/inventory.log"
python "$S/panel.py" > "$AE/panel.log"
python "$S/smoke.py" > "$AE/smoke.log"
python "$S/train.py" 0 E3 E5 > "$AE/train0.log" &
left=$!
python "$S/train.py" 1 E4 > "$AE/train1.log" &
right=$!
wait "$left"
wait "$right"
python "$S/verify.py" > "$AE/verify.log"
python "$S/panel.py" E3 E4 E5
python "$S/evaluate.py" 0 E3 E4 E5 > "$AE/eval.log" &
left=$!
python "$S/reference.py" 1 > "$AE/ref.log"
wait "$left"
python "$S/probe.py" 0 > "$AE/probe.log" &
left=$!
python "$S/retrieval.py" 1 > "$AE/retrieval.log"
wait "$left"
python "$S/check_results.py" > "$AE/check.log"
