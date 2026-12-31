#!/usr/bin/env bash
set -eu
source python/supplementary/entity_fusion/env.sh
Rscript R/supplementary/entity_fusion/visualization.R
Rscript R/supplementary/entity_fusion/tables.R
cp "$CF/proof/"{building,road}.png "reports/${PAPER}_files/"
pandoc "reports/$PAPER.md" -s --toc --toc-depth=2 --embed-resources --resource-path=reports --mathml --include-in-header="$S/style.html" -o "reports/$PAPER.html"
sed -i 's/[[:blank:]]*$//' "reports/$PAPER.html" "reports/$PAPER.md"
