#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-only
source tools/moto03/env.sh
df -h "$CACHE"
test "$(df -Pk "$CACHE" | awk 'END {print $4}')" -gt 4194304
if ! vision "$T/versions.py" vision; then
    test -x "$CACHE/vision/bin/python" || uv venv --python 3.14.10 "$CACHE/vision"
    uv pip install --python "$CACHE/vision/bin/python" -r "$T/vision.txt"
fi
if [[ ! -x "$COLMAP" ]]; then
    test "$(df -Pk "$CACHE" | awk 'END {print $4}')" -gt 12582912
    "$HOME_BR/cache/micromamba/bin/micromamba" create --yes -r "$HOME_BR/cache/micromamba" -p "$(dirname "$(dirname "$COLMAP")")" -f "$T/colmap.lock"
fi
if [[ "${1:-live}" == replay ]]; then exec bash "$T/health.sh" replay; fi
test -x "$CAD" || uv venv --python 3.12.13 "$CACHE/cad"
uv pip install --python "$CAD" -r "$T/cad.txt"
bash "$T/health.sh"
