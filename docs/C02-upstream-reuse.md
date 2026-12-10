# C02 upstream acquisition and reuse gate

Decision: reuse-first. Keep the existing multibody rig as a comparison candidate rather than rewriting or replacing it without evidence. Source audit performed at the exact revisions in upstream/reference-lock.json. No third-party executable or binary FMU imported; no change to gameplay physics, no production parameter admission, no build or runtime qualification in this pass.

| Candidate | Findings at pinned revision | Disposition |
|---|---|---|
| Jolt MIT | Already pinned in CMake. Motorcycle sample is one chassis plus a vehicle constraint, cast cylinders, artificial lean impulse, pitch/roll limits and illustrative Yamaha-like parameters. Engine SetCurrentRPM clamps to min/max, conflicting with our stall/restart requirement. Transmission offers manual mode, gear ratios and clutch commands. | First integrated baseline candidate as a separate backend, not wholesale replacement. Keep physical crank lifecycle; evaluate isolated curve and transmission utilities. |
| TUM motorcycle_model LGPL-3.0 repo license | MBSim model, parameter XML and Excel, published maneuvers, speed/roll lookup grids. README calls lateral controller PD, but the inspected model uses scheduled proportional gain times target-minus-actual roll plus static steering moment; measured roll rate is supplied but unused in that expression. | Independent steering/plant reference; do not transplant gains or bike data into the Zontes. Audit MBSim dependencies and file notices before redistributing derivative code. |
| Project Chrono BSD-style license | Pac02 and TMeasy source both include a Dahl bristle model for low speed. TMeasy mentions no parking-slip calculations. Force element uses Chrono-specific interfaces and automotive parameters. | First tire candidate: compare constitutive/contact assumptions, isolate pure law only if compatible, retain toroidal geometry/one force owner. No car tire calibration admitted. |

TUM paper linked by upstream: https://www.mdpi.com/2076-3417/10/19/6826 . Chrono tire documentation: https://api.projectchrono.org/wheeled_tire.html . Jolt motorcycle class: https://jrouwe.github.io/JoltPhysics/class_motorcycle_controller.html . TUM newer model described in README uses different data; not interchangeable with pinned published model.

## Reproducible source acquisition

The lock contains commit, Git blob SHA-1 and byte length for selected review files. It is not a full dependency closure. The standard-library tool fetches pinned raw source into an external cache; validates size and Git object digest before publishing each file, refuses corrupt existing files, and emits per-file SHA-256 receipts. It neither executes upstream code nor adds new build dependencies. Keep cache outside the repository. Treat downloaded code as untrusted; inspect before running. Original upstream licenses fetched alongside source. No source vendoring or license changes.

Unexecuted commands:
```sh
python3 tools/upstream_audit.py self-test
python3 tools/upstream_audit.py --cache "$HOME/.cache/berghem-ride/upstream" acquire all
python3 tools/upstream_audit.py --cache "$HOME/.cache/berghem-ride/upstream" verify all
python3 tools/upstream_audit.py --cache "$HOME/.cache/berghem-ride/upstream" tum-steering 13.888889 0.0 0.1
```

The last command implements the inspected steering expression, controller enabled, using verified upstream grids (14 roll rows x 6 speed columns), bilinear interpolation as a reference candidate, no extrapolation, no sign conversion or saturation. Values use upstream coordinate conventions. It is not a port of MBSim or validated interpolation parity. Speed axis includes zero, but that does not make the controller appropriate at standstill. Source-specific gains are not rider assist values. Synthetic self-test is implemented, not executed. Source files were inspected remotely; byte-verified local acquisition and all runtime checks are deferred.

## Admission sequence

1. Baseline: run Jolt motorcycle sample/backend on same metric engineering ground; same nominal mass and wheelbase, fixed tick, explicit distinct physics owner. Compare startup, braking, turning, performance, contact assumptions. Do not mix its wheel constraints with custom tire forces or call its direct lean impulse physical rider behavior.
2. Reference: execute MBSim from reviewed source in isolated environment; compare original steering map and maneuvers against reference tool, align axes and units; identify steering torque response, weave/wobble and stability. No opaque prebuilt FMU by default.
3. Tires: isolate Chrono Pac02/Dahl and TMeasy formulations, inspect camber moments, low-speed transition, slip and combined-force behavior; compare common prescribed kinematics, verify energy and frame signs. Require motorcycle-specific coefficients before production.
4. Integration: replace only after qualification passes, document license and notices, preserve rollback and existing rig. Continue independent configurable aids and default-off progressive clutch. Do not continue speculative rider-control layers until the reference and baseline are exercised.
