# Road response 02 · keyboard and handling checkpoint

The opt-in build uses the Cycle 08 environment. The previous profile remains
available with `--dynamics-candidate`. Owner handling review is pending.

```bash
python -B -m tools.c04.ride_session launch output/cycle08/owner-review \
  --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64 --response-02 --start mura-east
```

P resumes. Hold Y to start in neutral, E for first, Shift+W for fine throttle
and V to feed the clutch. A/D steer, S/X brake independently, Space pulls
the clutch for Q/E shifts. Hold the right mouse button and drag to look
around. Release to recenter. Tab cycles views. Mouse input affects the
camera only. See [riding controls](C04-riding-controls.md) for rate settings.

At road speed, short repeated presses sustain partial bank, releasing the
key eases out, and reversing direction crosses centre faster. Brake or clutch
input preserves a quick throttle cut. The temporary Space lever returns faster
at speed. The manual bite controls retain their original travel rates.
Analogue input still bypasses the key ramps. Ride 4 informed the control goals.
The rates and models are original estimates.

The 240 Hz Jolt controller anticipates bank reduction under braking, uses a
bank-corrected steering target, and retains the low-speed balance controller.
The existing torque ceilings and ratios remain. The clutch capacity at 32%
engagement is about 2.5 Nm. Earlier lower capacity failed restart four on
the route. Damping varies with suspension speed. The dry rolling coefficient
of friction is about .97 at reference load, blended back to Jolt sliding
friction. Predicted impulse demand shares an ellipse with lateral grip.
Pressure responds to load and bank, with a conservative rear lift limit when
ABS is armed. Tyres still use rigid cylinder casts at this checkpoint.
No new third-party dependencies. See [pinned research](motorcycle-dynamics-research.md).

## Measured in Godot 4.4.1

| Same scripted inputs, 60 Hz samples | 01 | 02 |
| --- | ---: | ---: |
| 100 ms tap, 62 km/h entry, peak bank | 1.6° | 3.0° |
| 100 ms on/off for 2 s, peak bank | 3.0° | 12.2° |
| Slalom reversal to upright | 550 ms | 483 ms |
| Space release to 98% engagement in second | 1367 ms | 383 ms |
| Combined stop from 48.45 km/h to below 0.1 m/s | 13.46 m | 17.19 m |
| Combined stop frames missing wheel contact | 77 | 0 |
| Corner braking, speed lost in 0.7 s | 8.18 km/h | 8.45 km/h |
| Three synthetic bumps, vertical acceleration RMS | 1.87 m/s² | 1.45 m/s² |

The longer stop is a tradeoff for rear support. The original 14 gates and
six new checks passed after three early combined-braking failures. All
archived 01 fields matched. The 300-frame walking turn matched across both
profiles. All ten CTests and the existing Godot controls checks passed.
The headless Mura East scene verified launch, braking and camera return in
chase and cockpit, with 223,266 support probes and zero misses. The scripted
native route completed 4,754.54 m with five restarts and both wheels supported
for all 573,160 counted ticks. Its peak sampled speed was 10.64 km/h.
That route uses a scripted rider. Higher speeds were tested on fixtures.
Hardware mouse feel, rider confidence and OEM calibration remain unverified.

[Receipt](../data/receipts/motorcycle-dynamics-02.json) and local evidence
under `output/motorcycle-dynamics-02/{attempt-06,ride-06}`. To repeat the
fixtures with the local 01 archive, supply a fresh directory.

```bash
python -B -m tools.physics.road_response output/motorcycle-dynamics-02/repeat-01
```
