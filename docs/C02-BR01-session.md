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
