# SPDX-License-Identifier: GPL-3.0-only
# Source from the checkout root.
set -euo pipefail
unset PYTHONOPTIMIZE
export T="$PWD/tools/moto03"
export HOME_BR="$(realpath ..)"
export CACHE="$HOME_BR/cache/moto03"
export UV_CACHE_DIR="$CACHE/uv" TMPDIR="$CACHE/tmp" XDG_CACHE_HOME="$CACHE/xdg"
export GODOT="${GODOT:-$HOME_BR/toolchain/Godot_v4.4.1-stable_linux.x86_64}"
export COLMAP="${COLMAP:-$HOME_BR/cache/micromamba/envs/colmap/bin/colmap}"
export ARCHIVE="${ARCHIVE:-$HOME_BR/assets/zontes-zt125-u-2024/scan03/references}"
export CAD="$CACHE/cad/bin/python"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=2 OMP_NUM_THREADS=4
export ALSOFT_DRIVERS=null PULSE_SERVER=unix:/tmp/br-no-pulse.sock
export LIBGL_ALWAYS_SOFTWARE=1 EGL_PLATFORM=surfaceless
mkdir -p "$CACHE/tmp" "$CACHE/xdg" output/moto03
export VISION="${VISION:-$HOME_BR/cache/venv-recon/bin/python}"
if [[ -x "$CACHE/vision/bin/python" ]]; then
    export VISION="$CACHE/vision/bin/python"
else
    export TRIMESH_ROOT="$HOME_BR/repo/output/c04-terrain-20261212/deps"
fi
vision() { PYTHONPATH="${TRIMESH_ROOT:-}" "$VISION" "$@"; }
blender_batch() {
    PATH=/usr/bin:/bin blender -b --factory-startup -noaudio -t 8 --gpu-backend opengl \
      --python-exit-code 31 "$@" --python-expr 'import os,sys;sys.stdout.flush();sys.stderr.flush();os._exit(0)'
}
