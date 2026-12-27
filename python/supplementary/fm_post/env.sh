source python/supplementary/obj/env.sh
export F=$HOME/fuse-fm500 R=$D/experiments/post_defense/fm500/20261227_1551 Y=reports/20261227_1551_fm500 FAST=/dev/shm/fm500_20261227_1551
export PYTHONPATH=$F/python:$PYTHONPATH NCCL_P2P_DISABLE=1 NCCL_IB_DISABLE=1 NCCL_SOCKET_IFNAME=lo
if [[ -f $FAST/val/00000.pt ]];then export V_ROOT=$FAST;fi
export P=python/supplementary/fm_post OUT=$R/../20261227_2113_eval REPORT=reports/20261227_2113_fm_post
export PYTHONPATH=$P:$PYTHONPATH
mkdir -p "$OUT"/{FM0,FM1} "$REPORT"
mkdir -p "$OUT"/main/{FM0,FM1,rows,paired}
