#!/bin/bash
# Stage 17 candidate build: Stage 16 export -> batch1 -> batch2 -> parametric parts -> chain -> model dump.  usage: build.sh TAG
set -euo pipefail
cd "$(dirname "$0")/.."; T=${1:-b2}
B="env TMPDIR=$PWD/runtime/tmp XDG_CACHE_HOME=$PWD/runtime/tmp BLENDER_USER_CONFIG=$PWD/runtime/cfg $HOME/.local/bin/blender-clean -b"
$B ../stage16/export/stage16/ZT125-U.blend --python source/batch1.py -- fit/batch1-params.json runtime/work/$T-a.blend 2>&1 | grep -E "BATCH1|Error|Traceback" || true
$B runtime/work/$T-a.blend --python source/batch2.py -- fit/batch2-params.json runtime/work/$T.blend 2>&1 | grep -E "BATCH2|Error|Traceback" || true
$B runtime/work/$T.blend --python source/build-parts.py -- fit/assembly/frame-spec.json runtime/work/$T-m.blend 2>&1 | grep -E "PARTS|Error|Traceback" || true
mv runtime/work/$T-m.blend runtime/work/$T.blend
$B runtime/work/$T.blend --python source/clearance-cut.py -- fit/assembly/clearance-cuts.json runtime/work/$T-k.blend runtime/audit/$T-cuts.json 2>&1 | grep -E "CUT|Error|Traceback" || true
mv runtime/work/$T-k.blend runtime/work/$T.blend
$B runtime/work/$T.blend --python source/chain-build.py -- fit/assembly/chain-spec.json runtime/work/$T-c.blend 2>&1 | grep -E "CHAIN|Error|Traceback" || true
mv runtime/work/$T-c.blend runtime/work/$T.blend
$B runtime/work/$T.blend --python source/dump-model.py -- runtime/model-$T.npz 2>&1 | grep -E "dumped|Error|Traceback" || true
