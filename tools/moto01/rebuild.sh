#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
# Run in the checkout root with the archived local reconstruction inputs.
set -euo pipefail
export A="${A:-$(realpath ../assets/zontes-zt125-u-2024)}"
mkdir -p output/moto01 assets/moto01
m=assets/moto01/ZT125-U.blend
t=tools/moto01
python "$t/face.py"
bash "$t/blender.sh" "$A/scan04/zontes-scan04-geometry-recovery.blend" "$t/build.py"
bash "$t/blender.sh" "$m" "$t/dimensions.py"
bash "$t/blender.sh" "$m" "$t/export.py"
bash "$t/blender.sh" "$m" "$t/roundtrip.py" check- 6 950 hero ride
../toolchain/Godot_v4.4.1-stable_linux.x86_64 --headless --path game --script ../tools/moto01/review.gd
bash "$t/blender.sh" "$A/scan02/zontes-scan02-hybrid.blend" "$t/render.py" base- 6 1000 ride hero power wheel side
bash "$t/blender.sh" "$m" "$t/render.py" v- 10 1250 hero ride head right left aft back
bash "$t/blender.sh" "$m" "$t/render.py" v- 10 1152 wheel meter tank power chain tailseat controls
bash "$t/blender.sh" "$m" "$t/render.py" v- 9 1152 front side rear engine cockpit tail opposite
bash "$t/blender.sh" "$m" "$t/render.py" v- 10 570 bessone
bash "$t/blender.sh" "$m" "$t/studio.py"
python "$t/plates.py"
