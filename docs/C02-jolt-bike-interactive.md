# C02 — Interactive upstream Jolt comparison

Implementation only; no build, CI or execution. Headless runner and new Godot bridge share the same baseline class in native/jolt_bike_baseline.hpp; headless JSONL schema retained with added wheel positions. Snapshot reads actual Jolt vehicle wheel model transforms, not duplicated suspension or steering math. Godot presentation uses one primitive chassis and two cylinder wheels. The bridge validates payload checksums, initial speed, expected tick, input bounds and disengaged gear changes. Batch failure can occur after some accepted ticks; fault prevents continuation. No alternate force owner or synthetic rig modifications.

Arch Linux is primary. Run after building the extension and generating engineering ground (commands not executed):
```sh
cmake -S . -B build -DBR_JOLT=ON -DBR_GODOT=ON
cmake --build build --target br_extension br_jolt_bike_runner
python3 -m geo.engineering_ground --output output/engineering-ground
godot --path game res://jolt_bike_viewer.tscn -- "$PWD/output/engineering-ground" 0 --lean-assist
```
Raw mode omits --lean-assist (default); upstream assisted mode applies corrective impulses and steering limiter. No hidden switching. Hard pitch/roll cone remains disabled. Starts paused, neutral and disengaged clutch. P runs/pauses, R resets, W throttle, A/D steering, S/X independent brakes, Q/E adjacent gear shifts require running and disengaged clutch, C/V disengage/engage, F2 toggles progressive clutch while paused/disengaged, F3 saves timing receipt. Progressive clutch off by default; optional --progressive-clutch or F2. Focus loss pauses and cancels pending shift. No ignition/starter/stall in upstream engine. Native 240 Hz and existing metrics helper. Separate diagnostic scene, no change to default project scene or Android ambient path.

Qualification: compile against pinned Jolt and Godot, validate checksum and rejected inputs, exact headless/bridge traces for common commands, initial wheel transforms and wheel axis, neutral-to-first launch, braking, steering, standstill assisted behaviour, raw falls, focus/shift handling, long-run performance on Arch laptop. No gameplay readiness or Zontes admission; primitive visuals and synthetic parameters. No actual integrated comparison or Android testing in this pass.
