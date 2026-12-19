#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -euo pipefail
out=${1:?supply a fresh output directory}
mkdir "$out"
unset BR_CASES BR_CAPTURE BR_DISCONNECT DAMAGE_REPLAY
export BR_POWER=1
for profile in physics03 elastic damage refine-damage quarter-damage; do
    if [[ "$profile" == damage ]]; then export BR_DISCONNECT=1; else unset BR_DISCONNECT; fi
    python -B -m tools.damage01.run test "$profile" --out "$out/$profile" >"$out/$profile.log" 2>&1
    grep -q '^Final reset clean' "$out/$profile.log"
    if grep -E 'ERROR:|SCRIPT ERROR:' "$out/$profile.log"; then exit 2; fi
done
python -B -m tools.damage01.run smoke damage >"$out/smoke.log" 2>&1
status=0
python -B -m tools.damage01.compare "$out" >"$out/original.json" || status=1
python -B -m tools.damage01b.compare "$out" >"$out/report.json" || status=1
exit "$status"
