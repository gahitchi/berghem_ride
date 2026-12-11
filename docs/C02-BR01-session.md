# C02 — BR-01 integrated free-ride session

First vertical-slice integration batch. The previous native road candidate and existing regional DBGT/municipal route compilers are reused, not replaced. This is a local development candidate, not an admitted map or a claim that the route is continuously rideable.

- Prepare a fresh session with one Python entrypoint; cached municipal named geometry, topology and pinned DBGT must already exist. Existing compilers validate source identity and preserve geometry. Compile bounded 200 m preview, road-only riding bundle, optional source-derived building/wall/retaining overlays. Terrain is explicit opt-in numeric registration hypothesis only. Source bytes remain local.
- Each stage receives its own log. Failed required road stages block preparation; failed optional overlays produce an explicit gap status and require opt-in for launch. Existing outputs never overwritten.
- Launch with pinned Godot 4.4.1, candidate powertrain, optional lean assist/progressive clutch, zero-speed default and explicit optional brake assets. Native extension must be built separately from current source; executable version is checked but native binary freshness is not yet attested. Launch exit code is not gameplay qualification.
- Route guide derives from exact projected named Viale delle Mura source path from rear-wheel spawn chainage to end of selected window. No hand-drawn roads, synthetic infill, route smoothing or invented turn instructions. Each segment stores actual length covered by road polygon union; amber means some XY support is missing. North-up mini-map and nearest projected chainage/offset update from native chassis pose. This is not travelled distance, a safe navigation route, a verified continuous lane or a survey. F5 toggles guide. Older road manifests without guide still load. Synthetic comparison unchanged.
- Open-source reuse: pinned Shapely 2.1.2/GEOS intersection and existing Godot 4.4.1 CanvasItem drawing APIs; no mapping SDK, network runtime or new dependency. See https://shapely.readthedocs.io/en/2.1.2/reference/shapely.intersection.html and https://docs.godotengine.org/en/4.4/classes/class_canvasitem.html.

Future milestone invocation from repo, with existing geo Python environment:
```sh
python3 tools/br01_session.py prepare output/br01-session-01
# Optional terrain: add --terrain only with existing pinned mosaic and receipt.
# If native library is missing/stale, rebuild current source using existing CMake setup.
python3 tools/br01_session.py launch output/br01-session-01
```
Source acquisition when missing follows .github/workflows/c02-br01.yml; no automatic download or package installation in the new runner. A prepared_with_overlay_gaps session can launch only with --allow-overlay-gaps. Preview logs, source manifests, stage receipt and launch receipt retained under session directory. This batch is unexecuted in Godot and on actual source data; unit test added for route coverage and budget. No owner test request until integrated riding milestone. Remaining: real route connectivity, stationary balance, terrain registration, collision for structures, final model integration, sound, session/menu polish, extended Città Alta coverage and Arch performance.

Pedestrian circulation overlay is now prepared before terrain, with source overlap rejection and exact mask linkage; see [pedestrian overlay](C02-BR01-pedestrian-overlay.md).

Roadside source points and optional visual proxies are generated before terrain; see [roadside inventory](C02-BR01-roadside.md).

For a no-native-build overhead map and Blender GLB export, see [local map inspection](C02-BR01-map-inspection.md).

## Road and terrain registration diagnostic

Session preparation now records `route-surface.json` and binds its SHA-256 to the session receipt. The diagnostic intersects every original named route segment with the actual serialized road triangles, accounts for all supported, missing and ambiguous-height intervals, and reports piecewise grades and height jumps at shared boundaries (1 mm numerical comparison tolerance, not a motorcycle acceptance limit). A continuous centreline does not establish lane width, usable collision support, or rideability. A report with gaps is still a successfully generated diagnostic; it does not certify the route.

When terrain is requested, the diagnostic additionally compares road elevations with the pinned native-grid mosaic at intervals no greater than one nominal metre, using the canonical NE-SW triangle interpolation and requiring all four source samples. Missing/ambiguous road elevations, outside-grid samples and nodata are reported separately. Residuals are numeric comparisons only; CRS, datum and units remain unverified. No offset fitting, resampling, terrain collision or geometry editing. Regional-only patches have no municipal route guide: the diagnostic explicitly covers only the existing 10 m spawn corridor (2 m behind and 8 m ahead), never a fabricated named route.

