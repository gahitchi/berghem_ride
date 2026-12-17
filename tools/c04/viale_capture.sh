#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Run on a newly qualified package with its accepted comparison and native trace.
set -eu
dest="$(realpath -m "${1:?new review folder}")"
pkg="$(realpath "${2:?candidate}")"
export VIALE_CAMERAS="$pkg/viale.json" C06_TRACE="$(realpath "${3:?native trace directory}")"
mkdir "$dest"
bash tools/c04/funicolare_capture.sh "$dest/accepted" output/cycle06/accepted
bash tools/c04/funicolare_capture.sh "$dest/candidate" "$pkg"
VIALE_LIVE=1 bash tools/c04/funicolare_capture.sh "$dest/live" "$pkg"
# Pipe the logged 10 Hz samples to ffmpeg without an intermediate movie.
VIALE_FILM_ONLY=1 bash tools/c04/funicolare_capture.sh "$dest/film" "$pkg"
ffprobe -v error -show_entries stream=codec_name,nb_frames,width,height,duration -of json "$dest/film/ride.mp4" > "$dest/film.json"
