# Damage 01B · Structural convergence on Viale delle Mura

**Headless gates passed. Graphical qualification open.** Experimental branch `damage/structure-01b`, based on [Damage 01](../damage01/README.md) at `62f1097f81aa2e86a5a76a19524aea63af3e902a`. Physics and in-game suite at b672823. The later offline replay change mutes the headless audio generator during pose export. No production change or Damage 02.

## Owner commands

The owner's separate worktree is built. For a fresh build use C++20, CMake 3.20+, Ninja, Python with NumPy, Godot 4.4.1 and the existing external Cycle 08 package at `../repo/output/cycle08/owner-review`. The two FetchContent overrides use the owner's cache. Omit both for network retrieval of the same pins.

```bash
cd ~/BergamoRide/damage01b
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DBR_GODOT=ON \
  -DFETCHCONTENT_SOURCE_DIR_JOLT="$(realpath ../repo/build-zone/_deps/jolt-src)" \
  -DFETCHCONTENT_SOURCE_DIR_GODOTCPP="$(realpath ../repo/build-zone/_deps/godotcpp-src)"
cmake --build build -j6
ctest --test-dir build --output-on-failure
../toolchain/Godot_v4.4.1-stable_linux.x86_64 --headless --path game --editor --quit
python -B -m tools.damage01.run ride damage
```

P toggles play, Y starts, E selects first, V engages progressively, Shift+W gives fine throttle, A/D steer, S/X brake, Space pulls clutch, Q/E shift, Tab changes camera and R resets. Substitute `physics03` or `elastic` for comparison. The previous checkout remains at `~/BergamoRide/damage01`.

```bash
cd ~/BergamoRide/damage01b
python -B -m tools.damage01.run replay damage --recording tools/damage01b/results/return.brpose
python -B -m tools.damage01.run replay damage --recording tools/damage01b/results/hard.brpose
mkdir -p output
run=$(mktemp -d output/d01b-XXXXXX)
bash tools/damage01b/qualify.sh "$run/headless"
# Run from the graphical desktop with the NVIDIA driver active
bash tools/damage01b/graphics.sh "$run/desktop"
```

Replays also include `turn` and `medium`. The [actual viewer](../../game/qualify_damage01.gd) uses the normal world, controls, assists, road and reset path. It advances the physics clock explicitly. The headless script runs five profiles, adds a post-separation probe, then the existing keyboard smoke test and both comparators. For a single run use `BR_POWER=1 BR_CASES=up,down,return python -B -m tools.damage01.run test damage --out "$run/subset"`. The [original plan](../damage01/gates.md) and [supplement frozen at d9b09a8](gates.md) apply together. Neither comparator certifies the GPU.

To verify the published evidence without running physics again, use the same Python/NumPy environment for byte comparison. Optional geometry extraction also uses SciPy.

```bash
mkdir -p output
(cd tools/damage01b/results && sha256sum -c SHA256SUMS)
proof=$(mktemp -d output/proof-XXXXXX)
tar -xJf tools/damage01b/results/traces.tar.xz -C "$proof"
python -B -m tools.damage01.compare "$proof" > "$proof/original.json"
python -B -m tools.damage01b.compare "$proof" > "$proof/report.json"
cmp "$proof/original.json" tools/damage01b/results/original.json
cmp "$proof/report.json" tools/damage01b/results/report.json
python -B -m tools.damage01b.measure | cmp - tools/damage01b/results/geometry.txt
```

## Qualification result

