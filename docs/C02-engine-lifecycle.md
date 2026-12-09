# C02 — Engine stall, ignition and restart
Implementation only; no build, CI, execution or testing in this pass. Synthetic engine parameters; no Zontes admission. Existing direct torque diagnostic and default binary clutch remain unchanged.

## State
Crank speed is separate from combustion state. Ignition off cuts fuel/combustion on next accepted tick, but crank retains inertia and can be back-driven. Firing stops below 40 rad/s (~382 rpm), restarts at 65 rad/s (~621 rpm) with ignition enabled and starter or forward back-drive; a rotating crank may relight when ignition is restored above threshold. Hysteresis prevents threshold chatter; state changes at tick boundaries, not exact combustion event time. No RPM reset on stall. Starter supplies up to 5 Nm with linear speed falloff to 120 rad/s; request is ignored when ignition off, firing, or interlocked (in gear with clutch engagement >0). Ideal electrical energy source; battery, compression cycles, starter heat and actual engine cranking curves are not modeled.

## Stop event
Constant per-tick combustion/starter torque and prescribed wheel speed as before. If implicit midpoint predicts negative crank speed, bisect the duration to the zero-speed crossing, then hold crank at zero with a unilateral reaction for the remainder. At zero speed the reaction does no work; clutch remains friction limited and can oppose a reversing shaft. Use the time-averaged clutch torque for Jolt and record clutch slip losses in both segments. Engine residual includes starter work, combustion work, drag and clutch dissipation and signed wheel work; only a prescribed-shaft subsystem audit, not integrated Jolt energy. Non-reversing crank is a modeling assumption; real reverse rotation and crank compression are not resolved. Overspeed, invalid input and unrelated physics failures still reject. No automatic clutch or rider assistance.

## Controls
Godot I toggles ignition; hold K to request starter. Scene starts at idle with ignition on; reset restores initial state. Starter blocked in gear unless clutch fully disengaged. Existing step_drive_ticks remains a compatibility wrapper with ignition on and no starter; new step_power_ticks carries power commands. HUD and headless JSONL expose ignition/firing, starter command/interlock/torque/work, zero-speed stop and per-last-tick events. Events may be missed when sampling batches; status is current. Progressive clutch remains opt-in.

Runner example (not executed): `./build/br_rig_runner output/engineering-ground/mesh.brmesh 240 0 --drivetrain --cold-start --starter`. This still runs the unbalanced rig. Independent crank probe below avoids unrelated rig falls.

## Deferred qualification
`br_drive_probe` runs an explicit prescribed-wheel scenario: idle -> loaded clutch against stationary shaft -> ignition-on restart in neutral -> ignition off -> reverse shaft. Emits each tick and energy residual, not an automatic pass receipt. Need compile, stall/restart and interlock timing, zero stop reaction, bump start, overspeed and energy checks, convergence, full rig and Godot checks. No qualification results claimed.
