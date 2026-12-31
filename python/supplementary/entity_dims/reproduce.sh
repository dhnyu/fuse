#!/usr/bin/env bash
# Use a fresh, external run. Keep selection and browser proof as separate steps.
set -euo pipefail
: "${ED:?Set ED to a new run path}"
source python/supplementary/entity_dims/env.sh
mkdir "$ED"
python "$T/shape_dims.py"
bash "$T/launch.sh"
python "$T/diagnose.py" gpu
python "$T/diagnose.py"
for k in B R P; do
  python "$T/readout.py" "$k"
  python "$T/search_dims.py" "$k" validation
done
python "$T/validation.py"
cp "$T/selected.txt" "$ED/"
for k in B R P; do python "$T/search_dims.py" "$k" evaluation; done
python "$T/axis.py"
for gpu in 0 1; do python "$T/per_category.py" "$gpu"; done
bash "$T/native_queue.sh" E3 E3-Fixed-L6 E3-Fixed-L5 E7-{128,96,64,32} E7-{128,96,64,32}_{101,202}
python "$T/collect.py"
