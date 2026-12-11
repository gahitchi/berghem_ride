# BergamoRide
Native Linux motorcycle simulator, offline, free/open-source, real Bergamo at 1:1. Città Alta first; stock orange/blue 2024 Zontes ZT125-U. No copied proprietary game assets.
## Development foundation (not playable)
```sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DBR_GODOT=ON
cmake --build build --parallel 2
ctest --test-dir build --output-on-failure
godot --headless --path game --editor --import
godot --headless --path game --script res://qualify.gd
python3 -m unittest discover -s tests -p 'test_*.py' -v
```
Requires C++20, CMake, Ninja, Git, Python GDAL and NumPy, Godot 4.4.1. First dependency build needs internet; use `-DBR_JOLT=OFF -DBR_GODOT=OFF` for offline contract-only builds. Gameplay is not implemented. See docs/C01.md. GPL-3.0-only; data and third-party assets have separate rights.

## Local vertical-slice development candidate
See [BR-01 session pipeline](docs/C02-BR01-session.md) for assembling cached real-road sources, visual overlays and launching the native motorcycle candidate. This is not a verified playable release.
