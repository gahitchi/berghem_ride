#!/bin/bash
# Structural pass: build -> contacts -> validate -> seat small floating parts -> contacts -> validate.  usage: structural.sh TAG
set -euo pipefail
cd "$(dirname "$0")/.."; T=$1
B="env TMPDIR=$PWD/runtime/tmp XDG_CACHE_HOME=$PWD/runtime/tmp BLENDER_USER_CONFIG=$PWD/runtime/cfg $HOME/.local/bin/blender-clean -b"
P="$HOME/BergamoRide/cache/venv-recon/bin/python -I"
source/build.sh $T > runtime/audit/$T-build.log
$B runtime/work/$T.blend --python source/contact-graph.py -- runtime/audit/$T-contacts0.json 2>&1 | grep -E "Error|Trace" || true
$P source/assembly-validate.py runtime/audit/$T-contacts0.json runtime/model-$T.npz fit/assembly/assembly-graph.json runtime/audit/$T-validation0.json | head -1
$B runtime/work/$T.blend --python source/seat-parts.py -- runtime/audit/$T-validation0.json fit/assembly/seat-rules.json runtime/work/$T-s.blend runtime/audit/$T-seat.json 2>&1 | grep -E "SEAT|Error|Trace" || true
mv runtime/work/$T-s.blend runtime/work/$T.blend
$B runtime/work/$T.blend --python source/dump-model.py -- runtime/model-$T.npz 2>&1 | grep -E "Error|Trace" || true
$B runtime/work/$T.blend --python source/contact-graph.py -- runtime/audit/$T-contacts.json 2>&1 | grep -E "Error|Trace" || true
$P source/assembly-validate.py runtime/audit/$T-contacts.json runtime/model-$T.npz fit/assembly/assembly-graph.json runtime/audit/$T-validation.json
