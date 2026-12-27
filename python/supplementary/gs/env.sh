source python/supplementary/geoaug/env.sh
export J=python/supplementary/gs U=$D/experiments/post_defense/gs/${GS_RUN:-20261227_1428} V=reports/${GS_RUN:-20261227_1428}_gs
export PYTHONPATH=$J:$C:$PYTHONPATH
mkdir -p "$U/parts" "$V"
