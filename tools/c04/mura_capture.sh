#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
set -eu
dest="$(realpath -m "${1:?new review folder}")"
pkg="$(realpath "${2:?candidate}")"
export VIALE_CAMERAS="$pkg/cycle08.json" C06_TRACE="$(realpath "${3:?native trace directory}")"
export MURA_WINDOW="$dest/window.json"
mkdir "$dest"
PYTHONPATH=".:output/c04-terrain-20261212/deps" "$(realpath ../toolchain/geo-venv/bin)/python" -B -m tools.c04.mura_window "$pkg" "$C06_TRACE" "$MURA_WINDOW"
bash tools/c04/funicolare_capture.sh "$dest/candidate" "$pkg"
bash tools/c04/funicolare_capture.sh "$dest/accepted" output/cycle07/review
VIALE_LIVE=1 bash tools/c04/funicolare_capture.sh "$dest/live" "$pkg"
VIALE_FILM_ONLY=1 bash tools/c04/funicolare_capture.sh "$dest/film" "$pkg"
ffprobe -v error -show_entries stream=codec_name,nb_frames,width,height,duration -of json "$dest/film/ride.mp4" > "$dest/film.json"
