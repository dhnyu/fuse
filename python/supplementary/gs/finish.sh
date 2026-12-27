set -eu
source python/supplementary/gs/env.sh
until test -f "$U/selected/extra_complete" && test -s "$V/results.csv";do sleep 3;done
sleep 1
python -u $J/statistics_gs.py >$U/stats.log 2>&1
python $J/figdata.py
Rscript R/supplementary/gs/visualization.R >$U/r2.log 2>&1
