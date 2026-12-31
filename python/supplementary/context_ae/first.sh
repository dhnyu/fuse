#!/usr/bin/env bash
set -eu
source python/supplementary/context_ae/env.sh
declare -a models
if [[ $1 == 0 ]];then models=(C3 C4 C3-3L C1a C1b C0 C2);else models=(C5 C5-3L);fi
jobs=()
for m in "${models[@]}";do jobs+=("${m}_7_3_1_152973715_all");done
if [[ $1 == 1 ]];then
 for m in C0 C1b C3; do for s in 101 202;do jobs+=("${m}_7_3_1_${s}_all");done;done
fi
python "$CT/train.py" "$1" "${jobs[@]}"