The existing BR-01 road workflow runs synthetic gap, height-step, slope, ambiguous-surface and terrain interpolation fixtures, then generates a real-route diagnostic when the source preview succeeds. Mosaic comparison is available in local preparation; CI terrain-data acquisition is not wired into this workflow. Neither successful diagnostic execution nor a clean centreline is gameplay qualification.

### Planar width and independent regional qualification

The route diagnostic now tests centered strips of total width 0.70, 1.50 and 3.00 m against the union of serialized road triangles. These are engineering probe widths, not surveyed lanes or accepted motorcycle clearances. Reports include missing area, coverage fraction, full coverage and failed narrow-strip segments. Flat ends and polygonal round joins are explicit; the tests do not imply continuous 3D wheel support.

The BR-01 workflow acquires the pinned regional DBGT even if municipal acquisition fails, and runs an independent regional spawn qualification when the DBGT is available. Named-route qualification still requires municipal geometry; its failure remains visible. C01 geography now installs the same pinned Shapely dependency as C02, rather than silently skipping or failing imports. No new runtime or source-data dependency was introduced.

## Native motorcycle motion diagnostics

The existing `br_jolt_bike_runner` now accepts an explicit `--road-spawn=X,Z,DX,DZ` (v1 road mesh and candidate Zontes powertrain) and `--every-tick`. Its default synthetic comparison remains unchanged. The road bundle identity is checked by the Python driver before native execution.

```sh
python3 -m geo.br01_native_motion output/regional-ride build-road/br_jolt_bike_runner --output receipts/regional-motion
```

Three independent 480-tick runs at 240 Hz: stationary with both brakes at 35% and lean assist, neutral coasting at 2 m/s with assist, and the same coast without assist. The native chassis and wheel states are captured at every tick, with no repositioning, scripted path tracking or fallback collision. Metrics after 60 settling ticks include contact fractions, longest contact loss, chassis attitude, forward/lateral displacement, and geometrically correlated source-part transitions (not native subshape identification). Experimental gates are explicit: at least 90% contact per wheel, chassis within approximately 30 degrees of upright, at most 0.5 m lateral deviation, and stationary displacement <=0.5 m or coasting progress >=1 m. These are engineering probe thresholds, not calibrated acceptance limits.

CI checks the execution/trace contract and retains the JSONL traces and report; physical gate failures remain explicitly visible in the report without discarding evidence. Regional DBGT compilation is independent of municipal acquisition. This does not yet test a powered start, curved route following, every seam, pedestrian/facade collision, terrain collision or user-visible gameplay.

### Powered cycle and outage-independent fixture

A fourth native scenario uses 1440 ticks (6 seconds) of explicit controls: 2 s neutral starter with brakes and requested feet, 0.5 s first gear with clutch disengaged, 1 s clutch engagement ramp, 1.5 s drive and 1 s braking with clutch disengaged. Throttle is 35% during clutch ramp/drive; final brake requests are 50% front and 35% rear. The trace reports actual ignition firing, starter activity/interlock and battery voltage. Additional diagnostic gates require observed starter activity, ignition firing in the neutral phase, at least 1 m of forward movement during the powered phase, speed >=1 m/s before braking and a speed reduction of at least 25%. No torque injection, forced ignition, velocity resets, or route following.

CI now builds and runs the same native road-candidate path on a separate deterministic two-part flat engineering mesh, even when both geographical services fail. Fixture receipts explicitly identify synthetic provenance, not DBGT. Source-dependent scenarios remain separately gated and cannot claim real-road qualification from fixture success. The existing pinned acquisition also supports `--pinned --known-package`, which uses the previously observed official Bergamo package selector rather than requiring a live regional index query; the original unique-member checksum and size verification remains mandatory. This does not certify fresh index metadata or redistribute any geographic source archive.

The powered thresholds and timing are provisional test inputs, not a calibrated rider or OEM control procedure. CI records motion outcomes separately from successful execution. Real-road tests may leave the short initial support corridor; route tracking and native seam identity are not yet qualified.

### Bounded route-following driver

The native runner accepts a bounded text path via `--track-path=FILE` with the assisted powered cycle. The driver uses the native chassis pose, heading and horizontal speed, a local chainage search and a 2–5 m look-ahead. Heading feedback is clamped to 35% steering command. Route completion proximity (1.5 m), excessive path deviation (1.5 m) or heading error (>1.2 rad) latches a brake/declutch command for the remainder of the run. No direct state correction, automatic balance replacement, or calibrated countersteering model. Steering sign is covered by a dependency-free C++ contract test; actual native response remains subject to motion qualification.

