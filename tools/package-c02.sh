#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Build a relocatable C02 diagnostic bundle from the same CI checkout.
set -Eeuo pipefail
cd "$(git rev-parse --show-toplevel)"
[[ $# == 4 ]] || { echo "Usage: package-c02.sh BUILD ENGINEERING_GROUND RECEIPTS OUTPUT" >&2; exit 2; }
build="$(realpath "$1")"
ground="$(realpath "$2")"
receipts="$(realpath "$3")"
output="$4"
[[ ! -e "$output" && "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || exit 2
[[ -z "$(git status --porcelain --untracked-files=no)" ]] || { echo "Dirty tracked checkout" >&2; exit 2; }
commit="$(git rev-parse HEAD)"
[[ "$(cat "$receipts/commit.txt")" == "$commit" ]]
# These are scoped trace gates, not a gameplay claim. Check the original
# comparison executable and geometry digests against the actual staged inputs.
python3 - "$receipts" "$build" "$ground" <<'PY'
import hashlib,json,sys
from pathlib import Path
r,b,g=map(Path,sys.argv[1:])
def require(ok,msg):
    if not ok: raise SystemExit(msg)
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
report=json.loads((r/"vehicle/report.json").read_text())
parity=json.loads((r/"bridge-parity.json").read_text())
require(report["requested_scope"]=="vehicle" and report["all_trace_checks_pass"] is True,"vehicle checks not passed")
require(parity["scope"]=="jolt_bike_bridge_parity" and parity["passed"] is True,"parity not passed")
scene=json.loads((r/"scene.json").read_text())
require(scene["scope"]=="godot_jolt_scene_smoke" and scene["passed"] is True and scene["gameplay_verified"] is False,"scene checks not passed")
require(report["mesh_sha256"]==sha(g/"mesh.brmesh"),"mesh digest mismatch")
manifest=json.loads((g/"manifest.json").read_text())
require(manifest["synthetic_geometry"] is True and manifest["production_admitted"] is False,"not diagnostic geometry")
require(manifest["payload_sha256"]==report["mesh_sha256"],"manifest digest mismatch")
require(len(report["runs"])==9,"missing vehicle comparisons")
for entry in report["runs"].values():
    exe=Path(entry["command"][0]).name
    require(exe in ("br_jolt_bike_runner","br_rig_runner"),"unexpected runner")
    require(entry["status"]=="trace_checks_pass" and entry["executable_sha256"]==sha(b/exe),"runner digest/status mismatch")
PY
jolt="$build/_deps/jolt-src"
godotcpp="$build/_deps/godotcpp-src"
[[ "$(git -C "$jolt" rev-parse HEAD)" == 0373ec0dd762e4bc2f6acdb08371ee84fa23c6db ]]
[[ "$(git -C "$godotcpp" rev-parse HEAD)" == e4b7c25e721ce3435a029087e3917a30aa73f06b ]]
for dep in "$jolt" "$godotcpp"; do
  [[ -z "$(git -C "$dep" ls-files --stage | awk '$1 == "160000"')" ]] || { echo "Dependency gitlinks require source expansion" >&2; exit 2; }
  [[ -z "$(git -C "$dep" status --porcelain --untracked-files=no)" ]] || { echo "Dirty dependency" >&2; exit 2; }
done
mkdir -p "$output"
output="$(realpath "$output")"
stage="$output/runtime"
mkdir -p "$stage/bin" "$stage/tools" "$stage/engineering-ground" "$stage/licenses" "$stage/ci-receipts" "$output/source"
git archive "$commit" game | tar -x -C "$stage"
mkdir -p "$stage/game/bin"
install -m755 "$build/br_jolt_bike_runner" "$build/br_rig_runner" "$stage/bin/"
install -m755 game/bin/libbr_extension.so "$stage/game/bin/"
install -m644 "$ground/manifest.json" "$ground/mesh.brmesh" "$stage/engineering-ground/"
install -m644 tools/compare_jolt_bridge.py "$stage/tools/"
install -m755 tools/launch-c02.sh "$stage/launch.sh"
install -m644 LICENSE "$stage/licenses/BergamoRide-GPL-3.0-only.txt"
install -m644 "$jolt/LICENSE" "$stage/licenses/Jolt-LICENSE.txt"
install -m644 "$godotcpp/LICENSE.md" "$stage/licenses/godot-cpp-LICENSE.md"
install -m644 third_party/chrono/LICENSE "$stage/licenses/Chrono-LICENSE.txt"
install -m644 "$receipts/commit.txt" "$receipts/bridge-parity.json" "$receipts/parity-native.jsonl" "$receipts/parity-godot.json" "$receipts/scene.json" "$stage/ci-receipts/"
install -m644 "$receipts/vehicle/report.json" "$stage/ci-receipts/vehicle-report.json"
{
  printf 'commit=%s\n' "$commit"
  printf 'jolt=%s\n' "$(git -C "$jolt" rev-parse HEAD)"
  printf 'godot_cpp=%s\n' "$(git -C "$godotcpp" rev-parse HEAD)"
  printf 'godot_required=4.4.1.stable\nplatform=linux-x86_64\n'
  printf 'source_repository=https://github.com/gahitchi/berghem_ride/tree/%s\n' "$commit"
  printf 'corresponding_source=companion C02 source artifact from same CI run\n'
  printf 'purpose=synthetic motorcycle diagnostic only\n'
  cmake --version | sed -n '1p'
  ldd --version | sed -n '1p'
} > "$stage/BUILD.txt"
git archive --format=tar.gz --prefix=BergamoRide/ --output="$output/source/BergamoRide-source.tar.gz" "$commit"
git -C "$jolt" archive --format=tar.gz --prefix=JoltPhysics/ --output="$output/source/Jolt-source.tar.gz" HEAD
git -C "$godotcpp" archive --format=tar.gz --prefix=godot-cpp/ --output="$output/source/godot-cpp-source.tar.gz" HEAD
cp "$stage/BUILD.txt" "$output/source/"
(cd "$output/source"; sha256sum ./*.tar.gz BUILD.txt > SHA256SUMS)
(cd "$stage"; find . -type f ! -name SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS)
tar -C "$stage" -czf "$output/bergamoride-c02-linux-x86_64.tar.gz" .
(cd "$output"; sha256sum bergamoride-c02-linux-x86_64.tar.gz > SHA256SUMS)
echo "C02 diagnostic packaged from $commit; relocated qualification still required."
