# Damage 01 • ZT125-U on Viale delle Mura

Experimental, opt-in, **qualification incomplete**. Physics build 8376190, acceptance plan [frozen at a070cab](gates.md). The branch extends Damage 00 (129e366), Reconstruction 02 (5e41348), Physics 03 (336ba25) and Cycle 08 (b2c721b). All four comparisons remain available. No production promotion.

## Owner commands

The existing owner worktree is built. From a new checkout use CMake 3.20+, Ninja, C++20, Python with NumPy and Godot 4.4.1. The commands use the owner's cached dependencies. Omit both FETCHCONTENT overrides for a network build. Keep the existing Cycle 08 owner-review package alongside this checkout. Its generated world and the toolchain are external to Git. The launcher checks the package manifest. The test digest is recorded in [summary.json](results/summary.json).

```bash
cd ~/BergamoRide/damage01
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DBR_GODOT=ON \
  -DFETCHCONTENT_SOURCE_DIR_JOLT="$(realpath ../repo/build-zone/_deps/jolt-src)" \
  -DFETCHCONTENT_SOURCE_DIR_GODOTCPP="$(realpath ../repo/build-zone/_deps/godotcpp-src)"
cmake --build build -j4
ctest --test-dir build --output-on-failure
../toolchain/Godot_v4.4.1-stable_linux.x86_64 --headless --path game --editor --quit
python -B -m tools.damage01.run ride damage
```

Use P to toggle play, Y to start, E to select first, V to engage progressively and Shift+W for fine throttle. W accelerates, A/D steer, S/X brake front/rear, Space pulls the clutch, C disengages, Q/E shift, Tab changes view, right drag looks around and R resets. Substitute elastic or physics03 for comparison. Replay uses recorded poses in the same viewer. Choose turn, glance or hard.

```bash
python -B -m tools.damage01.run replay damage --recording tools/damage01/results/hard.brpose
python -B -m tools.damage01.run smoke damage
run=$(mktemp -d output/d01-XXXXXX)
for profile in physics03 elastic damage refine-damage
do
  python -B -m tools.damage01.run test "$profile" --out "$run/$profile" || break
done
python -B -m tools.damage01.compare "$run" > "$run/summary.json"
```

The comparator exits 1 on the two known failures below. To check the saved data independently, use a fresh directory. On the graphics desktop run the last command separately for frame measurements, screenshots and GPU sampling.

```bash
(cd tools/damage01/results && sha256sum -c SHA256SUMS)
proof=$(mktemp -d output/proof-XXXXXX)
tar -xzf tools/damage01/results/traces.tar.gz -C "$proof"
python -B -m tools.damage01.compare "$proof" > "$proof/summary.json"
cmp "$proof/summary.json" tools/damage01/results/summary.json
__NV_PRIME_RENDER_OFFLOAD=1 __VK_LAYER_NV_optimus=NVIDIA_only python -B -m tools.damage01.run render damage --out "$proof/graphics"
```

[Before impact](results/40.png) and [during failure](results/84.png) are CPU Cycles inspection renders of Godot replay transforms. They show rigid groups against selected street meshes with separate lighting, omitting rider and runtime skinning. Expect clipping at the wall. The authoritative recording is [hard.brpose](results/hard.brpose), 120 samples and ten final islands. To reproduce the plates from the project root use the owner's system Blender.

```bash
plates=$(mktemp -d output/plates-XXXXXX)
python -B -m tools.damage01.run replay damage --recording tools/damage01/results/hard.brpose --headless --out "$plates/poses"
PATH=/usr/bin:/bin blender -b --factory-startup -noaudio -t 6 --python-exit-code 1 --python tools/damage01/plate.py -- "$plates/poses"
```

## Evidence and component inventory

