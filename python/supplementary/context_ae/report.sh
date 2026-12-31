#!/usr/bin/env bash
set -euo pipefail
source python/supplementary/context_ae/env.sh
dir="reports/${CPAPER}_files"
Rscript R/supplementary/context_ae/visualization.R
Rscript R/supplementary/context_ae/tables.R
cp "$CX/proof"/{overview,pair,prediction}.png "$CX"/{runs,replicated,accuracy,ties,inputs}.csv "$CT/plan.json" "$dir/"
pandoc "reports/$CPAPER.md" -s --toc --toc-depth=2 --embed-resources --resource-path=reports --mathml --include-in-header="$S/style.html" -o "reports/$CPAPER.html"
sed -i 's/[[:blank:]]*$//' "reports/$CPAPER.html" "reports/$CPAPER.md"
cp "$CT/plan.json" "$CX/"
{
 python --version
 python -c 'from importlib.metadata import version; [print(k,version(k)) for k in "numpy pyarrow pandas scipy shapely GDAL torch playwright".split()]'
 Rscript --version
 pandoc --version|head -1
 git -C "$HOME/fuse-fm500" rev-parse HEAD
 git -C "$HOME/dhnyu-masters-dissertation" rev-parse reduced
} >"$CX/environment.txt"
(cd "$CX";zip -q tables.zip *.csv plan.json choice.json fm.json environment.txt C*/inference/params?.csv;unzip -tq tables.zip)
