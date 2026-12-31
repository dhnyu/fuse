#!/usr/bin/env bash
# Start once per E8 run after the encoder-only reload check.
set -eu
source python/supplementary/entity_fusion/env.sh
i=$1
v=$(python -c "from stages import fresh;print(fresh[$i])")
test -f "$CF/$v/done"
python "$C/probes.py" B "$i" 9 >"$CF/B-linear$i.log" 2>&1 &
a=$!
python "$C/neighbors.py" B "$i" 9 >"$CF/B-search$i.log" 2>&1 &
b=$!
python "$C/influence.py" B "$i" 9 >"$CF/B-effects$i.log" 2>&1 &
c=$!
python "$C/scaled.py" B "$i" >"$CF/B-scale$i.log" 2>&1 &
d=$!
python "$C/native8.py" cpu "$v" >"$CF/B-native$i.log" 2>&1
wait "$a";wait "$b";wait "$c";wait "$d"
