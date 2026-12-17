# Road response 02 restart checkpoint

Branch `dynamics/zontes-road-response-02` starts at Cycle 08
`b2c721bd4b674f1053f9d4549ebc18555ef1e330`. The owner requested a physics
pass on steering and lean, acceleration and clutch, stopping, suspension and
grip. Preserve walking-speed balance. Cycle 08 remains pending visual review.

## Status at shutdown

Work in progress. The runner and native extension built with the pinned Jolt
revision `0373ec0dd762e4bc2f6acdb08371ee84fa23c6db`. Local configure and
build logs and binary hashes are in `output/motorcycle-dynamics-02/`.
The pre-edit Godot game and runner are in `../builds/road-response-01/`.
No new ride, input, regression or handling tests have run. All new coefficients
are provisional. No OEM calibration or handling improvement is claimed.

The separate opt-in revises bank tracking, throttle response and clutch
take-up, schedules compression and rebound damping from suspension travel,
and limits brake pressure with prior contact load and lean before ABS.
Tyre impulse limits use the rolling demand from Jolt's wheeled controller
and a low-slip adhesion floor. Inspect the transition to sliding and the
pressure limiter on rear unloading. Existing balance assist and feet logic
are unchanged. Verify actual walking behaviour against the archive.

## Resume

From the repository, use the following unqualified candidate launch command.

```bash
python -B -m tools.c04.ride_session launch output/cycle08/owner-review \
  --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64 --response-02 --start mura-east
```

Use `--dynamics-candidate` in place of `--response-02` for the previous profile.
The runner accepts `--response-02` in place of `--road-dynamics`.

Next extend `game/qualify_motorcycle_dynamics.gd` to select the new final
load argument. Run the existing 14 gates and compare both profiles on the
same inputs, including walking turns, combined braking, throttle roll-on,
stopping and a controlled bump. Run the Godot keyboard smoke and repeat
`output/cycle08/ride/command.json` with the new flag, recording all results
in a fresh directory. Preserve previous receipts. Watch free space (5.4 GB
at checkpoint). Do not proceed to San Vigilio.
