#!/usr/bin/env bash
# Rebuild this study's report for the verified run and browser proof only.
set -euo pipefail
source python/supplementary/entity_ae/env.sh
Rscript R/supplementary/entity_ae/visualization.R
Rscript R/supplementary/entity_ae/tables.R
cp "$AE/proof/"{search,recon}.png "reports/${REPORT}_files/"
pandoc "reports/$REPORT.md" -s --toc --toc-depth=2 --embed-resources --resource-path=reports --mathml --include-in-header="$S/style.html" -o "reports/$REPORT.html"
sed -i 's/[[:blank:]]*$//' "reports/$REPORT.html"
