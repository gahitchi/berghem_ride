# BergamoRide
Native Linux, offline, free/open-source motorcycle simulator. Città Alta at 1:1 scale first; stock orange/blue 2024 Zontes ZT125-U. Geometry and physics are non-negotiable. RIDE 4 is a usability/handling reference, not a source of assets.

## C01 foundation
This is not yet a playable simulator. The native contract and data admission checks are implemented; Jolt, GDExtension and real data ingestion remain open.

```sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build
ctest --test-dir build --output-on-failure
python3 -m unittest discover -s tests -p 'test_*.py' -v
./build/br_headless
```
Requires C++20, CMake 3.20+, Ninja and Python 3.10+. No network required for foundation tests. Open game/project.godot in Godot 4 for the diagnostic shell only.

Read docs/C01.md for scope and acceptance. Code: GPL-3.0-only; third-party data/assets require separate rights.
