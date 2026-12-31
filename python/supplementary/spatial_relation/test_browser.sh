#!/usr/bin/env bash
set -eu
source python/supplementary/spatial_relation/env.sh
mkdir -p "$REL"/old{1,2,3}
python "$SR/browser.py" >"$REL/rel-browser.log" 2>&1
AE="$REL/old1" python "$S/browser.py" >"$REL/old1.log" 2>&1
ED="$REL/old2" python "$T/browser_dims.py" >"$REL/old2.log" 2>&1
CF="$REL/old3" python "$C/browser.py" >"$REL/old3.log" 2>&1
