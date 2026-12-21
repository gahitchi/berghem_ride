#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
source tools/moto03/env.sh
vision "$T/versions.py" vision
"$COLMAP" -h | grep '^COLMAP 4.2.1 '
"$GODOT" --version | grep '^4.4.1.stable'
echo "54215149d52efb1d653a3dec39d0993587bdf5daa2c56e787b5ee88417fb1339  $GODOT" | sha256sum -c
test -s /usr/share/fonts/noto/NotoSans-Bold.ttf
for key in bessone front side rear opposite engine tail cockpit; do test -s "$ARCHIVE/$key.jpg"; done
test -s "$ARCHIVE/matched-cameras.json"
blender_batch --python-expr 'import bpy,bmesh,mathutils; print(bpy.app.version); assert bpy.app.version==(5,3,1)'
if ! nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv; then echo 'Optional GPU unavailable'; fi
case "${1:-live}" in
    replay)
        echo 'CAD replay only. No local kernel check.'
        grep '  tools/moto03/cad\.' assets/moto03-tools/cad.log.txt | sha256sum -c
        test "$(gzip -dc assets/moto03-tools/cad.json.gz | sha256sum | cut -d" " -f1)" = 218c3840a26cda21f751f4a16cc45372bcc50aaa710ab5122a10cc6c567ca1fe
        ;;
    live) "$CAD" "$T/versions.py" cad ;;
    *) echo "Use live or replay" >&2; exit 2 ;;
esac
