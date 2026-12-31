#!/usr/bin/env bash
# Execute from the repository root in rgeo. Never reuse an existing output directory.
set -euo pipefail
: "${PH:?Set PH to a new absolute output directory}"
source python/supplementary/poi_hierarchy/env.sh
mkdir "$PH"
Rscript R/supplementary/poi_hierarchy/codebook.R
unzip -joq "$D/original_data/POI_ngii_20260525.zip" '*shp*.ZIP' '*.pdf' -d "$PH"
pdftotext -layout "$PH/POI_database_readme.pdf" "$PH/manual.txt"
python "$H/source.py" test
python "$H/source.py" >"$PH/source.log"
python "$H/correct.py" test
python "$H/correct.py" >"$PH/correct.log"
python "$H/statistics_poi.py" >"$PH/stats.log"
python "$H/test_fixed.py" -v
python "$H/examples.py"
Rscript R/supplementary/poi_hierarchy/maps.R
