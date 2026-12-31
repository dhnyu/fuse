#!/usr/bin/env bash
set -euo pipefail
source python/supplementary/entity_dims/env.sh
Rscript R/supplementary/entity_dims/visualization.R
Rscript R/supplementary/entity_dims/tables.R
cp "$ED/proof/"{dimensions,poi-fixed}.png "reports/${STUDY}_files/"
pandoc "reports/$STUDY.md" -s --toc --toc-depth=2 --embed-resources --resource-path=reports --mathml --include-in-header="$S/style.html" -o "reports/$STUDY.html"
sed -i 's/[[:blank:]]*$//' "reports/$STUDY.html" "reports/$STUDY.md"
