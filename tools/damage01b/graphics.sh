#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -euo pipefail
out=${1:?supply a fresh output directory}
mkdir "$out"
unset BR_CAPTURE BR_DISCONNECT DAMAGE_REPLAY
export BR_POWER=1 __NV_PRIME_RENDER_OFFLOAD=1 __VK_LAYER_NV_optimus=NVIDIA_only
export BR_CASES=up,down,light,medium,hard,return
run_viewer() {
    python -B -m tools.damage01.run render damage --out "$out/$1" 2>&1 | tee "$out/$1.log"
    grep -q '^Final reset clean' "$out/$1.log"
    if grep -E 'ERROR:|SCRIPT ERROR:' "$out/$1.log"; then exit 2; fi
}
run_viewer timing
export BR_CAPTURE=1 BR_CASES=medium,hard,return
run_viewer images
python -B -m tools.damage01b.frames "$out/timing" | tee "$out/frames.json"
