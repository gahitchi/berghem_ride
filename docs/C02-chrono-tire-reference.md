# C02 — Project Chrono tire reference extraction

Implementation only; no build, CI, execution or production admission. Adapted selected BSD-licensed routines authored by Rainer Gericke at Chrono commit 795dff3cc702996b03ac7bac1fa8042d1eb2c81f. See `third_party/chrono/LICENSE` (upstream verbatim) and the existing source lock. BSD-3-Clause source adapter stays separately identified; original GPL project code retains GPL-3.0-only. No Chrono dependency, car tire TIR data, new simulation engine or runtime force owner.

## What was actually reused

- ChTMeasyTire::CombinedCoulombForces (also present in ChPac02Tire): two independent Dahl bristle states, pre-update elastic plus damping force, backward Euler and trapezoidal integration, combined force circle. Adaptation uses explicit state, dt and Coulomb limit; algebraically equivalent normalized denominators.
- ChTMeasyTire::tmxy_combined and horizontal resultant in Advance: direction-dependent initial slope, peak and sliding force/slip; rational adhesion segment, two-parabola or cubic transition, sliding plateau. Equal peak/sliding force guarded explicitly, validation rejects malformed curves.
- Low/rolling speed blend adapted with absolute speed and cosine weight between 1 and 3 m/s; not an exact reproduction of Chrono's SineStep interpolation or reverse policy. Other Chrono state preparation, tire geometry, load interpolation, startup transition, camber/aligning/rolling-resistance moments and parking torque NOT ported. No Pacejka coefficient set or proprietary commercial model claimed.

The actual Chrono source labels the standstill Dahl routine experimental. Its force is evaluated before state integration, force saturation does not project the stored bristle, and its two-axis states can store more elastic energy than a single isotropic force circle suggests. Hence this is an independent comparison, not an automatic stability upgrade. Energy plus work is exposed, NOT labeled a conservation residual; dissipation and blend work are not a proven energy identity.

## Common prescribed scenarios

br_chrono_tire_probe links the existing tire library and calls evaluate_tire for the canonical toroidal geometry, normal load, contact point and the existing force comparison. Upright, fixed horizontal plane and no camber source. Existing tire memory, BE Dahl memory and trapezoidal Dahl memory remain independent. Actual contact-point velocity comes from v + omega cross lever, same as the current tire. Use the smaller current axis grip capacity as Dahl's isotropic limit; use load-scaled existing stiffness and synthetic peak/sliding knots for the rolling reference. Damping 50 N s/m is synthetic. No coefficients identified from the ZT125-U. On detachment reset both Dahl states and report discarded energy; not a claim of exact Chrono detach behavior. Only one reference sample per physical timestep, no actual Jolt force application.

Scenarios: lateral preload, zero-slip retention, combined slip, reduced load, reversal, detach, reattach, two speeds in the transition, rolling combined slip, reduced grip. Emit every tick including raw and limited force, next bristle, work and stored energy change, existing model residual/dissipation and blended output. Optional 480 Hz run doubles steps per phase for same physical durations.

Unexecuted:
```sh
cmake -S . -B build-reference -DBR_JOLT=OFF -DBR_GODOT=OFF
cmake --build build-reference --target br_chrono_tire_probe
./build-reference/br_chrono_tire_probe > chrono-tire-240.jsonl
./build-reference/br_chrono_tire_probe --fine > chrono-tire-480.jsonl
```

## Next admission checks

Compile standalone; compare against original upstream routines with known state/inputs and independent test vectors. Verify sign, endpoints, directional combined slip, force saturation after load changes, state reset, zero-speed retention, energy plus work, and timestep convergence. Compare rolling transitions with measured motorcycle tire data; evaluate Pacejka motorcycle coefficients and camber/aligning moments separately. Integrate only after qualification, with one contact owner and unchanged original default. No tests run, no claim of performance or gameplay readiness.
