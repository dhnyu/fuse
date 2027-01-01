#!/usr/bin/env bash
set -euo pipefail
source python/supplementary/context_final/env.sh
export MALLOC_ARENA_MAX=2
# A read-only union of completed runs. No prior run is a destination for new scores.
mkdir -p "$CX/view"
for f in "$CX"/{scenes.csv,bank,input,edges,ties,examples.json,dashboard.json} "$CX"/C*all "$PRIOR"/C*all;do
 if ! [[ -L $CX/view/${f##*/} ]]; then ln -sr "$f" "$CX/view/";fi
done
for a in C4 C5-3L;do for s in 101 202; do v="${a}_4_2_1_${s}_all"; if ! [[ -L $CX/view/$v ]];then ln -sr "$CX/$v" "$CX/view/";fi;done;done
export CX=$CX/view
export FUSE_PORT=${1:-8953}
exec "$FUSE_PYTHON" -X faulthandler "$S/serve.py"
