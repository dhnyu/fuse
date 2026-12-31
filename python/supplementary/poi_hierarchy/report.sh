#!/usr/bin/env bash
set -euo pipefail
source python/supplementary/poi_hierarchy/env.sh
Rscript R/supplementary/poi_hierarchy/tables.R
pandoc "reports/$TITLE.md" -s --toc --toc-depth=2 --mathml --include-in-header="$S/style.html" -o "reports/$TITLE.html"
sed -i 's/[[:blank:]]*$//' "reports/$TITLE.html"
