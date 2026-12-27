set -eu
source python/supplementary/gs/env.sh
test -s "$V/checks.json"
test -s "$U/smoke/B-152973715/done"
grep -q 'rank done' "$U/base.log"
python -u $J/score.py >$U/score.log 2>&1
nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used --format=csv -l 3 >$U/gpu.csv &
m=$!
trap 'kill "$m"' EXIT
for i in 0 1; do python -u $J/train_gs.py $i >$U/g$i.log 2>&1 & p[$i]=$!; done
wait "${p[0]}"; wait "${p[1]}"
