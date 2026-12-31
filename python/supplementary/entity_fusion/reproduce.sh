#!/usr/bin/env bash
# Requires the existing Stage 1 panels, 1.1-A taxonomy and 1.1-B checkpoints.
set -euo pipefail
: "${CF:?Set CF to a new directory outside the repository}"
source python/supplementary/entity_fusion/env.sh
mkdir "$CF"
python "$C/verify.py"
bash "$C/panel.sh" A &
a=$!
bash "$C/search.sh" A &
b=$!
bash "$C/effects.sh" A &
c=$!
bash "$C/scale.sh" A
wait "$a";wait "$b";wait "$c"
python "$C/phase_a.py"
bash "$C/launch8.sh"
python "$C/check8.py"
bash "$C/runpost.sh" &
post=$!
bash "$C/finish_gpu.sh"
wait "$post"
python "$C/cases.py"
python "$C/summary.py" validation
# Retain the original validation decision for confirmatory repeats.
cp "$C/selection.txt" "$CF/"
python "$C/summary.py"
