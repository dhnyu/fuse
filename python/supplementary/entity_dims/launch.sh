#!/usr/bin/env bash
set -eu
source python/supplementary/entity_dims/env.sh
python "$T/smoke_dims.py" > "$ED/smoke.log" 2>&1
python "$T/fit.py" 0 E3-Fixed-L6 E7-128 E7-32 >"$ED/base0.log" 2>&1 &
p=$!
python "$T/fit.py" 1 E3-Fixed-L5 E7-96 E7-64 >"$ED/base1.log" 2>&1
wait "$p"
python "$T/fit.py" 0 E7-128_101 E7-32_101 E7-96_202 E7-64_202 >"$ED/extra0.log" 2>&1 &
p=$!
python "$T/fit.py" 1 E7-96_101 E7-64_101 E7-128_202 E7-32_202 >"$ED/extra1.log" 2>&1
wait "$p"
