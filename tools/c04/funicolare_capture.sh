#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -eu
root="$PWD/output/cycle06"
export C06_TRACE="${C06_TRACE:-$root/qualification}" XDG_CACHE_HOME="$root/cache" XDG_DATA_HOME="$root/data" XDG_CONFIG_HOME="$root/config" TMPDIR="$root"
export __NV_PRIME_RENDER_OFFLOAD=1 __VK_LAYER_NV_optimus=NVIDIA_only MESA_SHADER_CACHE_DISABLE=true
export CAPTURE_DIR="$(realpath -m "${1:?new capture directory}")"
mkdir "$CAPTURE_DIR"
package="$(realpath "${2:-$root/review}")"
sha=$(sha256sum "$package/manifest.json" | cut -d' ' -f1)
echo "$sha" > "$CAPTURE_DIR/manifest.sha256"
script="funicolare_capture.gd"
if [[ "${VIALE_LIVE:-0}" == 1 ]]; then script="viale_live.gd"; fi
extra=()
if [[ -n "${MURA_WINDOW:-}" && "${VIALE_LIVE:-0}" == 1 ]]; then extra+=(--review-start=mura-east); fi
timeout 420 ../toolchain/Godot_v4.4.1-stable_linux.x86_64 --path game --resolution 1920x1080 --borderless --display-driver x11 --rendering-method forward_plus --rendering-driver vulkan --position 4000,200 --disable-vsync --disable-shader-cache --audio-driver Dummy --script "$PWD/tools/c04/$script" -- "$package" --road-preview --powertrain-candidate --progressive-clutch "--c04-preview=$sha" --lean-assist --keyboard-riding --dynamics-candidate "${extra[@]}" >"$CAPTURE_DIR/renderer.log" 2>&1
if [[ "${VIALE_FILM_ONLY:-0}" == 1 ]]; then
    test -s "$CAPTURE_DIR/ride.mp4"
else
    test -s "$CAPTURE_DIR/metrics.json"
fi
if grep -E 'ERROR|SCRIPT ERROR' "$CAPTURE_DIR/renderer.log"; then exit 1; fi
