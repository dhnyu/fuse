#!/usr/bin/env bash
set -eu
pids=()
source python/supplementary/entity_fusion/env.sh
names=(E8-96 E8-64 E8-48 E8-96_101 E8-64_101 E8-48_101 E8-96_202 E8-64_202 E8-48_202)
for i in {0..8};do (
 until test -f "$CF/${names[i]}/done";do sleep 3;done
 bash "$C/post.sh" "$i"
) & pids+=("$!"); done
for pid in "${pids[@]}"; do wait "$pid"; done
