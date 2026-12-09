#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Build a relocatable diagnostic bundle from the exact qualified checkout.
set -Eeuo pipefail
cd "$(git rev-parse --show-toplevel)"
build="${1:-build}"
output="${2:-output/c01-package}"
[[ ! -e "$output" ]] || { echo "Output already exists: $output" >&2; exit 2; }
[[ "$(uname -s)" == Linux && "$(uname -m)" == x86_64 ]] || exit 2
[[ -z "$(git status --porcelain --untracked-files=no)" ]] || { echo "Dirty tracked checkout" >&2; exit 2; }
commit="$(git rev-parse HEAD)"
jolt="$build/_deps/jolt-src"
godotcpp="$build/_deps/godotcpp-src"
[[ "$(git -C "$jolt" rev-parse HEAD)" == 0373ec0dd762e4bc2f6acdb08371ee84fa23c6db ]]
[[ "$(git -C "$godotcpp" rev-parse HEAD)" == e4b7c25e721ce3435a029087e3917a30aa73f06b ]]
# Refuse to silently omit submodule source from corresponding-source archives.
for dep in "$jolt" "$godotcpp"; do
  [[ -z "$(git -C "$dep" ls-files --stage | awk '$1 == "160000"')" ]] || {
    echo "Dependency has gitlinks; corresponding-source packaging needs explicit expansion." >&2; exit 2;
  }
  [[ -z "$(git -C "$dep" status --porcelain --untracked-files=no)" ]] || { echo "Dirty dependency source" >&2; exit 2; }
done
mkdir -p "$output"
stage="$output/runtime"
mkdir -p "$stage/bin" "$stage/game/bin" "$stage/geo" "$stage/licenses" "$output/source"
install -m755 "$build/br_fixture_trace" "$build/br_jolt_tests" "$stage/bin/"
install -m755 game/bin/libbr_extension.so "$stage/game/bin/"
for f in berghem.gdextension fixture_scene.gd main.tscn project.godot qualify.gd qualify_auto.gd; do
  install -m644 "game/$f" "$stage/game/$f"
done
install -m644 geo/runtime_parity.py "$stage/geo/runtime_parity.py"
install -m755 tools/qualify-package.sh "$stage/qualify-package.sh"
install -m644 LICENSE "$stage/licenses/BergamoRide-GPL-3.0-only.txt"
install -m644 "$jolt/LICENSE" "$stage/licenses/Jolt-LICENSE.txt"
install -m644 "$godotcpp/LICENSE.md" "$stage/licenses/godot-cpp-LICENSE.md"
{
  printf 'commit=%s\n' "$commit"
  printf 'jolt=%s\n' "$(git -C "$jolt" rev-parse HEAD)"
  printf 'godot_cpp=%s\n' "$(git -C "$godotcpp" rev-parse HEAD)"
  printf 'godot_required=4.4.1.stable\nplatform=linux-x86_64\n'
  printf 'source_repository=https://github.com/gahitchi/berghem_ride/tree/%s\n' "$commit"
  printf 'corresponding_source=companion C01 source artifact from same CI run\n'
  printf 'purpose=synthetic diagnostic only\n'
  cmake --version | head -n1
  ldd --version | head -n1
} > "$stage/BUILD.txt"
# Tar archives preserve executable permissions when downloaded as CI artifacts.
git archive --format=tar.gz --prefix=BergamoRide/ --output="$(realpath "$output/source")/BergamoRide-source.tar.gz" "$commit"
git -C "$jolt" archive --format=tar.gz --prefix=JoltPhysics/ --output="$(realpath "$output/source")/Jolt-source.tar.gz" HEAD
git -C "$godotcpp" archive --format=tar.gz --prefix=godot-cpp/ --output="$(realpath "$output/source")/godot-cpp-source.tar.gz" HEAD
cp "$stage/BUILD.txt" "$output/source/"
(
  cd "$output/source"
  sha256sum ./*.tar.gz BUILD.txt > SHA256SUMS
)
(
  cd "$stage"
  find . -type f ! -name SHA256SUMS -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS
)
tar -C "$stage" -czf "$output/bergamoride-c01-linux-x86_64.tar.gz" .
(
  cd "$output"
  sha256sum bergamoride-c01-linux-x86_64.tar.gz > SHA256SUMS
)
echo "Diagnostic package built from $commit"
