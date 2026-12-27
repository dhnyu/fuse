set -eu
source python/supplementary/obj/env.sh
test ! -e "$X/runs" || { echo 'Use a fresh output directory'; exit 1; }
python $L/restore.py
python $L/val_geo.py
python $L/train_pairs.py
cp --sparse=always "$U/spatial.bin" "$U/seen.npy" "$X/"
python $L/run_obj.py 0 smoke
python $L/check_obj.py
bash $L/start.sh
(while tmux has -t =obj_train0 2>/dev/null || tmux has -t =obj_train1 2>/dev/null;do nvidia-smi --query-gpu=timestamp,index,utilization.gpu,memory.used --format=csv,noheader,nounits >>"$X/gpu.csv";sleep 5;done) &
python $L/assess.py &
python $L/extra_obj.py &
python $L/grid.py &
python $L/relations.py &
python $L/verify.py &
while [ ! -f "$X/queries.npy" ];do sleep 1;done
python $L/pressure.py &
while tmux has -t =obj_train1 2>/dev/null;do sleep 3;done
python $L/cross_obj.py 1 &
wait
mkdir -p "$Y/figures"
bash $L/finalize.sh
python $L/paper.py
