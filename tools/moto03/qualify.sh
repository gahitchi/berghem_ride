#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
source tools/moto03/env.sh
export OUT
OUT=$(mktemp -d "$PWD/output/moto03/$(date -u +%Y%m%dT%H%M%SZ).XXXX")
echo "Receipts in $OUT"
mode=${1:-live}
measure() { /usr/bin/python "$T/measure.py" "$@"; }
measure health bash "$T/health.sh" "$mode"
case "$mode" in
    live) measure cad "$CAD" "$T/cad.py" "$OUT" ;;
    replay) gzip -dc assets/moto03-tools/cad.json.gz > "$OUT/cad.json" ;;
    *) exit 2 ;;
esac
export PYTHONPATH="${TRIMESH_ROOT:-}"
measure cad_check "$VISION" "$T/compare_cad.py" "$OUT/cad.json"
measure vision "$VISION" "$T/vision.py"
unset PYTHONPATH
measure blender bash -c 'source tools/moto03/env.sh; blender_batch -P "$T/fixture.py"'
export PYTHONPATH="${TRIMESH_ROOT:-}"
measure fit "$VISION" "$T/fit.py"
measure contract "$VISION" "$T/contract.py"
mkdir "$OUT/godot"
touch "$OUT/godot/project.godot"
measure verify timeout 30 "$GODOT" --headless --path "$OUT/godot" --script "$T/verify.gd"
test -s "$OUT/godot.json"
"$VISION" "$T/report.py" "$mode"
(cd "$OUT"; sha256sum *.json *.jsonl *.png *.glb *.blend *.jpg *.res > SHA256SUMS; if [[ "$mode" == live ]]; then sha256sum *.step *.brep >> SHA256SUMS; fi; sha256sum --quiet -c SHA256SUMS)
