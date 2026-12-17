# Physics 03 · tyre and chassis candidate

Owner ride review is pending. This branch builds on the [keyboard and mouse
checkpoint](motorcycle-dynamics-02.md) and uses the existing Cycle 08 road.
From the checkout on the Arch laptop, launch with

```bash
__NV_PRIME_RENDER_OFFLOAD=1 __VK_LAYER_NV_optimus=NVIDIA_only \
python -B -m tools.c04.ride_session launch output/cycle08/owner-review \
  --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64 --physics-03 --start mura-east
```

Use P to resume, Y to start in neutral, E for first and V to engage the clutch.
Shift+W gives fine throttle. Tap or hold A/D, brake separately with S/X,
pull Space to shift with Q/E and use C to disengage. Hold right mouse and
drag to look around. Release to recenter. Tab cycles cameras.

For comparison use `--response-02` or `--dynamics-candidate` in place of
`--physics-03`. For a simulated grip experiment append `--contact 250 250 0.75`
to Physics 03. The arguments are cold front/rear gauge pressure in kPa and
a uniform road grip multiplier. The default is 250, 250, 1.0. All changes
are local to the selected session. The scales are experimental and have
no mapped correspondence to real road conditions.

## Native model

* Each axle advances one casing state per 240 Hz tick. The preceding
  suspension impulse loads a nonlinear spring and viscous damper in series
  with the suspension. The implicit deflection changes Jolt's next rounded
  cylinder cast. An estimated elliptical footprint depends on contact load,
  pressure, section width and deflection. The rolling radius uses bank angle
  relative to the contact plane and one third of deflection. Wheel inertia
  stays fixed. Suspension stiffens progressively in the final 22% of travel.
* Longitudinal and lateral slip relax over distances linked to footprint
  length. A normalized combined-slip curve lowers grip past the peak.
  Lateral authority builds with casing shear. Pressure, heat, wheel load,
  shoulder use and surface friction affect the shared impulse budget. The
  original walking-speed steering, balance assist and foot logic remain.
* Jolt applies the road impulses once. During a moving lock the tyre can
  exert more torque than the brake can hold. The excess angular impulse
  restores wheel spin up to rolling speed. This fixed the rear wheel remaining
  locked three seconds after release in the first two runs.
* Sliding and rolling losses heat the tyres. A lumped gas temperature
  changes pressure, radial rate and rolling loss. Disc temperatures respond
  to brake work and airflow. The estimated fade curve has a unit test only.
  Contact loss clears slip memory while thermal state persists.
* Godot deforms the rotating rubber at the native support plane and bulges
  the sidewall locally. Rims and Scan 02 remain unchanged. Dissipated slip
  power drives a filtered scrub sound. The sound contract covers synthesis.
  Device playback and subjective feel still need owner review.

The [Italian manual record](../profiles/bikes/zontes-zt125-u-2024-italian-manual.json)
supplies tyre sizes and a 250 kPa figure. Applying it to both axles is a
simulation assumption. Rates, contact areas, loaded radii, relaxation
lengths, grip, heat and fade are estimates. This is a reduced model with a
single rounded cast per wheel, a rigid combined rider/chassis and an assisted
lean controller. It does not resolve distributed tread stresses, separate
camber thrust, articulated fork and rider motion, wear or local wet surfaces.

Reviewed pinned Jolt MIT `0373ec0dd762e4bc2f6acdb08371ee84fa23c6db`
VehicleConstraint and WheeledVehicleController callbacks and the local
BSD-3-Clause Chrono TMeasy source at `d3c616e221be073143e156a888b442a84d84264e`.
Reused the existing [Chrono curve adaptation](../native/chrono_tire_reference.hpp)
from `795dff3cc702996b03ac7bac1fa8042d1eb2c81f`. The research rig's complete
tyre force evaluator would duplicate native contact. No new dependencies.

## Evidence

[Qualification receipt](../data/receipts/motorcycle-dynamics-03.json).
All 14 historical checks, six keyboard and handling checks, nine contact
checks, ten CTests and the audio and mesh contracts passed. The two older
profiles reproduced their saved fixture traces byte for byte.

| Matched test | Simulation result |
| --- | --- |
| Combined stop from 48.44 km/h to below 0.1 m/s | 17.15 m at default grip, 19.20 m at 0.55× |
| Coasting to combined braking | Front 6.63 → 10.70 mm, rear 5.71 → 1.68 mm deflection |
| Front inflation experiment, 250 → 175 kPa | Median deflection 6.62 → 8.02 mm, estimated width 50 → 62 mm |
| ABS disabled, rear lock from 62 km/h entry | Relaxed slip below 1% in 0.367 s after release |
| Vertical acceleration RMS, three bumps | 1.36 m/s², previously 1.45 m/s² |
| Walking turn | 11.27° peak bank, previously 11.44°, both wheels supported |

The Mura East scene passed native start, braking, restart, mouse look
and 223,266 support probes with default and alternate settings. A separate
scripted 4,754.54 m ride completed all five restarts and 574,060 supported
ticks per wheel. Peak sampled speed was 10.63 km/h. Faster manoeuvres used
synthetic fixtures. The parked RTX 4050 Forward+ capture is in
`output/motorcycle-dynamics-03/render-01/front-loaded.png`.

### Repeat on the laptop

Use a fresh output directory and the existing 02 fixtures and 01 archive.

```bash
set -e
d="$PWD/output/motorcycle-dynamics-03/repeat-01"
m="$PWD/output/motorcycle-dynamics-02/attempt-06"
mkdir "$d"
cmake --build build-zone --target br_jolt_bike_runner br_extension br_zontes_road_load_tests -j 4
ctest --test-dir build-zone --output-on-failure
../toolchain/Godot_v4.4.1-stable_linux.x86_64 --headless --path game \
  --script res://qualify_motorcycle_dynamics.gd -- "$m/flat.brmesh" "$m/slope.brmesh" \
  "$m/straight.brmesh" physics03 "$d/run.jsonl" "$m/bumps.brmesh" > "$d/run.log" 2>&1
python -B -m tools.physics.contact_tyre "$d/run.jsonl"
```

The native command array is saved at
`output/motorcycle-dynamics-03/ride-03/command.json`. It differs from the
Cycle 08 command only in the handling flag. Keep new logs and JSONL in
a fresh directory. Source files, docs and compact receipts are tracked.
Local builds, rendered output and full traces stay outside Git.
