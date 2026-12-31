set -eu
pids=()
source python/supplementary/entity_fusion/env.sh
n=12
if [[ $1 == B ]];then n=9;fi
for ((i=0;i<n;i++));do python "$C/neighbors.py" "$1" "$i" "$n" >"$CF/$1-search$i.log" 2>&1 & pids+=("$!"); done
for pid in "${pids[@]}"; do wait "$pid"; done
