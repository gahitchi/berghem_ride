# Zontes road response

## Decisions and design

Castle Review 04 is the comparison reference. Development uses `dynamics/zontes-road-response`. Its native extension, Godot project and runner were copied to `../builds/castle-review-04-baseline` before editing. Both runs use the same hashed castle manifest, physics tick and keyboard actuator rates. See the [research catalogue](motorcycle-dynamics-research.md).

| Option | Dynamical coverage | Gameplay, cost and integration |
| --- | --- | --- |
| TUM MBSim, FastBike, BikeSim | Separate fork, rider, suspension and tyre states, with stability and trim controls | Strong engineering references. A full migration needs Zontes mass, trail and tyre data, custom integration and qualification of all existing terrain contacts. |
| Jolt vehicle plus road rider and bounded clutch | Retains the 240 Hz rigid chassis, spring load transfer, combined-slip impulses, ABS, mechanical starter and native implicit crank-to-wheel coupling | Native Godot integration and a small bounded control model. Independent fork, frame flex and measured camber thrust remain out of scope for admission. |
| Unity or Unreal game controllers | Broad range from prescribed roll and raycast grip to torque-driven steering | Useful for input feel and control layout. A port would still need Zontes evidence and alter the existing scene collision interface. |
| Chrono tyre models and VDrift powertrain | Camber, relaxation, combined slip, torque maps and crank dynamics | Keep as reference implementations. Published example tyres and car clutch data do not identify the Zontes. |
| Cylinder-level Engine Simulator | Crank, combustion and audio pressure pulses | Good acoustic research. A second crank would make dashboard, sound and drivetrain disagree. |

The old road rider requests a wheel angle and builds a lean correction afterward. It has a 27.5° target limit and an additional speed-dependent Jolt steering clamp. At 62 km/h, a 220 ms keyboard tap in the powered-off turning fixture reaches 6.4° of bank. The older direction-change fixture holds each key well beyond that tap and reports peak bank. The real input path and both fixtures use progressive steering. The difference comes from the requested quantity and duration. No steering hardware or key remapping fault was found.

Preserve direct low-speed steering. At road speed map rider intention to bank, use roll error and rate to command the steer axis, and use current bank for curvature feed-forward. A finite-inertia, torque-limited steer actuator carries the command into the native wheel angle. Wheel collision, suspension and tyre forces stay in Jolt. Retain the optional push about the contact line as a rider balance model and reserve lean during combined cornering and braking. Keep the existing estimated caster and cylindrical contact for this pass. Front-assembly trail, tyre-crown geometry, camber thrust and articulated rider inertia need evidence before adding a new force model.

The old engine uses a synthetic .055 kg m² inertia, viscous damping alone and an idle compensation term even far above idle. Its implicit clutch transmits torque in proportion to slip with no friction capacity. Keep the native crank and its implicit ratio-and-wheel coupling. Use warm-idle feedback near idle, throttle-dependent torque and pumping, a torque-cut limiter and a finite wet-clutch capacity. Distinguish documented Zontes values from approximations and keep dashboard and audio driven from the solved crank.

## Building

The new profile is opt-in. Keyboard directions still ramp with independent application and release rates. The physical controller blends direct wheel steer into roll control between roughly 10 and 23 km/h. At road speed, achieved bank supplies the steering feed-forward and roll error determines the brief opposing steering response. A bounded steer-axis actuator adds response time and exposes commanded torque. The two tyres, suspension, ABS and rider-support impulses remain in the native solve. This changes chassis bank and tyre contact, which the existing rider, wheel poses and cameras follow.

The crank uses the same native angular-velocity state for idle, starting, driving, overrun and the limiter. The fitted full-throttle map keeps the Zontes-family 13 Nm ceiling and 10.8 kW rated-power ceiling. Signed closed-throttle losses and low-speed idle feedback are applied to that crank. The clutch capacity scales over the existing lever travel, with the six gear ratios and final drive in the Jolt implicit coupling. The limiter interrupts combustion and audio load together. The LCD, HUD and synthesizer read the same RPM.

The owner-supplied Italian manual supports 1,400–1,600 RPM hot idle, 3.333 primary and the six nominal ratios. The existing final-drive estimate is 43/14. The LCD clip `KPsbnaZ1Cm4` shows the stationary, neutral tachometer around its lower two graduations near 20–22 seconds, consistent with documented idle. The local video copies have no audio stream. Visible frames lack a simultaneous tachometer and known throttle trace suitable for estimating coast-down, crank inertia or ECU cut speed. The 0.015 kg m² crank inertia, 28 Nm crank-equivalent wet pack capacity, coast-down losses, 10,300/10,000 RPM cut and restore, and lumped chassis/steer inertia therefore remain estimates. Loaded radius, physical trail and independently measured camber thrust are unresolved. Rake, tyre size, suspension geometry and the native combined-slip budget carry forward from Castle Review 04. No new bike or engine parameters came from the sportbike or car references.

