# C02 — Jolt motorcycle comparison backend

Implementation-only, isolated headless executable. Uses the pinned Jolt MotorcycleController, VehicleConstraint, WheelSettingsWV, VehicleEngine and VehicleTransmission APIs directly, no copied solver or new dependency. See upstream/reference-lock.json and Jolt MIT notices. Existing multibody rig, tire model, physical crank lifecycle and Godot viewer untouched. No build, CI, execution, or gameplay admission.

## Comparison contract
Same decoded canonical synthetic engineering mesh, flat station 1 only, station-specific ray checks at x=10 and 11.4 m, fixed 240 Hz step and samples every 24 ticks. Same world axes (+X forward, +Y up, +Z right); Jolt local +Z forward rotated to world +X. Nominal wheelbase 1.4 m, radius .30 m, width .11 m, chassis height .80 m, total lumped 241 kg (matches 75 kg rider rig), approximate wheel spin inertia from the original wheel masses. No separate rigid wheel/leg bodies, no exact mass tensor parity. Native Jolt cast-cylinder contact owns all wheel forces; do not attach custom tire forces. Suspension geometry, travel, frequency/damping and friction are provisional, not identified from the detailed model or Zontes. Engine/gear ratios and nominal torque/inertia taken from existing synthetic DriveParameters; Jolt default torque curve and RPM clamp differ, no starter, stall, clutch capacity bound or realistic rider dynamics. Separate front and rear brake channels use Jolt brake and handbrake torque settings (not an actual handbrake). Initial gear neutral and clutch disengaged, first commanded tick disengaged. Inputs constant for the run, no shift timeline.

By default lean controller and lean steering limit both OFF; --lean-assist explicitly enables both. The built-in lean controller applies external corrective angular and linear impulses, not countersteering by a physical rider. Hard pitch/roll cone disabled in both modes. Raw mode may immediately fall. The lean-assist path is a gameplay comparison only, not physically equivalent or admitted to final game. This flag does not change progressive clutch default in Godot.

## Commands (not executed)
```sh
cmake -S . -B build -DBR_JOLT=ON -DBR_GODOT=OFF
cmake --build build --target br_jolt_bike_runner
./build/br_jolt_bike_runner output/engineering-ground/mesh.brmesh 240 8 0 0 0 0 0 0
./build/br_jolt_bike_runner output/engineering-ground/mesh.brmesh 240 8 .1 0 0 0 0 0 --lean-assist
./build/br_jolt_bike_runner output/engineering-ground/mesh.brmesh 240 8 0 0 .4 .4 0 0 --lean-assist
```
JSONL includes world chassis transform, velocities, lean, engine RPM, transmission, commanded inputs, contact positions/normals, wheel speed/steer, suspension travel and raw Jolt constraint lambdas; initial wheel contact unevaluated. Lambda values are solver impulses, not independently verified load. No wall-time performance measurements yet. Standalone mesh decoder does not authenticate provenance, like existing rig runner.

## Admission backlog
Build against pinned Jolt, run station validation, compare initial geometry and sign conventions, contact and impulse telemetry, straight coasting, steering with and without assist, braking distance, throttle and clutch, repeatability and cost. Add common trace comparison only after data collected. If successful, expose as optional Godot comparison mode; never silently change physics backend or label synthetic parameters as stock Zontes. Existing six/eight/sixteen-body physics remain available.
