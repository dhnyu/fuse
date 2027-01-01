#!/usr/bin/env bash
set -euo pipefail
source python/supplementary/context_final/env.sh
mkdir -p "$CX"/{ties,proof,metrics}
for x in scenes.csv bank input edges;do test -e "$CX/$x" || ln -sr "$PRIOR/$x" "$CX/$x";done
for s in 152973715 101 202;do
 for v in "C0_7_3_1_${s}_all" "C5-3L_4_3_1_${s}_all"; do test -e "$CX/$v" || ln -sr "$PRIOR/$v" "$CX/$v";done
done
for l in 0 1 2;do v="C5-3L_4_${l}_1_152973715_all";test -e "$CX/$v" || ln -sr "$PRIOR/$v" "$CX/$v";done
