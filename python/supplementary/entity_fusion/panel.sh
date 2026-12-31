set -eu
pids=()
source python/supplementary/entity_fusion/env.sh
test -s "$CF/verified.csv"
for i in 0 1;do python "$C/probes.py" "$1" "$i" gpu >"$CF/$1-mlp$i.log" 2>&1 & pids+=("$!"); done
for i in {0..8};do python "$C/probes.py" "$1" "$i" 9 >"$CF/$1-linear$i.log" 2>&1 & pids+=("$!"); done
for pid in "${pids[@]}"; do wait "$pid"; done
