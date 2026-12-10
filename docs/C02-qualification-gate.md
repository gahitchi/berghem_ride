# C02 — Candidate qualification gate

Arch Linux remains primary; CI uses an Ubuntu Linux x86-64 build as a portability check, not an Arch laptop benchmark. Android ambient work remains secondary. This pass introduces executable checks, not new physics or a gameplay admission.

The comparison tool supports standalone and vehicle scopes independently. The C02 workflow runs standalone engine, balance and tire probes plus existing core tests, and separately builds the native vehicle runners and Godot extension. Vehicle failures do not suppress a bridge build or parity check when its prerequisites succeed. Captures JSONL, stderr, hashes and per-run metrics; rejects incomplete traces and numerical failures. Godot bridge smoke rejects out-of-order ticks, invalid bounds and engaged shifts without advancement; runs the same assisted 240-tick neutral steering command as the headless runner and compares sampled chassis position, velocity, quaternion (sign-equivalent), RPM and wheel state. Position/velocity and wheel tolerance 1e-4 SI, quaternion component 1e-5, RPM .01; provisional float-boundary comparison thresholds, not physical accuracy requirements.

Local commands (run from checkout):
```sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DBR_JOLT=ON -DBR_GODOT=ON
cmake --build build --parallel 2
ctest --test-dir build --output-on-failure
python3 -m geo.engineering_ground --output output/engineering-ground
python3 tools/compare_physics.py --build build --mesh output/engineering-ground/mesh.brmesh --output output/compare-c02
mkdir -p output/parity-c02
./build/br_jolt_bike_runner output/engineering-ground/mesh.brmesh 240 8 .1 0 0 0 0 0 --lean-assist > output/parity-c02/native.jsonl
godot --headless --path game --editor --import
godot --headless --path game --script res://qualify_jolt_bike.gd -- "$PWD/output/engineering-ground" "$PWD/output/parity-c02/godot.json"
python3 tools/compare_jolt_bridge.py output/parity-c02/native.jsonl output/parity-c02/godot.json --output output/parity-c02/report.json
```

Even green traces establish only these contracts. No real rider stability, geographic or Zontes admission, frame-rate claim, visual inspection, actual input-event integration, startup/launch, long ride or Android qualification. Build failures and failed invariants must be resolved rather than masked. The new workflow is intentionally eligible for CI; no CI result is asserted at commit time. Existing C01 workflow remains unchanged.
