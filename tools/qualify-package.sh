#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Runs a CI-built C01 diagnostic package without compiling native code.
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
mode="${1:---headless}"
case "$mode" in --headless|--graphical) ;; *) echo "Use --headless or --graphical" >&2; exit 2;; esac
[[ $# -le 1 ]] || exit 2
[[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || { echo "Requires Linux x86_64" >&2; exit 2; }
sha256sum -c SHA256SUMS
godot_bin="${BR_GODOT_BIN:-godot}"
godot_bin="$(command -v "$godot_bin")" || { echo "Godot 4.4.1 required; set BR_GODOT_BIN" >&2; exit 2; }
version="$("$godot_bin" --version)"
[[ "$version" == 4.4.1.stable* ]] || { echo "Expected Godot 4.4.1 stable, got $version" >&2; exit 2; }
for t in python3 timeout ldd; do command -v "$t" >/dev/null || { echo "Missing $t" >&2; exit 2; }; done
mkdir -p receipts
receipt="$(mktemp -d receipts/c01-package.XXXXXXXX)"
trap 'rc=$?; printf "%s\n" "$rc" > "$receipt/exit-code.txt"; echo "C01 package exit=$rc receipts=$receipt"' EXIT
cp BUILD.txt "$receipt/build.txt"
printf '%s\n' "$version" > "$receipt/godot-version.txt"
sha256sum "$godot_bin" > "$receipt/godot-sha256.txt"
uname -smr > "$receipt/system.txt"
ldd bin/br_fixture_trace > "$receipt/native-dependencies.txt"
ldd game/bin/libbr_extension.so > "$receipt/extension-dependencies.txt"
if grep -q 'not found' "$receipt/native-dependencies.txt" "$receipt/extension-dependencies.txt"; then
  echo "Missing runtime library; build locally instead." >&2; exit 3
fi
if command -v nvidia-smi >/dev/null; then
  nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv > "$receipt/gpu.txt" || true
fi
bin/br_jolt_tests 2>&1 | tee "$receipt/jolt.jsonl"
bin/br_fixture_trace > "$receipt/native-trace.json"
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
echo "C01 diagnostic only. No gameplay or FPS claim."
