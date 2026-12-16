#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -eu
root="$PWD/output/cycle06"
export C06_TRACE="$root/native" XDG_CACHE_HOME="$root/cache" XDG_DATA_HOME="$root/data" XDG_CONFIG_HOME="$root/config" TMPDIR="$root"
export __NV_PRIME_RENDER_OFFLOAD=1 __VK_LAYER_NV_optimus=NVIDIA_only MESA_SHADER_CACHE_DISABLE=true
for tag in before after; do
    export CAPTURE_DIR="$root/$tag" C06_FILM=0
    mkdir "$CAPTURE_DIR"
    package="$PWD/output/environment-realism-01/retained-branches"
    if [ "$tag" = after ]; then package="$root/candidate"; export C06_FILM=1; fi
    sha=$(sha256sum "$package/manifest.json" | cut -d' ' -f1)
    timeout 240 ../toolchain/Godot_v4.4.1-stable_linux.x86_64 --path game --resolution 1920x1080 --borderless --display-driver x11 --rendering-method forward_plus --rendering-driver vulkan --position 4000,200 --disable-vsync --disable-shader-cache --audio-driver Dummy --script "$PWD/tools/c04/funicolare_capture.gd" -- "$package" --road-preview --powertrain-candidate --progressive-clutch "--c04-preview=$sha" --lean-assist --keyboard-riding --dynamics-candidate >"$CAPTURE_DIR/renderer.log" 2>&1
    test -s "$CAPTURE_DIR/metrics.json"
done
