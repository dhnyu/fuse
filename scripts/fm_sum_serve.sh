#!/bin/bash
set -euo pipefail
exec /members/dhnyu/.conda/envs/rgeo/bin/python scripts/serve_viewer_hub_fast.py --root /mnt/hdd002/dhnyu/fusedata/experiments/post_defense/fm_sum/v1/inspector_bundle --test-port 18808
