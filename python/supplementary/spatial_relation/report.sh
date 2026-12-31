#!/usr/bin/env bash
set -euo pipefail
source python/supplementary/spatial_relation/env.sh
folder="reports/${DOC}_files"
Rscript R/supplementary/spatial_relation/visualization.R
Rscript R/supplementary/spatial_relation/tables.R
cp "$REL"/{overview,poi,hub}.png "$REL"/{config.json,cost.csv,means.csv,sensitivity.csv,access.csv} "$folder/"
pandoc "reports/$DOC.md" -s --toc --toc-depth=2 --embed-resources --resource-path=reports --mathml --include-in-header="$S/style.html" -o "reports/$DOC.html"
sed -i 's/[[:blank:]]*$//' "reports/$DOC.html" "reports/$DOC.md"
{
python --version
python -c 'from importlib.metadata import version; [print(k,version(k)) for k in "numpy pyarrow pandas scipy shapely GDAL pyogrio torch playwright".split()]'
Rscript --version
pandoc --version |head -1
git -C "$HOME/fuse-fm500" rev-parse HEAD
git -C "$HOME/dhnyu-masters-dissertation" rev-parse reduced
} >"$REL/environment.txt"
(cd "$REL"; zip -q study.zip *.csv config.json environment.txt; unzip -tq study.zip)
python "$SR/check_report.py"