|Scope|Result|Evidence|
|---|---|---|
|Native tests, including proportional rupture at 1, 7, 73 and 1000 partitions, reversal and momentum|11/11 pass|[CTest](results/ctest.log)|
|Existing Damage 01 comparator|32/32 pass|[01 gates on 01B](results/original.json), [preserved 01 failures](../damage01/results/summary.json)|
|Supplement including disconnect follow-up|158/158 pass|[Per-run results and per-link differences](results/report.json), [raw 240 Hz data, event tables, smoke and process logs](results/traces.tar.xz)|
|Runtime registration and restart|Pass within sampled scope|Maximum rigid origin error 0.497 mm at 60 Hz. Every profile reset clean. [Four replay readbacks](results/replay.log)|
|1080p Forward+ frame budget, GPU and visual inspection|Unmeasured|[Failed launch](results/graphics.log). Neither display server nor NVIDIA driver was accessible.|

### Impact convergence

Nominal / half / quarter multiply the **local** stability and event limits by 1, 0.5 and 0.25. Values below follow this order. The old branch had two resolutions. Impact speeds identify spawn commands. The tap stopped short of serious loading. Normal and glancing shots use the existing roadside geometry.

|Scenario|01 cuts / islands, nominal then half|01B cuts / islands at all three|Peak accumulated travel, mm|Loss estimate, J|
|---|---|---|---|---|
|Tap, touch, bump|0/1, 0/1|0/1|0 throughout|Nominal 78, 479, 609|
|2.5 m/s|0/1, 0/1|0/1|0 / 0 / 0|839 / 841 / 842|
|6 m/s|16/8, 12/6|7/4|47 / 47 / 47|5712 / 5328 / 5698|
|16 m/s|20/10, 20/10|20/10|47 / 47 / 47|30675 / 30413 / 30087|
|Glance|0/1, 0/1|0/1|17.50 / 17.23 / 18.80|4102 / 4121 / 4045|
|Recovery|0/1, 0/1|0/1|17.50 / 17.23 / 18.80|6059 / 6054 / 6046|

At 6 m/s first yield was 731.76 / 731.91 / 731.99 ms and first fracture 746.12 / 746.26 / 746.34 ms. Links 5 and 13 released the fork, slider and front wheel together. Links 4, 12, 3 and 11 released the engine around 764–768 ms. Link 18 released the tank around 914 ms. All other paths survived. Plastic plus fracture work was 1020 / 1003 / 1016 J. Largest individual travel differences from quarter were 3.14 and 0.63 mm against 4.7 mm allowed. Small secondary sets on the bars or head differed and the half-step chassis fell differently. Peak bank varied from 111° to 155°. This is convergence of the specified failure observables only.

At 16 m/s the axle failed first at 278.21 / 278.23 / 278.24 ms. Last cut occurred at 329.36 / 329.42 / 329.85 ms. Material work was 4264 / 4259 / 4259 J. Every beam failed, leaving the rigid joints intact. Glance and recovery first yielded at 2052.52 / 2051.94 / 2055.24 ms. Their maximum per-link discrepancies of 1.30 and 1.58 mm are close to the 1.88 mm limit. There is no claim of monotone error reduction or validation of a real crash.

### Mechanism and minor-impact investigation

[Exploratory event tables](results/investigation.tar.xz) preserve intermediate runs. These are development diagnostics with varying code, separate from the reproducible final suite. In `audit`, only fork links 5 and 13 yielded at 2.5 m/s. Maximum travel changed from 4.320 to 4.271 mm with refinement. The original final gap was 2.87 mm. A purely temporal explanation is implausible. In `split`, localized section failure with the earlier contacts still gave 12/7, 8/5 and 12/6 at 6 m/s. The rigid wheel envelope drove a short impact directly into the fork, position correction repeated with every partition, and previously overlapping collision envelopes could activate abruptly at separation. Refining the beam solve alone left these mechanisms in place.

