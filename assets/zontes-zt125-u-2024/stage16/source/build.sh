#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
export TMPDIR="$PWD/runtime/tmp" XDG_CACHE_HOME="$PWD/runtime/cache" BLENDER_USER_CONFIG="$PWD/runtime/config" PYTHONDONTWRITEBYTECODE=1
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$BLENDER_USER_CONFIG"
"$HOME/.local/bin/blender-clean" -b "$2" -t 10 --python-exit-code 1 --python source/build.py -- "$1" > "receipts/$1-build.log" 2>&1
"$HOME/.local/bin/blender-clean" -b "export/$1/ZT125-U.blend" -t 12 --python-exit-code 1 --python source/studio.py -- "studio/$1" > "receipts/$1-studio.log" 2>&1
