set -eu
source python/supplementary/obj/env.sh
while [ "$(find "$X/runs" -name grid.npy|wc -l)" -lt 27 ] || [ "$(find "$X/runs" -name relations.csv|wc -l)" -lt 27 ];do sleep 2; done
sleep 2
python "$L/summary_obj.py"
Rscript R/supplementary/obj/visualization.R
find "$Y/figures" -name '*.png' -print0 | xargs -0 -P 6 -n 1 pngquant --speed 5 --force --ext .png 256
