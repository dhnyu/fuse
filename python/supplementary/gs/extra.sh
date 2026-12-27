set -eu
source python/supplementary/gs/env.sh
until test "$(find "$U/runs" -name done |wc -l)" -ge 15;do sleep 2;done
sleep 4
nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used --format=csv -l 3 >$U/extragpu.csv &
m=$!
trap 'kill "$m"' EXIT
python -u $J/train_gs.py 1 ext smoke >$U/extrasmoke.log 2>&1
python -u $J/selection.py ext >$U/sel_ext.log 2>&1 &
s=$!
python -u $J/score.py final >$U/score_ext.log 2>&1 &
g=$!
for i in 0 1; do python -u $J/train_gs.py $i ext >$U/ext$i.log 2>&1 & p[$i]=$!; done
wait "${p[0]}";wait "${p[1]}";wait "$s"; wait "$g"