The revised facade model resolves tread compliance and friction before metal bottoming. The [Physics 03 tyre law](../../native/contact_tyre.hpp) supplies pressure scaling and radial stiffness. Deflection under load is consistent with the [TU/e motorcycle tyre discussion](https://pure.tue.nl/ws/portalfiles/portal/4366209/626939.pdf#page=16). Extending that law to a wall is an assumption. With compliant contact, revised controls and the old fork port (`clamp`), travel fell to 0.501 / 0.439 / 0.360 mm. With a central equivalent fork port (`mid`) all three recovered. Intermediate `adaptive` changes again affected 6 m/s failure, motivating a common casing and rim geometry across release (`core`, `free`). Final 2.5 m/s peak casing compression was 30.1 mm, peak link gap 9.57 mm, peak yield utilization 0.958 / 0.953 / 0.951 and final gaps 1.418 / 1.423 / 1.421 mm. This passes the **unchanged** criterion narrowly. Construction and tyre assumptions still matter.

The [Italian manual record](../../profiles/bikes/zontes-zt125-u-2024-italian-manual.json) and [Zontes U125 reference](https://zontesmotos.es/modelo/u125-lcd/) support the overall layout and tyre sizes. [Family parts drawing, Fig. 22](https://www.sharpon.com/Tayoimg/TsEip/TsEipAnnex/tsAnnex/AnnZT20221230114533437.pdf#page=78) shows a handlebar clamp and four M8 fasteners. None supplies Italian model-year section stiffness, tube gauge, preload, alloy or crash thresholds.

* [Measured asset slices](results/geometry.txt) put the seal and lower clamp bands around Y 0.535 and 0.765 m. The shear port now lies between them at (±0.09, 0.65, 1.185) m. The previous Y was 0.711. For a uniform span the [standard beam stiffness matrix](https://interactivetextbooks.citg.tudelft.nl/computational-modelling/structural_linear/euler_bernouilli.html) separates transverse displacement minus span times mean end rotation from relative rotation at the midpoint. This motivates the location for uncoupled shear and bending. The actual fork is telescopic and nonuniform. The existing effective constants remain estimates.
* F35 reaches ±416 mm laterally and sweeps aft. Seven capsules replace a short straight box. The 3 kg bar station now uses Y 1.01, Z 0.94 m with original estimated inertia. Link 19 represents the clamp at Y 0.99, Z 0.98 using the existing bolt class in place of trim. Total 225 kg, nominal centre (0, 0.7162, 0.6949) m. The remaining [01 inventory and all class constants](../damage01/README.md) are unchanged. No manufacturer failure data was inferred from the mesh.

## Coupling and accounting

[Native assembly](../../native/structure01.hpp) and [tick loop](../../native/jolt_bike_baseline.hpp) retain one Jolt state for each station. Velocity Verlet half kicks bracket Jolt's constraint solve and drift. Co-rotating section forces act oppositely at a common midpoint including both lever arms. In normalized translation and rotation coordinates, solve the quadratic exit of the trial chord from the unit sphere, including reverse loading. A radial perfect-plastic return adds equivalent travel and traction work once per drift. Stop at remaining rupture travel, interpolate event time on the post-yield fraction, integrate only that prefix of the trapezoidal impulse and remove unused opening impulse as a balanced pair. Release remaining elastic storage once. There is no rollback. Jolt sees topology changes at the next substep boundary. Chord interpolation and force quadrature are approximations under nonproportional loading.

Each partition recomputes active stiffness and damping bounds with inverse station mass, lever arms and minimum inertia, road support and the tangent at rim bottoming. The normalized relative rate limits progress toward yield and rupture. During casing compression, high utilization or progressive failure the sweep limit is half the 1 mm Jolt slop per endpoint. Else it is 12 mm with linear CCD. Pure cylinder spin does not sweep new space. Use 2 mm speculative distance, 16 velocity iterations and position correction fraction `1 − 0.8^(240h)` per substep of h seconds. Exceeding 2048 subdivisions rejects the tick.

The attached tyre port owns ground response. Facades use explicit radial casing force and Coulomb impulse plus a rigid metal stop at 215.9 mm. A freed axle transfers its scalar angular momentum to the wheel and switches to rigid ground contact. Casing geometry stays unchanged. After cuts rebuild connected components from surviving links, hip, head, slider, pivot and shock, reset vehicle warm starts and invalidate contact caches. Previously excluded pairs must first clear their design overlap. Prolonged overlap can delay self-contact. Passive bearings on a released assembly remain operative. Loss of the locating pivot disables drive and support even if the shock connects both sides. Commands require surviving mechanical paths. The extra disconnect probe sends starter, first gear, clutch, steering, throttle and both brakes from 0.5 s after a 16 m/s launch. Every recorded physical field and final event table matched the quiet case. Gear ratio reflects selection. An initial probe violated the clutch-open shift contract and was rejected before advancing (`cut.log` in the investigation archive).

### Energy ledger

The CSV `audit_` fields and final JSON `audit` use SI, with work positive into the system. Linear and angular energies use body COMs and local inertia. Rotors include relative spin and the carrier cross term. Gravity is relative to spawn. The reported residual is

```text
linear + angular + rotors + gravity + elastic - initial
- (engine + clutch + drive + brake + rolling + aero + steering + hip
   + balance + feet + rigid + road + suspension + wall)
+ loss + plastic + fracture
```

* Engine is net crank work including starter and generator. Clutch input and drive output are opposite signed ports, so their sum includes slip. Brake work uses the remaining rotor impulse during caliper actuation after rolling, road and drive impulses. Steering and hip use motor impulse times mean relative rate. Balance, feet and drag are external. Uphill net engine work was +37.86 kJ, clutch input −36.52, wheel drive +33.58 and brakes −16.14. Balance added 9.8 J, feet 15.1 J. End residual was +16.7 J.
* Rigid contacts use converged normal and friction impulses times mean point velocities. Road work includes tyre spin. Suspension and wall are signed net work including reversible motion. Wall storage, wall dissipation and suspension damper estimates remain diagnostics to avoid double counting. The convergence loss estimate sums beam damping, plastic work, released fracture energy, wall loss and suspension damping, less signed rigid, road, brake, rolling and combined clutch/drive work. Net contact work can include storage and solver effects. This estimate cannot identify pure heat. Fracture energy represents removed storage, without a measured toughness law.
* At every topology mutation compare total momentum before and after at the same instant about the pre-release frame COM, including rotor spin. Worst jumps were zero linear and 1.011e-5 N m s angular. This checks handoff only. Ground, gravity, drag and assists exchange momentum throughout the ride.
* At 6 m/s the nominal residual was +145 J. The projection and rotor transport diagnostics were +66 and +104 J. At 16 m/s residuals worsened from −671 through −824 to −1172 J despite stable break paths. The quarter-step allowance was 1589 J and peak error 1188 J. Hinge point-constraint work changed from −548 to −964 J, hinge limits from −45 to −59 J and transport stayed near −100 J. These correlate with much of the deficit. The point estimate uses a common anchor and omits the slider and rotational alignment impulses. These diagnostics overlap and remain outside the ledger. **Energy convergence is unresolved**, even though final residuals met the frozen bounds. No residual is reassigned to damping.

The [build adapter](../damage01/ports.cmake) additionally checks the SHA-256 of Jolt's ContactConstraintManager.cpp before adding the [impulse observer](../../native/contact_work.hpp) in the build tree. Structural body user data is reserved for its per-body meter. Pinned Jolt 0373ec0dd762e4bc2f6acdb08371ee84fa23c6db ([MIT](../damage01/Jolt-LICENSE)), godot-cpp e4b7c25e721ce3435a029087e3917a30aa73f06b (MIT), and [Physics 03](../../docs/motorcycle-dynamics-03.md) tyre and powertrain lineage are unchanged. No external assets or new solver library. Project code remains GPL-3.0-only.

## Sustained riding and performance

Both powered runs start stationary, use the starter and first gear, unload the clutch for second at 5.4 s, steer at low and higher speeds and brake at 10.3 s. Commands match Physics 03 tick by tick. Values are Physics 03 / nominal 01B.

|12 s run|Distance m|Chassis rise m|Driven s|Peak m/s|End m/s|Peak bank °|Dual support %|
|---|---|---|---|---|---|---|---|
|Up|87.67 / 88.11|3.10 / 3.02|8.63 / 8.52|13.85 / 13.88|5.70 / 5.79|4.44 / 4.36|99.93 / 99.79|
|Down|109.63 / 109.76|−4.07 / −4.26|8.63 / 8.49|16.36 / 16.35|9.70 / 9.25|4.41 / 4.26|98.85 / 99.79|

No yielding or separation. Maximum trial ratios were 0.24 and 0.39. Mean uphill front/rear load shifted from 897/1276 N to 1687/524 N under braking. Downhill it shifted from 1000/1108 to 1695/524 N. Front/rear suspension ranges were 67/29 and 68/33 mm. Rear movement is smaller than Physics 03's 65 and 75 mm with the articulated shock and pivot. Its leverage needs physical measurement. The speed and bank gates allow this difference. Steering pulses exercise modest bank angles, with no limit-cornering claim.

The glancing impact in `return` yielded the bar clamp and tank mount after 2.05 s. No reset. Clamp rest rotation magnitude was 0.00266 rad, persistent mean grip bias −0.124°. The steering motor aims the actual grip line. Against the identical elastic control the final five seconds averaged +0.068° steering and −0.063° bank difference, ending 1.36 m apart. Driven dual support held for all 1200 samples over 38.74 m, ending at 8.54 m/s. Mean steering changes at half and quarter were +0.084° and +0.030° relative to the nominal elastic run. Early wheel lift, grade, contact history and differing paths confound attribution of the entire offset. Physics 03 ended at 0.11 m/s with only 0.56 s driven on this impact route. It has different impact geometry and supplies a baseline only.

[Collision mesh sampling](results/surface.json) measures vertical deviation from a 1 m chord every 0.1 m under the recorded chassis path. Reproduce with `python -B -m tools.damage01b.surface "$proof"`. Up/down peaks were only 3.34/3.55 mm. The return crossed an 89.5 mm deviation at 30 m, before the powered window. Whole-run dual support was 95.42%. This is uneven mapped ground, with uncertain real-world elevations. The centre trace is a proxy for wheel tracks.

On Arch Linux i7-13620H the headless nominal process used 120.2% of one core and 935 MiB peak RSS. The table measures the 240 Hz native call including bridge overhead in microseconds.

|Case|Mean|p95|Worst|Maximum subdivisions|
|---|---:|---:|---:|---:|
|Up|533|738|1390|15|
|Down|529|639|1287|15|
|Damaged return|691|1772|5139|119|
|6 m/s|1085|2254|3116|74|
|16 m/s|523|658|10305|211|

Four consecutive aligned native calls reached 38.21 ms in the hard impact. This is a material hitch risk. Complete frame timings remain unmeasured. The desktop script checks RTX 4050, 1920×1080 and Forward+, warms 60 frames per case and measures four ticks per frame through post-draw with VSync off. Commands are held for each batch. Use the 240 Hz headless runs for exact command comparisons. See `frames.json`, `timing/*-frames.csv`, `timing/process.json`, device-wide `timing/gpu.csv` and the separate `images/*.png`. Inspect the handlebar switches, pivot webs, chain disappearance, shock ends, wheel pivots, frame skins and wall clipping. The visual binding returns severed frame influences to the frame, so severed tube ends lack fracture surfaces. Grouped cables may still cross parts. Headless registration cannot resolve these image questions.

**Next work within 01B** should measure the desktop run, isolate hinge and slider work through contact transitions, profile bursts during active separation and verify clamp, fork and shock assumptions against physical measurements. Keep production and mechanical internals on hold.
