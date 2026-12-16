# C04 riding controls and cornering

## Decisions

The prior Jolt road candidate reproduced the reported fault on a level test surface. At 12 m/s, steering by a quarter of its range produced 76° of heading change in three seconds and only 0.1° of peak chassis lean. The procedural bike, rider and wheel roots already received native orientations. The chase camera kept the horizon level, which made the small roll harder to see. Review 03 of the environment and the Scan 02 Blender source remain the comparison baselines.

The RIDE 4 PC materials and player accounts were usability references for separate front and rear braking, manual clutch and gear selection, assist controls and responsive key taps. They provide no information about Milestone's actuator curves. BergamoRide keeps a manual clutch and independent brakes. [RIDE 4 PC review](https://vicbstard.com/ride-4-pc-review/) and [PC keyboard and controller settings](https://volx.jp/ride-4-keyboard-controller-setting)

## Design and building

The riding profile uses the pinned Jolt motorcycle constraint, suspension, tyre impulses and drivetrain. Steering requests map progressively from direct bar angle at manoeuvring speed to a turn demand limited by speed, wheelbase, caster and available lean. During turn-in, the front wheel can momentarily steer away before settling into the turn. The chassis then rolls in native simulation. The optional Jolt balance controller now uses the requested curvature and measured lateral acceleration while rolling. Ground contact gates the balance and rider weight shift. Jolt's former target only used tyre impulses, which can miss the net lateral acceleration because the balance solver also applies an impulse at the contact line. [Pinned Jolt controller](https://github.com/jrouwe/JoltPhysics/blob/0373ec0dd762e4bc2f6acdb08371ee84fa23c6db/Jolt/Physics/Vehicle/MotorcycleController.cpp)

Rider weight shift is a bounded gravitational moment from a portion of the existing lumped rider mass. The procedural rider uses the same lateral shift. The chassis and wheels receive the native pose, and the handlebar follows the caster axis and solved front steering angle. Cockpit follows the chassis and rider with roll. Chase keeps a level horizon so the motorcycle's angle is readable against the road. Scan 02 is preserved. The current gameplay preview still renders the procedural rig. The rider moment and lean guidance are engineering approximations with the stock chassis and powertrain candidate, without a measured Zontes tyre or multibody rider calibration.

The keyboard layer advances each actuator at 60 Hz with its own application and release rates. C and V retract and engage the clutch respectively, slow through the friction zone and hold the position when released. Space temporarily pulls the clutch all the way in and allows it to return progressively when released. Q and E queue one shift while C or Space is held. Shifting requires the native clutch to reach zero. Shift+W gives a limited throttle range for starting or creeping. A controller can supply direct normalized actuator positions through the same viewer and native simulation. Physical gamepad mappings and hardware are outside this review. `--no-lean-assist` disables the optional Jolt balancing impulse and automatic feet while the keyboard layer continues to run.

### Keyboard rate settings

The optional configuration file is `user://ride-controls.cfg`, under `~/.local/share/godot/app_userdata/BergamoRide - C01 diagnostics/` on a default Arch setup. Values are fractions of full actuator travel per second. Clutch travel inside the bite zone is further reduced to 27% of the configured engagement or disengagement rate. The default profile and valid configurable sections are below.

```ini
[steering]
apply=2.0
release=3.8

[throttle]
apply=1.7
release=4.0

[front_brake]
apply=2.25
release=4.6

[rear_brake]
apply=2.6
release=5.2

[clutch]
apply=1.65
release=4.8
```

## Testing and reporting

With the same inputs and two supported tyres on Beltrami, the old automatic feet still applied about 371 N of tangential force 4.3 seconds into launch. Throttle opened, the engine was firing and the rear wheel turned at 3.61 m/s tread speed while the chassis crept at 0.31 m/s. That evidence isolates the drag and wheel slip without requiring an engine boost or a grade reduction. In the new profile the automatic feet retract when torque is requested. Under matched partial throttle and clutch modulation, the same checkpoint was 1.58 m/s with zero foot drag. The full route's Beltrami stop also restarted normally. Real first gear nominal reduction is about 29.86:1. The Italian manual's nominal 150 kg running mass plus 75 kg rider requires roughly 0.37–0.40 kN to move up the measured 16–17% grade including provisional rolling resistance. That equates to about 4–5 Nm at the crank with a 90% efficiency assumption. Peak reference power and torque are 10.8 kW and 13 Nm. That comparison is a plausibility bound. It leaves loaded tyre radius, clutch force and low-speed stock torque uncalibrated. [Italian manual evidence](C02-italian-manual-admission.md), [stock torque and gearing evidence](C02-zontes-drivetrain-evidence.md), and [U family catalogue](https://mosportgroup.ch/files/Catalogo-Zontes-2025-Moto-Web.pdf#page=7)

Headless checks covered flat and 16% grade standing departures, braking to rest, clutch hold and return, independent brake rates and first-to-second shifting. On the flat fixture the 7.2 km/h turn produced 6.8° peak bank and the 61 km/h direction change produced +27.0° and −26.9°, with both tyres supported throughout. The end-to-end closed-course qualification covers the Cavagnis hairpin and verifies actual stops and restarts. The live keyboard path also passed departure, braking, pause and reset at Funicolare, Beltrami and Cavagnis Hairpin.

### Manual evaluation

```bash
cd ~/BergamoRide/repo
batch=output/c04-primary-20261212
godot=../toolchain/Godot_v4.4.1-stable_linux.x86_64
python -B -m tools.c04.ride_session launch "$batch/castle-review-04" --godot "$godot"
python -B -m tools.c04.ride_session launch "$batch/castle-review-04" --godot "$godot" --start beltrami
python -B -m tools.c04.ride_session launch "$batch/castle-review-04" --godot "$godot" --start cavagnis-hairpin
```

Hold Y in neutral, then press E for first. On Beltrami, hold X, use Shift+W to feed in throttle and tap or hold V to find the bite. Release X as the motorcycle takes the load. Release V to keep the current clutch setting. Press Tab for alternate cameras and F4 for telemetry. Use the same command with `--legacy-driving` to compare against the original input and dynamics, or `--no-lean-assist` to try the same controls with Jolt balance assistance disabled.
