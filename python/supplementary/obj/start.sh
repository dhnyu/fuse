set -e
source python/supplementary/obj/env.sh
for g in 0 1; do
 tmux new -e "OBJ_RUN=${OBJ_RUN:-20261227_1511}" -ds obj_train$g "source $L/env.sh; python -u $L/run_obj.py $g >$X/train$g.log 2>&1"
done
