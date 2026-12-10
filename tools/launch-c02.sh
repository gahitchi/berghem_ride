#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# No build, installation, network access or automatic gameplay admission.
set -Eeuo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
mode="${1:---headless}"
case "$mode" in --headless|--assisted|--raw|--multibody) ;; *) echo "Use --headless, --assisted, --raw or --multibody" >&2; exit 2;; esac
[[ $# -le 1 && "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || exit 2
sha256sum -c SHA256SUMS
godot_bin="$(command -v "${BR_GODOT_BIN:-godot}")" || { echo "Godot 4.4.1 required; set BR_GODOT_BIN" >&2; exit 2; }
godot_bin="$(realpath "$godot_bin")"
version="$("$godot_bin" --version)"
[[ "$version" == 4.4.1.stable* ]] || { echo "Expected Godot 4.4.1 stable, got $version" >&2; exit 2; }
for t in python3 timeout ldd; do command -v "$t" >/dev/null || { echo "Missing $t" >&2; exit 2; }; done
mkdir -p local-receipts
receipt="$(mktemp -d "$PWD/local-receipts/c02.XXXXXXXX")"
trap 'rc=$?; printf "%s\n" "$rc" > "$receipt/exit-code.txt"; echo "C02 exit=$rc receipts=$receipt"' EXIT
cp BUILD.txt "$receipt/build.txt"
printf '%s\n' "$version" > "$receipt/godot-version.txt"
sha256sum "$godot_bin" > "$receipt/godot-sha256.txt"
uname -smr > "$receipt/system.txt"
if [[ -r /etc/os-release ]]; then cp /etc/os-release "$receipt/os-release"; fi
ldd bin/br_jolt_bike_runner > "$receipt/native-dependencies.txt"
ldd bin/br_rig_runner > "$receipt/rig-dependencies.txt"
ldd game/bin/libbr_extension.so > "$receipt/extension-dependencies.txt"
if grep -q 'not found' "$receipt/"*dependencies.txt; then
  echo "Missing runtime library; build locally instead." >&2; exit 3
fi
if command -v nvidia-smi >/dev/null; then
  nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv > "$receipt/gpu.txt" || true
fi
ground="$PWD/engineering-ground"
bin/br_jolt_bike_runner "$ground/mesh.brmesh" 240 8 .1 0 0 0 0 0 --lean-assist > "$receipt/native.jsonl"
timeout 90s "$godot_bin" --headless --path game --editor --import 2>&1 | tee "$receipt/import.log"
timeout 60s "$godot_bin" --headless --path game --script res://qualify_jolt_bike.gd -- "$ground" "$receipt/godot.json" 2>&1 | tee "$receipt/bridge.log"
python3 tools/compare_jolt_bridge.py "$receipt/native.jsonl" "$receipt/godot.json" --output "$receipt/parity.json"
timeout 60s "$godot_bin" --headless --fixed-fps 60 --path game --script res://qualify_jolt_scene.gd -- "$ground" 8 --lean-assist 2>&1 | tee "$receipt/scene.log"
python3 - "$receipt/scene.log" "$receipt/scene.json" <<'PY'
import json,sys
from pathlib import Path
rows=[json.loads(l) for l in Path(sys.argv[1]).read_text().splitlines() if l.startswith("{")]
hits=[r for r in rows if r.get("scope")=="godot_jolt_scene_smoke"]
if len(hits)!=1 or hits[0]["passed"] is not True:
    raise SystemExit("Scene smoke receipt missing or failed")
Path(sys.argv[2]).write_text(json.dumps(hits[0],indent=2)+"\n")
PY
printf '%s\n' headless_trace_and_scene_checks_pass > "$receipt/runtime-status.txt"
case "$mode" in
  --headless) ;;
  --assisted) "$godot_bin" --path game res://jolt_bike_viewer.tscn -- "$ground" 8 --lean-assist 2>&1 | tee "$receipt/graphical.log" ;;
  --raw) "$godot_bin" --path game res://jolt_bike_viewer.tscn -- "$ground" 8 2>&1 | tee "$receipt/graphical.log" ;;
  --multibody) "$godot_bin" --path game res://rig_viewer.tscn -- "$ground" 8 --rounded-tread --drivetrain --rider-balance --rider-body --rider-feet 2>&1 | tee "$receipt/graphical.log" ;;
esac
if [[ "$mode" != --headless ]]; then
    printf '%s\n' graphical_process_exited_without_automated_riding_admission > "$receipt/runtime-status.txt"
fi
echo "Synthetic diagnostic only. No gameplay or FPS claim."