[Italian manual record](../../profiles/bikes/zontes-zt125-u-2024-italian-manual.json), p.44, documents running/dry masses 150/140 kg, 1.355 m wheelbase and 110/70 and 130/70 tyres on 17 inch wheels. Applying 250 kPa to both tyres is a modelling choice. [Zontes U/U1 family service drawings](https://www.sharpon.com/Tayoimg/TsEip/TsEipAnnex/tsAnnex/AnnZT20221230114533437.pdf#page=70) inform the shaft, bearing races, sleeves, brake disc and ABS interfaces and paired legs with two clamps (Fig. 25). Family drawings cannot establish Italian model-year metallurgy or dimensions. [Reconstruction 02](../../assets/moto02/README.md) provides measured asset pivots and visual proportions. The editable source and original GLB are unchanged.

All entries below are **estimated** equivalent rigid stations constrained by the aggregate mass and wheel geometry. No individual station was weighed. SI coordinates from rear contact, X left (all zero), Y up, Z forward. The wheel centres include 10 mm spawn clearance. Diagonal inertias are kg m². [Native inventory](../../native/structure01.hpp) also specifies half extents, anchors and axes.

|Station and grouped parts|kg|Y, Z (m)|Ixx, Iyy, Izz|
|---|---:|---|---|
|Frame, services 28 + lower rider 39|67|.800, .6775|6, 5, 3|
|Engine and gearbox|34|.466, .740|.93, .81, .72|
|Fuel, tank and covers|18|.780, .915|.45, .48, .33|
|Subframe, seat and tail|9|.832, .202|.56, .54, .11|
|Steering head|6|.760, 1.100|.11, .09, .08|
|Stem and clamps|5|.807, 1.150|.105, .085, .097|
|Bars and controls|3|.994, 1.040|.045, .16, .16|
|Upper fork pair|4|.665, 1.180|.126, .067, .126|
|Front wheel, axle and brake|10|.3029, 1.355|.429, .225, .225|
|Pivot bracket|6|.389, .571|.105, .122, .118|
|Swingarm|10|.355, .310|.31, .42, .156|
|Rear wheel, axle, brake and final drive|12|.3169, 0|.565, .30, .30|
|Lower sliders|3|.437, 1.296|.09, .055, .09|
|Shock and upper eye|2|.664, .490|.026, .032, .029|
|Hinged torso|36|1.126, .630|1.72, .81, 1.59|

Total 225 kg, nominal centre (0, .7160, .6962) m. Twenty corotational short beam connections group real load paths. At X ±90 mm the frame joins head and pivot by rails, tail and engine by bolts, and the engine also bolts to the pivot. Tube links join clamps to fork. Equivalent high-stiffness links join sliders and swingarm to their respective axles. Their weld class describes restraint, without implying welded axles. Two bracket links at ±34 mm hold the shock eye. Single softer mounts hold tank and bars. All section values are engineering assumptions. In order, the columns give axial/shear kN/m, bending/torsion kN m/rad, viscous time ms, translation/angle yield mm/mrad and cumulative rupture mm.

|Class|K|Rotational K|Loss|Yield|Rupture|
|---|---|---|---:|---|---:|
|Rail|650/390|48/32|.22|18/63|38|
|Weld|820/530|62/41|.21|14/54|23|
|Bolt|480/330|23/16|.25|12/56|15|
|Tube|570/320|30/18|.21|14/52|47|
|Trim|190/125|7.8/5.2|.32|11/69|28|

## Coupling and reuse

Follow [Damage 00](../damage00/README.md). Jolt owns each station's pose, velocity, mass and inertia. Native velocity Verlet applies half kicks around the common Jolt drift and constraint solve. The split with damping, contacts and motors does not guarantee second-order global accuracy. Material anchor separation and relative rotation log resolve in the joint's rotating midpoint frame. Opposed forces act at one spatial midpoint with each COM lever arm, plus opposed couples. Damping uses velocities at that same point. Once per drift, the damage mode projects combined normalized translation and rotation to yield and updates permanent rest offsets. Accumulated equivalent plastic increments release the connection. This history measures material travel, not visible shortening. Elastic mode skips the history update.

At each substep sum active endpoint contributions 2[Kmax(1/m + r²/Imin) + Krot,max/Imin] per body. Include a supported tyre tangent allowance of 360 kN/m with .1 m² lever term. With largest sum w and largest loss-weighted beam sum c, cap dt at .96/√w and 1.25/c. Also limit swept travel using linear plus angular surface speed to 12 mm, 3 mm during progressive failure. Repartition the remaining 240 Hz tick and recompute after motion and cuts. Refinement halves the limit. Divergence and excess work are errors. These are local estimates. Implicit Jolt contacts and changing impact normals still require convergence testing.

[Build adapter](ports.cmake) checks source hashes and specializes three Jolt translation units in the build tree. Reuse Jolt warm starts, Jacobians, island handling and constraint iterations with each wheel port on its actual moving carrier. Use Jolt 0373ec0dd762e4bc2f6acdb08371ee84fa23c6db ([MIT notice](Jolt-LICENSE)) and godot-cpp e4b7c25e721ce3435a029087e3917a30aa73f06b (MIT). Project code is GPL-3.0-only. [Physics 03](../../docs/motorcycle-dynamics-03.md) retains tyre slip, pressure, thermal and brake logic, engine, clutch and assists, including its Chrono TMeasy lineage (795dff3cc702996b03ac7bac1fa8042d1eb2c81f, BSD-3-Clause). No new third-party assets.

Steering demand drives a limited head hinge. The fork slides and the arm pivots against a moving shock eye with assumed .345 leverage. Joints own suspension springs, dampers and stops. The vehicle port supplies tyre compliance only. Geometry follows the carriers, including after set. Wheel inertia includes locked transport, with relative scalar spin and a carrier angular momentum reaction. The rider hip moves physically. An external bounded balance assist replaces the previous single-body balance correction, so assisted riding is an open momentum system.

Jolt linear casts handle coarse hulls and rigid obstacles. Adjacent and overlapping design pairs are filtered. Attached tyre casts own road response. On rupture rebuild connectivity and exclusions, retaining station velocities. A disconnected wheel relinquishes its tyre port and transfers spin to a free cylinder with ground contact. Drive and brake paths depend on connection state. The [viewer binding](../../game/structure_visual.gd) follows station deltas, rotor spin and shock travel, skins three frame meshes and hides disconnected chain geometry. No second damage simulation runs in Godot.

## Qualification record

Eleven native tests passed. [Smoke](results/smoke.log) drove to 2.142 m/s before braking to .139 m/s, including keyboard, camera and reset checks. [Road tests](../../game/qualify_damage01.gd) instantiate the existing playable scene and reset it between trials, checking cleared history and one island. Four profiles × 13 trials use identical commands, initial speeds and road. These scripted comparisons coast in neutral. The powered smoke is separate. The pulse traversed a mapped grade with 1.105 m rise. Dedicated rough-road durability remains open.

|Trial|Peak bank ° Physics 03 / damage|End m/s Physics 03 / damage|Both tyres, damage|
|---|---|---|---|
|5 s parked|.482 / .309|.019 / .003|99.5%|
|2.4 m/s turn|1.788 / 3.254|.549 / .549|98.75%|
|8 m/s turn|7.713 / 7.721|6.433 / 6.437|98.75%|
|14 m/s pulse|8.039 / 7.578|12.558 / 12.575|98.33%|
|14 m/s stop|1.628 / .941|.001 / <.001|98.44%|

All five passed, including half-step damage. Physics 03 support was 100%. Elastic and damage traces match exactly except timings on these five. From brake onset to below .3 m/s the stop took 15.030 m baseline, 15.065 m candidate and 15.068 m refined. Early prototypes required correcting chassis-relative wheel velocity, limiting the balance assist, distributing the shock bracket load across two links and raising the free rotor speed cap after clipping caused a 10.325 N m s release error.

* **Failed** the preselected 2.5 m/s wall recovery test at both resolutions. Nominal plastic travel was 4.320 mm and end gap 2.867 mm against no set and <2 mm required. Additional 1.8 and 2.1 m/s contacts recovered to 1.380 and 1.387 mm without set. The 1.3 m/s attempt stopped short. These leave the original failure in place.
* At 6 m/s the nominal 16 breaks and eight islands changed to 12 and six on refinement. **Fracture is step-sensitive.** At 16 m/s first yield and rupture occurred on ticks 64 and 66. Both resolutions lost all 20 links, leaving ten islands with different final poses. Nominal substeps ranged from 3 to 39. Wheel handoff residual peaked at 1.17e-5 SI. This local check does not establish total crash energy or momentum closure.
* At 12 m/s glancing contact, set began at tick 477 with no rupture. Both tyres supported 4.98 m cumulative subsequent travel, 5.59 m with steering and braking from 2.38 s. Contact was intermittent. Long powered operation after damage remains unqualified.

On the i7-13620H, headless step calls including bridge overhead averaged 438 µs, p95 575, worst 1042 across normal trials versus 17/22/124 µs baseline. The hard hit reached 818 µs p95 and 1434 µs worst. Whole damage process including loading and recording used 12.14 s wall, 110.6% of one CPU and 855.5 MiB peak RSS versus 6.12 s, 91.9% and 790.4 MiB. Some headless exits reported ObjectDB leaks including baseline. [Graphics launch failed](results/gpu-trial.log) before rendering with unavailable display and NVIDIA driver. Full frame times, GPU load, VRAM and the 16.67 ms target are **unmeasured**.

## Next cycle

Localize fracture events within each step, audit dissipated energy and repeat a resolution sweep before calibration. Measure tube sections, mount compliance and failure loads on physical parts. Split rigid rim/hub groups, bearing and clamp failure paths and paired slider kinematics where data permit. Current hinges persist after beam rupture. Coarse hulls and linear CCD can miss thin rotating features. Add edge contact tests, inspect skin and rider clipping, model chain slack and brake line failure, then repeat powered damaged riding over surveyed uneven pavement and qualify graphics on the laptop. No experimental crash accuracy is claimed.