The fifth scenario uses a gently curved path on the synthetic engineering fixture, and a straight 8 m path from the existing regional spawn on real source geometry. Both must have a fully covered 0.70 m centered planar strip before execution; no implied route beyond the initial corridor. Independent Python analysis records projected progress and maximum cross-track error. It checks the trace and stop latch, and exposes physical motion gate failures separately. The source path file is hashed and retained. The corrected native runner includes road scope and ignition data at every emitted tick, not only the initial snapshot.

Synthetic native qualification now runs as a separate parallel CI job, not after geographical downloads. Regional qualification still requires the pinned DBGT; municipal named-route qualification still requires the municipal source. No full named-route autopilot, sustained ride, or production admission is claimed.

### Native contact identity and extended tracking

Wheel snapshots now recover the actual contact body and canonical triangle index from the pinned Jolt Wheel contact subshape and MeshShape triangle user data APIs. The diagnostic validates each post-settling road contact index against the serialized road mesh and reports consecutive source-part transitions separately from the prior XY/height correlation. Observed transitions establish reported native identity changes, not physical continuity across all road seams; no transition is claimed if none was observed. Pedestrian contacts use a separate surface identifier.

The tracked powered scenario now runs 2400 ticks (10 s), with the original 1440-tick open-loop scenario retained as a comparison. The first 840 ticks retain ignition, first gear and clutch ramp; the last 240 ticks brake. The engineering path starts bending earlier; real-road tracking still uses the verified 8 m initial corridor and the existing stop latch. These changes do not imply sustained cornering or route completion until the new run executes.

Prior CI evidence: run 48786293772 executed all four native scenarios on both synthetic and regional meshes but incorrectly labelled post-initial road snapshots as synthetic, so the trace contract failed. Direct inspection of the retained regional traces shows 4.876 m assisted coasting with continuous two-wheel contact; the powered cycle moved 2.980 m and slowed from 1.399 to 0.034 m/s. Corrected synthetic run 48786892083 passed all five experimental gates/scenarios; the powered scenario first fired at tick 290 and the short tracked scenario reported 0.024 m maximum route offset. These are bounded observations, not production admission. The extended motion/identity results are pending.

### Endpoint-aware motion scoring and environmental collision

Run 48787526687 passed both native motion execution contracts. The 2400-tick synthetic tracked scenario passed its gates (7.595 m forward displacement, 0.1055 m maximum offset, four native source-part transitions). Regional tracking moved 6.227 m, with 0.0032 m maximum offset and 100% post-settling contact on both wheels, but latched a stop at tick 1697 near the end of the 8 m path. The earlier score compared speed at the scheduled brake tick 2160, by which point the motorcycle had already stopped. The new score compares speed at the actual brake onset, checks the stop against the independent pre-brake pose and commanded controls, and requires final speed <=0.2 m/s for an early endpoint stop. A premature guard abort remains a failed gate. The revised scoring is not yet qualified by new CI.

The native diagnostic runner now accepts explicitly supplied same-frame v2 pedestrian support and facade collision meshes. These are attached at tick zero using the existing gameplay native APIs. `geo.br01_native_environment` executes an unobstructed control, an otherwise identical coasting run into a synthetic vertical barrier, and a coplanar road-to-support fixture. The gates check actual chassis displacement reduction and native wheel contact identity transitions to the support body. The barrier is an engineering fixture only; a center-motion limit is not a full penetration test.

Regional qualification reuses the existing AC_PED and UN_VOL compilers with 5 m and 10 m buffers respectively, including accepted/rejected accounting, then verifies road, source, visual and payload identities before attempting combined native loading and coasting. A successful load/run alone does not establish collision response against each real structure. Compiler rejection, absent geometry and runtime failure remain visible. No terrain fusion, new collision geometry inference, collision streaming, source redistribution or production admission. CI retains separate synthetic and regional receipts.

### Targeted native traversal of surveyed road seams

Run 48792925359's synthetic motion and environmental collision jobs passed. The unobstructed control travelled 3.709 m; the barrier limited maximum forward displacement to 1.442 m. Separate native road/support bodies retained full post-settling wheel contact and both wheels crossed the support boundary. Regional environment results remain pending.

