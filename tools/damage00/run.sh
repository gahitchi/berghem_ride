#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
d=tools/damage00
build=../builds/damage00
jolt=${JOLT_SRC:-$PWD/build/_deps/jolt-src}
pin=0373ec0dd762e4bc2f6acdb08371ee84fa23c6db
if [[ ! -d "$jolt" ]]; then
    jolt=$PWD/../cache/damage00-jolt
    if [[ ! -d "$jolt" ]]; then
        git clone --no-checkout https://github.com/jrouwe/JoltPhysics.git "$jolt"
        git -C "$jolt" checkout --detach "$pin"
    fi
fi
[[ $(git -C "$jolt" rev-parse HEAD) == "$pin" ]] && git -C "$jolt" diff --quiet HEAD -- Jolt Build || { echo "Need clean Jolt at $pin" >&2; exit 1; }
cmake -S "$d" -B "$build" -G Ninja -DCMAKE_BUILD_TYPE=Release -DJOLT_SRC="$(realpath "$jolt")"
cmake --build "$build" --target bench -j "${JOBS:-6}"
out=output/damage00/$(date -u +%Y%m%dT%H%M%SZ)-$$
mkdir -p "$out"
{ grep -m1 'model name' /proc/cpuinfo; "$build/bench" --version; python -c 'import numpy,sys,scipy; print(sys.version,numpy.__version__,scipy.__version__)'; echo "Jolt $pin"; sha256sum "$d"/*.{cpp,hpp,py,sh,html} "$d"/CMakeLists.txt; } > "$out/host.txt"
"$build/bench" "$out"
OPENBLAS_NUM_THREADS=1 python "$d/analyse.py" "$out"
python "$d/replay.py" "$out"
(cd "$out" && sha256sum *.csv *.txt *.html > SHA256SUMS)
echo "Results in $out"
