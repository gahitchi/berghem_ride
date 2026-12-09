# C02 — Compliant static/rolling tire contact
Implementation only; no build, CI, execution or testing in this pass. Replaces the prior speed-floor slip relaxation in the rounded-tread model with a single tangential elastic state. Primitive contact unchanged. All parameters synthetic; no production admission.

## Law
Let z be a world-space bristle displacement, K=45000 N/m constant isotropic stiffness, and s the actual relative contact-point tangent velocity. Project the previous z into the new tangent frame (projection cannot increase stored energy). Transport speed U=max(abs(vx),abs(rolling)) with NO floor. For x and y, lambda_i=K U/(load/reference_load * rolling_stiffness_i). Trial z_i=(old_i+dt*s_eff_i)/(1+dt*lambda_i), with s_eff_x=s_x and s_eff_y=s_y+camber_speed. Camber speed is U times camber_stiffness/cornering_stiffness times camber angle times the existing low-speed fade. One uniform radial projection of trial force onto the load-dependent anisotropic ellipse. Force=-K*z. This recovers the small-slip rolling stiffness at steady state (lateral response now linear before saturation, not atan); independent old relaxation lengths are superseded. The diagnostic slip denominator still has a floor, not the force state. Old relaxed_longitudinal/lateral JSON fields now represent force-equivalent demands, not old relaxed angles.

At zero slip and zero transport, stored force persists if within the current friction ellipse. A new stationary unloaded contact begins with zero shear; external forces need a small elastic displacement to generate holding force. Rolling transport dissipates stored shear, and envelope reduction induces plastic slip. This is compliant pre-sliding friction, NOT a rigid complementarity constraint, exact hill-hold, or proven stable stiction. No artificially pinned wheel or pose correction.

## Energy
E=.5*K*|z|^2. Backward Euler identity includes projection loss, .5*K*|z-new-old_tangent|^2 numerical loss, dt*K*sum(lambda_i*z_i^2) rolling loss and K*sum(z_i*(1+dt*lambda_i)*(trial_i-z_i)) plastic loss. All theoretically nonnegative. Report residual DeltaE + F dot s * dt + dissipation - camber_input, with camber_input=dt*K*z_y*camber_speed. At detachment clear bristle and report lost stored energy. Camber source is empirical, not a resolved carcass moment; cannot claim whole-contact passivity with nonzero camber input. Prescribed kinematics identity is NOT integrated Jolt energy accounting; old pose force is applied over a native tick. Normal force and geometry selection unchanged. Contact frame switching, surface discontinuity, wheel inertia, explicit coupling stability and timestep convergence remain unverified.

## Future qualification
Prescribed tests for zero-speed memory retention, reversal, detach, transport, friction ellipse, load reduction and camber-off energy identity. Integrated tests for level starts, slope braking, creep, rolling transitions and energy at 240 Hz and finer steps. No runtime tests performed; true rigid stiction and robust edge contact not established.

## Clutch setting
Default manual clutch command is binary: C disengages, V engages, release holds the last command, C wins simultaneous input. This is not a torque bypass or automatic clutch. The native clutch is still bounded and dissipative. Progressive opt-in with --progressive-clutch or F2 while paused and fully disengaged (no queued shift); changes affect the current scene session only. Reset preserves the selected control mode but returns to neutral and disengaged. Progressive C/V slew remains 2 units/s. The setting is off on launch without flag. No persistent production settings menu yet. Keyboard default may stall the current engine; stall/restart is still deferred.

Unexecuted example:
`godot --path game res://rig_viewer.tscn -- /absolute/path/to/engineering-ground 2 --rounded-tread --drivetrain`
Append `--progressive-clutch` to opt in.
