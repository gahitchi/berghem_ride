# C02 — Articulated rider mass and posture
Implementation only; no compilation, CI, execution or testing in this pass. Optional two-body engineering rider, not human biomechanics or Zontes calibration. Existing six-body riderless diagnostic remains default. Independent of steering balance and drivetrain modes. Progressive clutch remains opt-in.

## Physical construction
The six original bodies total 166 kg. Optional 25 kg pelvis and 50 kg torso bring the total to 241 kg. Box half extents (m) pelvis (.16,.09,.16) and torso (.13,.24,.18); local initial centres (.62,1.04,0) and (.62,1.34,0) in the existing station frame. Chassis/pelvis roll pivot (.62,.98,0); pelvis/torso pitch pivot (.62,1.13,0). Jolt derives inertia from mass and shapes. All eight bodies start with the same translational speed, only wheels spin. Ground collision uses existing rig layer; interbody collision remains excluded globally. No full skeleton, rider separation, crash behavior, hand/foot reactions or articulated legs. Rider remains mechanically attached. Shape overlap is allowed by the existing collision policy. No changes to spring rates, tire load envelope or frame geometry; these may be inadequate at increased mass.

## Posture
Independent normalized left/right and forward/back inputs target +/- .32 rad roll and +/- .40 rad pitch, with physical hinge limits +/- .42 and .50 rad. Relative-angle PD commands saturate at 65 and 90 Nm (roll/pitch). Releasing inputs commands neutral relative posture; not an external world-upright controller. Roll uses chassis-local -X, pitch pelvis-local -Z. Apply equal/opposite internal torque pairs; total applied joint couple sums to zero. No direct position/velocity edits, mass mutation, or scripted COM shift. Physical work comes from the modeled rider actuator; instantaneous pre-step torque*relative rate is diagnostic, not integrated muscle energy or whole-body passivity. Gravity, inertia and joint reaction determine resulting posture. Balance controller remains unchanged and may need retuning with rider mass. No automatic steering/body coordination or standstill support.

## Interfaces
`--rider-body` enables optional bodies. Runner accepts constant `--rider-left=-1..1` and `--rider-forward=-1..1`. Godot arrow keys request posture; release returns target to neutral. New load_station_full and step_rider_ticks preserve old bridge methods. Snapshot/JSONL includes active body list, rider mass/COM, combined COM relative to chassis centre, last accepted posture commands, measured angles/rates, target, torque, saturation and power. Rider-specific telemetry initially unevaluated. Legacy six-body JSON list preserved when rider disabled. No visual character beyond primitive boxes.

Unexecuted examples:
`./build/br_rig_runner output/engineering-ground/mesh.brmesh 240 8 0 0 0 0 --rounded-tread --rider-body --rider-left=0.5 --rider-forward=0.25`
`godot --path game res://rig_viewer.tscn -- /absolute/path/to/engineering-ground 8 --rounded-tread --rider-body --rider-balance --drivetrain`

## Qualification backlog
Compile and validate existing six-body regression, eight-body mass and inertia, station-frame transforms, joint signs and physical limits, internal torque cancellation, relative posture tracking, static COM displacement, front/rear load transfer, steering stability and contact overload, Godot geometry/pose parity, timestep sensitivity. No tests run; no real rider, motorcycle or geography admitted. Next: physical feet-down contact and standing/start-stop support, then controller coordination and configurable assists.
