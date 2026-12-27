source python/supplementary/gs/env.sh
export L=python/supplementary/obj X=$D/experiments/post_defense/obj/${OBJ_RUN:-20261227_1511} Y=reports/${OBJ_RUN:-20261227_1511}_obj
export PYTHONPATH=$L:$PYTHONPATH
mkdir -p "$X" "$Y"
