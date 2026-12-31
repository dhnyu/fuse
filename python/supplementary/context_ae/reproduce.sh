#!/usr/bin/env bash
# Use a new CX outside the repository. Re-enter that directory to resume.
set -euo pipefail
source python/supplementary/context_ae/env.sh
if [[ "$CX" == "$HOME/entity_context_20270101_0356" ]];then
 echo '재현 실행에는 별도 CX 경로를 지정하세요.' >&2
 exit 1
fi
mkdir -p "$CX"/{input,edges,bank,proof}
python "$CT/vectors.py"
python "$CT/links.py" 1 0 1127 2421 3421
python "$CT/links.py" 12
for split in training validation evaluation;do
 if ! test -f "$CX/bank/$split/done8" || [[ $split == evaluation && ! -f "$CX/bank/$split/done202" ]];then
    python "$CT/inputs.py" "$split"
 fi
done
if ! test -f "$CX/block_ready";then python "$CT/west.py";fi
python "$CT/audit_inputs.py" >"$CX/verify.log"
python "$CT/train.py" 0 smoke >"$CX/smoke_final.log"
bash "$CT/first.sh" 0 >"$CX/gpu0.log" 2>&1 & a=$!
bash "$CT/first.sh" 1 >"$CX/gpu1.log" 2>&1 & b=$!
wait "$a"; wait "$b"
python "$CT/next_runs.py" >"$CX/next.log"
python "$CT/check.py" >"$CX/check_final.log"
python "$CT/fm_cost.py" 1
mapfile -t jobs < <(for dir in "$CX"/C*/done; do basename "$(dirname "$dir")";done)
python "$CT/accelerate.py" 0 "${jobs[@]}" >"$CX/inference.log"
python "$CT/diagnose.py"
python "$CT/search_context.py"
python "$CT/finish.py"
python "$CT/collect.py"
