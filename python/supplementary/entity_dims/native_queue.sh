#!/usr/bin/env bash
set -eu
source python/supplementary/entity_dims/env.sh
for v in "$@"; do
 if [[ $v != E3 ]];then until test -f "$ED/$v/done"; do sleep 5; done; fi
 if ! test -f "$ED/strata_$v.csv"; then python "$T/native.py" cpu "$v"; fi
done
