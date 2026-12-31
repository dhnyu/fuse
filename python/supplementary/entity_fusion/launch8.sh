#!/usr/bin/env bash
set -eu
source python/supplementary/entity_fusion/env.sh
test -s "$CF/phaseA.csv"
test "$(ls "$CF"/mlp_B_E7*.csv "$CF"/mlp_P_E7*.csv "$CF"/mlp_R_E7*.csv |wc -l)" = 36
python "$C/train8.py" 0 smoke >"$CF/smoke.log" 2>&1
python "$C/train8.py" 0 0 3 7 8 >"$CF/train0.log" 2>&1 &
p=$!
python "$C/train8.py" 1 1 2 4 5 6 >"$CF/train1.log" 2>&1
wait "$p"
