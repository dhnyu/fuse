set -eu
source python/supplementary/geoaug/env.sh
test -s "$T/pairs.csv"
test -s "$A/smoke/G6-152973715/done"
date -Is >"$A/start"
nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used --format=csv -l 2 > "$A/devices.csv" &
pid=$!
trap 'kill "$pid"' EXIT
python -u "$C/learn.py" 0 >"$A/g0.log" 2>&1 &
a=$!
python -u "$C/learn.py" 1 >"$A/g1.log" 2>&1 &
b=$!
wait "$a";wait "$b"
date -Is >"$A/end"
