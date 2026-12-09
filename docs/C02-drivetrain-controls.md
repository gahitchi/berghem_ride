# C02 — Interactive manual drivetrain
Implementation only; no build, CI, execution or testing in this pass. Existing direct-torque invocation preserved; optional drivetrain uses the same native model as headless. No Zontes admission, no automatic stabilization, no gameplay verification.

## Invocation (unexecuted)
`godot --path game res://rig_viewer.tscn -- /absolute/path/to/engineering-ground 2 --rounded-tread --drivetrain`

Starts paused, neutral, clutch fully disengaged, engine at synthetic idle. P toggles run; R recreates initial rig. W throttle, A/D steering torque, S/X front/rear brake. C decreases clutch engagement, V increases it; hold to move at 2 engagement units/s of simulation time, release to hold. Q/E request adjacent gear down/up only while running, clutch fully disengaged and no shift pending. Shift is accepted in a fully disengaged native batch; clutch engagement can resume next callback. Focus loss pauses and cancels pending shift. No auto-clutch, throttle matching, idle hold of the bike, or automatic gear selection. This is a keyboard command slew, not a rider assist. With no balance or stall model, the rig may fall or fault. Controls not tuned.

## Bridge
New load_station_mode and step_drive_ticks preserve older load and step signatures. Mode mismatch, invalid gear/control, tick mismatch and engaged-clutch shift rejected before stepping. Native step errors fault the bridge; batches are not atomic and partial progress on a later-tick failure requires recreation. Snapshot includes accepted gear, engine speed, clutch command, throttle, signed shaft speed, torques, per-last-tick energy terms and algebraic crank residual. Same new telemetry in headless JSONL. The residual is only the prescribed-speed crank subsystem, not integrated Jolt energy. Initial telemetry marked unevaluated.

## Deferred qualification
Compile native and Godot extension; import scene; validate legacy direct mode, neutral rev, shift interlocks, C/V endpoint saturation, focus-loss cancellation, reset, invalid batch handling, engine braking, stall/restart and integrated energy accounting. No tests run; no claim that scene is usable until qualified.
