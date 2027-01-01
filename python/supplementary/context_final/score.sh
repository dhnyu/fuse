#!/usr/bin/env bash
set -euo pipefail
source python/supplementary/context_final/env.sh
[[ -f $CX/trained ]] || { echo "Use the recovery entry point for existing results"; exit 1; }
mapfile -t jobs < <(find "$CX" -maxdepth 1 -type d -name 'C*all' -printf '%f\n' |sort)
"$FUSE_PYTHON" -u "$CT/accelerate.py" 0 "${jobs[@]}"
"$FUSE_PYTHON" -u "$CT/readouts.py" gpu 0 "${jobs[@]}"
touch "$CX/scored"