The new `geo.br01_native_seams` driver validates the road payload and bound seam audit, selects up to eight distinct source-part pairs from the actual surveyed seam segments, and searches bounded perpendicular/oblique approaches. Both spawn wheels must begin on the same source part, the 10 m centered corridor must be covered by the serialized road surface, the centerline must have no detected material height jump or unsupported interval beyond numerical tolerance, and grade must be <=0.25. It then coasts each independent native motorcycle instance at 2 m/s for 480 ticks without scripted position changes. A target seam passes only if both wheels exhibit the expected consecutive native triangle source-key transition and the existing motion gates pass. Candidate absence or execution failure is reported; physical gate failures are retained explicitly. Regression fixtures reject a serialized gap even when supplied source evidence claims a shared boundary.

This extends qualification beyond the single previously selected spawn, not beyond the already compiled regional road area. The choice of up to eight seams, approach directions, grades and test speed is provisional engineering scope. No whole-network, legal-access, physical continuity across untested edges, or gameplay claim.

### Source-derived navigation and longer native riding

Run 48793674225 selected eight distinct real road connections from 139 eligible seam segments, with 12 approach checks. All native cases executed, and seven passed the combined motion and both-wheel crossing gates. Run 48792925359's corrected regional motion passed all five scenarios, with tracked braking at tick 1696 from 1.8734 m/s. Regional environment compilation accepted 47 of 90 selected pedestrian features and 27 support parts (607 triangles). The building stage exceeded the original rectangular-query feature budget before combined environment execution.

The structure compiler now requests the actual buffered road shape through OGR and independently checks Shapely intersections. The selected-feature cap remains 2048; a separate bounded 32768-feature scan cap accounts for provider envelope false positives. A selection limit breach remains an explicit failure, not a truncated accepted overlay. The fixed query has not yet been executed against the pinned source.

The new `geo.br01_navigation` planner uses an eroded road union (0.35 m half-width), constrained triangulation of the spawn-connected domain, shared-edge portals, shortest-path search and bounded visibility simplification. It preserves the initial 3 m spawn heading. Selected 20–100 m paths are checked again against the original serialized road footprint, the existing interval elevation audit, provisional 0.25 grade and 60-degree heading-change limits. Candidate ranking prefers more source parts, then proximity to 50 m length. No source road vertices or collision geometry are modified. A diagnostic path is not a surveyed centerline, lane or legal route.

With `--executable`, the planner drives its selected route using the existing native assisted powered cycle for 7200 ticks (30 s), recording the full trace and independent path deviation, progress, braking and native source-part transitions. It requires at least 10 m of chainage and a native crossing when the planned route includes multiple parts, in addition to the prior motion gates. The 1.5 m endpoint guard is not treated as full route completion. Fixture tests cover connected/disconnected road areas, a too-narrow connection and navigation around a hole. All new planner/native results await CI; no expansion of the compiled geographic window or production admission is claimed.

### Heading-aware navigation recovery and integrated regional environment

Run 48795348695 successfully compiled 422 building features out of 433 selected; 328 facade parts (11,486 triangles) passed the overlap filters. Pedestrian support contained 607 triangles across 27 accepted parts. The combined native road/support/facade load and coasting run executed with 100% post-settling contact on both wheels, covering 4.876 m. No contact with either overlay was observed during that particular run; collision response is qualified only by the separate synthetic fixtures.

The original regional navigation search reached all 15,311 navigation faces in the 44,303.56 m² clearance-connected domain, but accepted none of its 24 graph-distance-ranked targets (20 length/self-intersection, four sharp heading change). The planner now additionally searches actual 3 m forward segments from the known spawn heading, with a bounded 24-state beam, discrete heading adjustments no greater than 45 degrees per step, endpoint diversity and a maximum of 4096 checks. The original triangulation search remains a fallback. Both searches use identical final clearance, elevation, grade, length and turning gates, plus a 16 m minimum net endpoint separation so a loop within a small patch does not masquerade as an extended route. Tracked powered progress is scored by path chainage at braking onset rather than displacement projected onto the initial heading; straight uncontrolled scenarios remain unchanged. An added curved-corridor regression exercises the heading-aware search. New regional route and native results remain pending. No new source geometry, expanded geographical window, or production admission is claimed.

### Regional navigation HUD integration

The heading-aware search regression suite in run 48797569202's synthetic native-fixture job passed. The regional data job had not completed at the time of this change.

The planner now emits a separate `guide.json` bound to the road payload SHA-256 and exact local frame. It reuses the established guide segment contract but uses the explicit `regional_diagnostic_path` kind, never a municipal street name. Local session preparation supports the opt-in `--regional --navigation` combination; the requested navigation stage is required, so lack of an accepted route blocks that requested configuration. The launcher checks the guide digest and source identities, then passes the digest to the Godot viewer. The viewer independently verifies bytes, kind, road identity and frame before configuring the existing route HUD. The original surveyed road manifest is unchanged. The HUD shows projection, chainage, offset, heading and planar coverage; this is not autopilot, verified legal navigation or a physically qualified route. F5 retains its existing visibility behavior.

