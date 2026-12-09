#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Target runtime qualification. No sudo, system updates, or cleanup.
set -Eeuo pipefail
cd "$(git rev-parse --show-toplevel)"
mode="${1:---headless}"
case "$mode" in
  --headless|--graphical) ;;
  *) echo "Usage: bash tools/qualify-c01.sh [--headless|--graphical]" >&2; exit 2;;
esac
if [[ $# -gt 1 ]]; then exit 2; fi
if [[ -n "$(git status --porcelain --untracked-files=no)" ]]; then
  echo "Tracked files changed; use a clean checkout for qualification." >&2; exit 2
fi
for tool in cmake ninja python3 git sha256sum timeout; do
  command -v "$tool" >/dev/null || { echo "Missing tool: $tool" >&2; exit 2; }
done
godot_bin="${BR_GODOT_BIN:-godot}"
godot_bin="$(command -v "$godot_bin")" || { echo "Godot 4.4.1 required; set BR_GODOT_BIN to its executable." >&2; exit 2; }
version="$("$godot_bin" --version)"
[[ "$version" == 4.4.1.stable* ]] || { echo "Unexpected Godot version: $version" >&2; exit 2; }
build=build-c01
mkdir -p receipts "$build"
receipt="$(mktemp -d receipts/c01-local.XXXXXXXX)"
echo "Receipt directory: $receipt"
trap 'rc=$?; printf "%s\n" "$rc" > "$receipt/exit-code.txt"; echo "C01 exit=$rc receipts=$receipt"' EXIT
git rev-parse HEAD > "$receipt/commit.txt"
printf '%s\n' "$version" > "$receipt/godot-version.txt"
sha256sum "$godot_bin" > "$receipt/godot-sha256.txt"
uname -smr > "$receipt/system.txt"
cmake --version > "$receipt/cmake-version.txt"
df -Pk "$build" > "$receipt/disk-before.txt"
# A conservative preflight, not a measured build-space guarantee.
available_kib="$(df -Pk "$build" | awk 'END {print $4}')"
if [[ ! -f "$build/CMakeCache.txt" && "$available_kib" -lt 6291456 ]]; then
  echo "Less than 6 GiB free for a new build; no files deleted." >&2; exit 3
fi
if command -v nvidia-smi >/dev/null; then
  nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv > "$receipt/gpu.txt" || true
fi
cmake -S . -B "$build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DBR_GODOT=ON 2>&1 | tee "$receipt/configure.log"
cmake --build "$build" --parallel 2 2>&1 | tee "$receipt/build.log"
ctest --test-dir "$build" --output-on-failure 2>&1 | tee "$receipt/ctest.log"
"$build/br_fixture_trace" > "$receipt/native-trace.json"
"$godot_bin" --headless --path game --editor --import 2>&1 | tee "$receipt/import.log"
"$godot_bin" --headless --path game --script res://qualify.gd 2>&1 | tee "$receipt/godot.log"
python3 -m geo.runtime_parity "$receipt/native-trace.json" "$receipt/godot.log" --output "$receipt/parity.json"
timeout 45s "$godot_bin" --headless --fixed-fps 60 --path game --script res://qualify_auto.gd 2>&1 | tee "$receipt/automatic-ticks.log"
printf '%s\n' headless_passed > "$receipt/runtime-status.txt"
if [[ "$mode" == --graphical ]]; then
  "$godot_bin" --path game 2>&1 | tee "$receipt/graphical.log"
  echo "Did the orange sphere fall and rest on the floor, without visible errors? [yes/no]"
  read -r answer
  if [[ "$answer" != yes ]]; then
    printf '%s\n' graphical_not_confirmed > "$receipt/runtime-status.txt"
    exit 4
  fi
  printf '%s\n' graphical_observed_by_user > "$receipt/runtime-status.txt"
fi
echo "Qualification complete. No gameplay or FPS claim."