## Testing and reporting

| Repeatable comparison | Castle Review 04 | Road response |
| --- | ---: | ---: |
| 220 ms left tap, 62 km/h entry | 6.1° peak bank | 7.9° peak bank |
| Sustained left key, 70 km/h entry | 27.3° | 39.3° |
| Slalom at 62 km/h entry | approximately ±22° | approximately ±39° |
| Neutral RPM at end of short throttle blip | 2,370 | 4,136 |
| RPM 4 seconds after closing throttle from high RPM | 7,675 | 1,538 |
| Positive starting distance on 16% grade, 9 s test | 7.0 m | 7.1 m |

All 14 scripted gates passed. The candidate pulled through all six gears with the clutch open at every shift, stalled and restarted when deliberately stopped in gear, and produced negative clutch torque during engaged overrun. Across the three 43 m target-radius entries, measured median radii were 42.1, 43.1 and 40.5 m at median speeds of 24, 40 and 54 km/h. At 57.5 km/h during the combined-braking test, the rear transiently unloaded for two 60 Hz samples during high simultaneous brake demand. The bike stayed upright and the rear contact recovered.

The actual Godot keyboard scene passed startup, first-gear launch and brake-stop checks at Beltrami and Cavagnis Hairpin. The unchanged closed-course geometry also completed a powered native journey, stopping and restarting at Viale, Mura, Beltrami, Cavagnis and the castle approach. It reached 4,754.55 m of the diagnostic line with both tyres supported throughout the 630,194 counted driving ticks. These runs exercise native response. Graphical ergonomics, sound on the target device and driver confidence require owner gameplay.

The 60 Hz traces include key states, actuator values, wheel angle, roll and yaw rates, suspension travel and contact loads. The candidate trace also includes steering actuator torque, signed tyre slip and force, crank torque, clutch capacity/torque/slip, ratio and limiter. The Castle archive predates the additional force and torque fields, so unavailable baseline channels are null. The candidate is a game-ready approximation at this stage. Rounded tyre contact, dynamic trail, a separately simulated fork and rider, and target-bike ECU and clutch measurements are the main fidelity limits.

Logs and plots are staged in `output/motorcycle-dynamics-01`. The two JSONL traces are named `castle.jsonl` and `candidate.jsonl`. `summary.json` contains the checks, `route-native.log` records the full route, and the plots are `comparison.png` and `actuator-and-contact.png`.

### Manual comparison

From the repository on the owner machine, run the comparison commands sequentially. Exit one session before opening the other. The first uses Castle handling with the same route. The second enables the revised dynamics. The last two jump to focused review points.

```bash
cd ~/BergamoRide/repo
batch=output/c04-primary-20261212
godot=../toolchain/Godot_v4.4.1-stable_linux.x86_64
python -B -m tools.c04.ride_session launch "$batch/castle-review-04" --godot "$godot"
python -B -m tools.c04.ride_session launch "$batch/castle-review-04" --godot "$godot" --dynamics-candidate
python -B -m tools.c04.ride_session launch "$batch/castle-review-04" --godot "$godot" --dynamics-candidate --start beltrami
python -B -m tools.c04.ride_session launch "$batch/castle-review-04" --godot "$godot" --dynamics-candidate --start cavagnis-hairpin
```

Hold **Y** to start. Try a short **W** blip in neutral, then a longer one and release. On a clear closed-course stretch, compare a short **A/D** tap, a sustained bend, and release back to upright. At Beltrami, select first with **E**, hold the rear brake with **X**, request modest throttle with **Shift+W**, and feed the clutch with **V**. Release **V** to hold its position and ease off **X** as the bike takes load. Press **Space** to pull the clutch during **Q/E** gear changes. **Tab** changes camera.

To launch the binary and scene archived before development, independently of the current branch:

```bash
cd ~/BergamoRide/repo
session="$PWD/output/c04-primary-20261212/castle-review-04"
digest=$(sha256sum "$session/manifest.json" | cut -d' ' -f1)
../toolchain/Godot_v4.4.1-stable_linux.x86_64 --path ../builds/castle-review-04-baseline/game \
  res://jolt_bike_viewer.tscn -- "$session" --road-preview --powertrain-candidate \
  --progressive-clutch "--c04-preview=$digest" --lean-assist --keyboard-riding
```

To reproduce the automated comparison after building the pinned native extension:

```bash
cd ~/BergamoRide/repo
cmake --build build-zone --target br_jolt_bike_runner br_extension -j 4
python -B -m tools.physics.motorcycle_dynamics \
  --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64 \
  --baseline ../builds/castle-review-04-baseline/game \
  --output output/motorcycle-dynamics-01
```
