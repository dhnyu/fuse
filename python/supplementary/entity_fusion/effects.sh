set -eu
pids=()
source python/supplementary/entity_fusion/env.sh
for i in {0..5};do python "$C/influence.py" "$1" "$i" 6 >"$CF/$1-effects$i.log" 2>&1 & pids+=("$!"); done
for pid in "${pids[@]}"; do wait "$pid"; done
