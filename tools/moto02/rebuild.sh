#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
set -euo pipefail
export A="${A:-$(realpath ../assets/zontes-zt125-u-2024)}"
out=output/moto02
pub=assets/moto02
mkdir -p "$out" "$pub"
t=tools/moto02
m="$pub/ZT125-U.blend"
old=assets/moto01/ZT125-U.blend
blend(){ bash tools/moto01/blender.sh "$@"; }
render(){ blend "$m" "$t/render.py" "$@"; }
case "${1:-all}" in
all|build)
    python "$t/graphics.py"
    blend "$old" "$t/skin.py"
    blend "$m" tools/moto01/dimensions.py
    ;;&
all|build|runtime)
    blend "$m" "$t/export.py"
    python "$t/validate.py"
    godot=(../toolchain/Godot_v4.4.1-stable_linux.x86_64 --headless --path game --script ../tools/moto02/review.gd)
    "${godot[@]}" | tee "$pub/pivot-check.txt"
    "${godot[@]}" --quit-after 7 -- --exercise-viewer
    blend "$m" "$t/roundtrip.py" check- 7 1100 hero nose lower ride
    ;;&
all|colour)
    blend "$m" "$t/studio.py"
    render v- 12 1180 flank nose mirror saddle lower spine hero aft body ride
    render v- 10 1190 head back right left
    ;;&
all|diagnostics)
    render clay- 8 1152 flank saddle nose body hero lower
    render wire- 7 1152 flank saddle nose lower
    render stripe- 3 1200 flank saddle nose
    ;;&
all|baseline)
    blend "$old" "$t/render.py" oldstripe- 3 1200 flank saddle nose
    blend "$old" "$t/render.py" oldclay- 8 1152 flank saddle nose body
    blend "$old" "$t/render.py" old- 12 1180 flank nose mirror saddle lower spine hero aft body ride
    ;;&
all|photos)
    render photoMatch- 7 1440 side opposite front rear tail engine
    python "$t/overlay.py" photoMatch-
    ;;&
all|sheets)
    python "$t/plates.py"
    sha256sum "$pub"/{ZT125-U.blend,ZT125-U.glb,*.jpg,metrics.json,pivot-check.txt} > "$pub/SHA256SUMS"
    ;;
esac
