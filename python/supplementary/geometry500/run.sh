set -eu
test -n "${W:-}" && test -n "${F:-}" && test -n "${C:-}" || source python/supplementary/geometry500/env.sh
test -e "$F/exclusions.json"
test -e "$F/math.json"
test -e "$W/smoke/G4-152973715/done"
date -Is > "$W/start"
nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used --format=csv -l 1 > "$W/devices.csv" &
pid=$!
trap 'kill "$pid"' EXIT
python -u "$C/fit.py" 0 >"$W/fit0" 2>&1 &
a=$!
python -u "$C/fit.py" 1 >"$W/fit1" 2>&1 &
b=$!
wait "$a"; wait "$b"
date -Is > "$W/end"