Regional local preparation now uses the same 5 m pedestrian and 10 m structure buffers as the successful combined native environment run; named-road preparation retains its earlier buffer defaults. Existing optional-overlay failure handling and explicit `--allow-overlay-gaps` behavior are unchanged. The new guide generation regression checks source identity and unsupported path rejection. The Godot headless guide contract tests regional and municipal formats, projection and three negative cases; actual game-scene execution with the regional data has not yet been verified.

Example local preparation, when physical testing resumes:
```sh
python3 tools/br01_session.py prepare output/br01-regional-nav --regional --navigation --pedestrian-support --facade-collision
python3 tools/br01_session.py launch output/br01-regional-nav --allow-overlay-gaps
```
Only use the second command if the preparation receipt is prepared or prepared_with_overlay_gaps; inspect any overlay gaps first. No new terrain collision, source redistribution, or production admission.

### Sustained native riding and regional terrain residuals

Run 48797569202 generated nine geometrically accepted routes. The selected 51 m route on source part 22 was exercised for 7200 native ticks; both wheels maintained full post-settling contact and the endpoint guard latched at tick 4057. The 2.542 m maximum route offset failed the existing 0.5 m gate. The retained trace shows speed exceeding 6 m/s before the endpoint, offset above 0.5 m in the first turn and overshoot during braking. The long tracked profile now applies bounded throttle, brake and clutch speed feedback after the clutch ramp, with provisional target speeds 1.5–2.4 m/s depending on steering demand and remaining route. Short profiles and player controls are unchanged. The new long-run receipt validates target telemetry and adds an independently measured 3 m/s peak-speed gate. All previous path/contact/stability gates remain. New dynamic results await CI; this is not a calibrated rider or production handling model.

The terrain residual tool now supports the authenticated regional ride bundle directly. It validates original part identities and serialized source ranges, compares distinct original survey vertices and canonical triangle centroids under the existing EPSG 7791, 32632 and 25832 hypotheses, and deterministically caps the combined sample inventory at 20,000. Spatial blocks of 128 source cells bound raster reads even across widely separated sample locations; interpolation and nodata rules are unchanged. Explicit local terrain preparation now retains this full-area residual report and its digest, in addition to the spawn/route residual audit, before building the visual terrain overlay. The launcher checks its digest and regional road identity. Sparse-raster and sampling-budget tests are included in CI.

The DTM acquisition and exact pinned mosaic are still local-cache prerequisites; no real regional residual result was obtained in this change. Neither low residuals nor a successful overlay proves CRS, vertical datum or geographic accuracy. No fitted vertical correction, resampling, terrain collision or road geometry alteration is authorized by this diagnostic.

### Independent regional terrain qualification

C01 run 48798137770 passed the Godot regional/municipal route guide contract and its projection and three negative cases, along with the remaining native and geography jobs. The paced regional ride in run 48800037063 had not yet executed at the time of this update.

The new `.github/workflows/c02-terrain.yml` workflow independently acquires the original municipal DTM and pinned regional DBGT archives, reuses `geo.asc_audit`, `geo.seams` and `geo.mosaic`, and compares the resulting exact pinned mosaic with the authenticated regional road survey and serialized surface. The original archive hash and exact encoded mosaic hash checks remain unchanged; a changed source or non-identical regenerated mosaic is a visible blocker. If comparison succeeds, the workflow compiles the accepted pedestrian mask and attempts a visual-only terrain overlay under the explicit numeric-alignment hypothesis. Only qualification receipts are uploaded, not source archives, terrain meshes or generated builds.

The overlay now selects whole 128-cell source tiles intersecting the actual buffered road shape rather than all tiles in its bounding rectangle. This is a spatial selection change, not a change to the original grid, heights, triangle ownership, road/pedestrian exclusion mask, or collision policy. Selection includes tiles touching grid boundaries; both selected and scanned tile counts are retained. The independent job uses a provisional 25 m terrain corridor, the smallest existing allowed radius, to bound the first integrated landscape attempt. Tests cover a nonrectangular corridor, shared tile boundaries and out-of-grid rejection. Real terrain results await run 48800798136. No horizontal or vertical datum has been certified and terrain remains visual-only.
