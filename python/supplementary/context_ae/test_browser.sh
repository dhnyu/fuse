#!/usr/bin/env bash
set -eu
source python/supplementary/context_ae/env.sh
mkdir -p "$CX/proof" "$CX/regression"
if ! test -e "$CX/regression/scenes.csv";then ln -s "$REL/scenes.csv" "$CX/regression/scenes.csv";fi
REL=$CX/regression bash "$SR/test_browser.sh"
python "$CT/browser_context.py"
