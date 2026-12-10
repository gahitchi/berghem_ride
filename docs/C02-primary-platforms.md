# Primary platform decision — Arch Linux and Android

Arch Linux x86-64 and Android arm64-v8a are equal primary product targets. Windows and iOS are secondary; no release or parity claim. Arch benchmark is 1080p/60 FPS on the established laptop; Android initial target is sustained 30 FPS with optional 60 FPS on capable devices at scalable render resolution. Android handset and minimum supported device tier remain undecided. Android API 26 is a provisional native build floor, not a Play Store target-SDK policy.

One source tree, canonical metric map and native motorcycle physics; no separate mobile physics law. Keep 240 Hz as the provisional qualification tick for both, and do not silently drop simulation ticks on slow devices. Render independently at 30/60 FPS, interpolate snapshots, vary draw distance, LOD, shadow/reflection quality, traffic/visual density and texture budgets, and stream spatial tiles. Control input is device-specific; Android must support touch steering/throttle/brakes, configurable sensitivity and optional external controller, with progressive clutch off by default. Accessibility and UI scaling require separate testing. Do not equate render FPS with physics tick throughput.

## First build path
The pinned godot-cpp CMake files include Android support and the pinned Jolt build accepts a toolchain-driven build. Added Android arm64 library entry, distinct library output directory, mobile renderer override and a cross-build script. Run from a clean checkout after installing an Android NDK, CMake and Ninja:
```sh
ANDROID_NDK_HOME=/path/to/ndk bash tools/build-android.sh
```
Uses NDK arm64-v8a toolchain, static C++ runtime, Release CMake configuration and existing pinned dependencies; retains existing godot-cpp template_debug setting. This is an untested native library build path, NOT an APK build. Need align godot-cpp template configuration with export templates, inspect ELF dependencies and 16 KiB page alignment, select pinned SDK/NDK/export templates, configure Android export preset, package native libraries and GPL corresponding source, implement touch controls, verify on actual Android devices. No ABI or Android build success claimed. Existing Arch output path unchanged.

## Comparison framework
`tools/compare_physics.py` captures the standalone tire, engine and steering probes and three matched one-second bike maneuvers (coast, turn, braking) across raw Jolt, assisted Jolt and multibody with rider/feet/balance. Checks trace integrity, numerical invariants and lifecycle events; records binary and mesh digests, host architecture and elapsed process time. Report is not model parity, real-device frame timing or game admission. TUM acquisition/reference evaluator remains separate; no MBSim run or sign mapping yet. Current tolerances are provisional diagnostic thresholds. Failure retained in report, no silent pass for missing binaries. Run after building the diagnostic targets and generating the engineering mesh:
```sh
python3 tools/compare_physics.py --build build --mesh output/engineering-ground/mesh.brmesh --output output/compare-01
```
No build, comparison execution, CI, APK, device testing or measured performance in this pass. Next: qualify Arch first and Android cross-build/device smoke in parallel; add shared in-engine profiler (physics tick latency, render frametimes, memory, thermal stability) and input abstraction.
