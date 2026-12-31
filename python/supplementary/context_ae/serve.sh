#!/usr/bin/env bash
set -eu
source python/supplementary/context_ae/env.sh
export MALLOC_ARENA_MAX=2
exec python -X faulthandler "$S/serve.py" >>"$CX/context-server.log" 2>&1
