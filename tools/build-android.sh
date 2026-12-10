#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# Cross-build the GDExtension only; this does not produce an APK.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ndk="${ANDROID_NDK_HOME:-${ANDROID_NDK_ROOT:-}}"
if [[ -z "$ndk" || ! -f "$ndk/build/cmake/android.toolchain.cmake" ]]; then
    echo "Set ANDROID_NDK_HOME to an installed Android NDK." >&2
    exit 2
fi
build="${1:-$root/build-android-arm64}"
cmake -S "$root" -B "$build" -G Ninja \
    -DCMAKE_TOOLCHAIN_FILE="$ndk/build/cmake/android.toolchain.cmake" \
    -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-26 \
    -DANDROID_STL=c++_static -DCMAKE_BUILD_TYPE=Release \
    -DBR_JOLT=ON -DBR_GODOT=ON
cmake --build "$build" --target br_extension --parallel "${BR_BUILD_JOBS:-2}"
lib="$root/game/bin/android/arm64-v8a/libbr_extension.so"
test -s "$lib"
# Verify ELF architecture and Android loader page alignment separately before packaging.
file "$lib"
sha256sum "$lib"
printf '%s\n' "Android library built; device execution, APK export and page-size compatibility not qualified."
