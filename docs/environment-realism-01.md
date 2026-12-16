# Environment Realism Pass 01

[User qualification launch commands and review findings](environment-realism-01-qualification.md)

## Decisions

Use the local Castle Review 04 package on `dynamics/zontes-road-response`, based on commit `4952e7e`. The branch has active motorcycle work and the detached audio and asset worktrees serve separate milestones. The qualification package retains the Castle Review 04 executable and its authored geographic baseline. Keep the 204.26 m Via al Castello approach, forecourt and immediately adjoining mapped park access. The rest of the 4.83 km route stays available through the existing game entry point.

The existing terrain is a shared DBGT/LiDAR subdivision in EPSG:7791, with source-corrected pavement elevations, Jolt-compatible ground triangles and per-part GLB presentation. Separate byte-pinned layers bring in surveyed building shells, trees, generic stone walls, the castle and forecourt, and simple boxes for rails and steps. The existing playback has reached the forecourt under power. Its close-up cobbles, retaining faces and slabs have repeating colour-only textures. Its castle masonry uses a simple rectangular bond, and the long stair and gate approach sit over a simplified slope.

Use archived DBGT AC_VEI 5899 and 796, AC_PED 165 and the local LiDAR/accepted height field. Use the existing AGEA 2024 orthophoto for top-down registration. Archived OSM way 27424538 and the local works description corroborate the unhewn cobbled street and separate stone walking surface. The source does not identify porphyry at this location. OSM identifies 52 steps, a sett footway, cobbled parking, a fence and a gate. The approach is modeled in its permanent-layout, closed-course configuration while restoration is underway. [Regional DBGT](https://www.geoportale.regione.lombardia.it/stato-database-topografici) · [AGEA data and licence](https://source.coop/mindearth/italy-aerial) · [OpenStreetMap](https://www.openstreetmap.org/copyright) · [Paving project](https://bergamo.corriere.it/notizie/cronaca/26_aprile_11/bergamo-alta-via-al-progetto-per-sistemare-le-strade-storiche-danneggiate-362ae955-0eff-4321-ac31-6e2bafb0dxlk.shtml) · [Municipal works notice](https://bergamo2030.it/cantiere/interventi-di-riqualificazione-di-citta-alta/)

## Design

Use the existing Shapely/GEOS and trimesh build path for metric surfaces, pinned inputs and GLB delivery. Keep all ground heights, connectivity, material classification for native tyre contact and collider files. Refine presentation over the same triangles. Locally replace identified scenery meshes and retain the accepted contact envelopes. Use surveyed road and pedestrian faces to locate paving transitions. Keep sightline-sensitive structure placements within the surveyed or archived feature footprints. Where the datasets disagree, retain the accepted relationship and record the uncertain field dimension.

Use standard glTF albedo, tangent-space normal and packed AO/roughness maps. The loader already imports embedded GLB materials. Blender Python serves matched review cameras and material previews. Geometry Nodes would duplicate the existing surveyed coordinate and mesh pipeline here. Previous City4CFD trials lost required kerb discontinuities. The available photos have insufficient registered overlap and scale for photogrammetry. Godot shaders and Forward+ decals remain available after there is measured local evidence for the surface laid or repaired. [Prior GIS comparison](C04-world-architecture-redesign.md) · [Godot 4.4 glTF](https://docs.godotengine.org/en/4.4/classes/class_gltfdocument.html) · [Godot 4.4 rendering features](https://docs.godotengine.org/en/4.4/about/list_of_features.html)

## Building

The San Vigilio package applies unhewn cobbles to 1,036 m² and stone slab presentation to 250 m² on the existing ground triangles. It also finishes the near cuts, parking and sett path. The park access has closed iron rail sections and footed posts on 26.06 m of archived fence, a gate at the existing plane, finished stair edges and stone risers for the 52 mapped treads. A bevelled coping follows 566.39 m of castle rings from DBGT FID 10. Its cross-section comes from the earlier model and remains provisional. The revised park rail is at least 2.10 m from the through axis. The first 5 stair risers and the existing simplified railing and gate contact planes retain their original native payload.

The reusable library contains metric tiles for asphalt, unhewn cobbles, setts, irregular masonry, mortar, plaster, concrete, kerbstone, slab, gravel, soil and moss. The pack carries per-channel SHA-256, map dimensions and metre scale. Authored offline maps are CC0. Enabled surfaces use sRGB albedo, tangent-space normal and packed AO/roughness. The 16-bit height maps are supplied for authoring and the game uses the unchanged contact geometry. Stone sizes, joint depth and variation are bounded and the cobble pattern wraps across tile boundaries. Embedded detail textures are 512 or 1,024 pixels. The PBR material screens examined both vendors before authoring the offline maps. The sandbox could read their catalogues, but DNS failed for the downloaded assets. [Material provenance and original maps](../output/environment-realism-01/san-vigilio/material-library/provenance.json) · [Poly Haven wall candidate](https://polyhaven.com/a/castle_wall_varriation) · [Poly Haven licence](https://polyhaven.com/license) · [ambientCG asphalt](https://ambientcg.com/view?id=Asphalt010) · [ambientCG paving](https://ambientcg.com/view?id=PavingStones131) · [ambientCG licence](https://docs.ambientcg.com/license/)

## San Vigilio qualification

- A second independent build reproduced the same manifest SHA-256, `b9c30270da043351fc26db6f73988608e6059af38815ef278447748338322431`. The two rewritten ground GLBs preserve all 53,336 exact metric triangles. All 37 pinned baseline payloads match, including the route, ground, structure collision and distant scenery. The scene exporter checks the closed rail and coping meshes and the native payload retains the previous collision simplification. [Build receipt](../output/environment-realism-01/san-vigilio/roadside-pass.json) · [Geometry check](../output/environment-realism-01/geometry-final.log)
- Godot 4.4.1 accepted the six mapped materials with normal-map tangents and AO/roughness across 10,343 triangles. At both the approach and forecourt, it passed all 223,266 floor probes with zero misses and passed the keyboard departure, braking, pause and reset checks. The archived Jolt runtime repeated the 4.755 km powered ride with five stops and restarts, with contact at both tyres on all 493,286 counted ticks. That run exercises the through route and the retained collision layer. It does not establish pedestrian navigation or certify every barrier. [Material import](../output/environment-realism-01/godot-materials.log) · [Powered ride](../output/environment-realism-01/native-ride-final/summary.json)
- The matched Blender views use six cameras at 1.58 m over the existing road and three park/access views. The orthophoto confirms the plan relationship of the bend, parking and long park path. Published architectural photos show irregular masonry and railings around the fort. The candidate now shows distinct copings, stone joints and rail silhouettes, while the curtain batter and courses remain schematic and the source photos lack a matched perspective. Grade breaks and some abrupt banks remain visible. Gate details, post spacing, exact stair risers, property entrances and drainage locations remain unmeasured. Changes to drains or raised kerbs need registered ground-level evidence. The reference page links Commons originals and identifies their individual licensing. The photos are review-only. [Matched captures and reference photographs](../output/environment-realism-01/renders/index.html) · [Regional heritage catalogue](https://www.lombardiabeniculturali.it/architetture/schede-complete/RL560-00132/) · [Visit Bergamo approach guide](https://itinerari.visitbergamo.net/en/the-green-city/)
- The local graphics attempt could not access an X11 or Wayland display or the RTX 4050 driver. The captures use Blender's software path. Native 1080p frame time, VRAM and sustained laptop performance remain unmeasured. [Runtime graphics attempt](../output/environment-realism-01/rtx4050-attempt/castle-approach.log)

## Launch and reproduce

Launch the San Vigilio package with the archived Castle Review 04 app and controls.

```bash
cd ~/BergamoRide/repo
batch="$PWD/output/environment-realism-01"
candidate="$batch/san-vigilio"
godot=../toolchain/Godot_v4.4.1-stable_linux.x86_64
app=../builds/castle-review-04-baseline/game
digest=$(sha256sum "$candidate/manifest.json" | cut -d ' ' -f1)
"$godot" --path "$app" --rendering-method forward_plus --rendering-driver vulkan \
  --resolution 1920x1080 res://jolt_bike_viewer.tscn -- "$candidate" --road-preview \
  --powertrain-candidate --progressive-clutch --c04-preview="$digest" \
  --lean-assist --keyboard-riding --review-start=castle-approach
```

Omit the review-start argument for the whole ride from Funicolare Bassa. Use `--review-start=castle-forecourt` to see the parked handoff to the F10 belvedere camera. Choose **Ride / resume**, hold **Y** to start, select first gear with **E**, and use **V** and **W** for clutch and throttle.

```bash
cd ~/BergamoRide/repo
batch=output/environment-realism-01
source=output/c04-primary-20261212
geo_python="$(realpath ../toolchain/geo-venv/bin)/python"
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$PWD/output/c04-terrain-20261212/deps"
"$geo_python" -B -m tools.c04.roadside_pass \
  --session "$source/castle-review-04" --dbgt "$source/dbgt.gpkg" \
  --dtm cache/dtm-probe/source-mosaic.tif --reference "$source/west-reference.osm" \
  --aerial "$source/aerial-01" --output "$batch/san-vigilio-repro"
PATH=/usr/bin:/bin PYTHONHOME=/usr blender --background --factory-startup \
  --threads 6 --python-exit-code 1 --python tools/c04/render_roadside_pass.py -- \
  "$source/castle-review-04" "$batch/san-vigilio" "$batch/renders-repro"
python -B -m tools.c04.roadside_review "$batch/san-vigilio" "$batch/renders-repro"
```

## Whole-corridor continuation

### Decisions and design

Apply the roadside pass to the existing 4.831 km route before the side roads. Retain the registered geometry and grades, the native chassis and tyre contact layers, the accepted Colle Aperto central scene and the backdrop. Use the existing surface assignments and traced paving and wall meshes on the approach and apron. The municipal wall archive distinguishes the upper parapets from the monumental walls and documents differences in their construction and repair. Keep those structures at their established XY and heights and upgrade the visible crest assemblies where the existing coping and masonry align. Asphalt on the Sant’Agostino approach and the separate pavement are corroborated by Visit Bergamo. [Municipal wall archive](https://muraveneziane.bergamo.it/archivio/) · [Parapet interventions](https://muraveneziane.bergamo.it/gli-interventi/) · [Sant’Agostino photographic record](https://www.visitbergamo.net/oggetto/15/)

### Building

The pass retextures 34,662 faces across ten existing ground parts and preserves the exact metric coordinates of all 122,416 triangles in those parts. Asphalt and stone pavement are distinct through Funicolare Bassa, Sant’Agostino and the Mura, with the accepted Colle Aperto core connected through the updated apron. Retaining faces, curbs and coping have distinct profiles and PBR materials at the Mura and through Beltrami and Cavagnis. Approximately 829 m of existing Mura coping and 104 m along the western hills received closed bevelled profiles within their established plan widths. The elevations of the existing crest surfaces were used as the base for the 50 mm visible cap treatment. The new scene meshes add 11,592 triangles across the three updated foreground layers. The San Vigilio castle package carries through unchanged. [Corridor build receipt](../output/environment-realism-01/primary-corridor/corridor-roadside-pass.json)

### Testing and reporting

- Native Godot drove, braked, paused and reset from Funicolare Bassa, the eastern Mura, the Cavagnis hairpin and the castle forecourt. Each passed all 223,266 floor probes. All 13 representative headless render views loaded. The continuous native ride repeated 4.755 km with both tyres supported throughout the 493,286 counted ticks. [Full ride](../output/environment-realism-01/corridor-native/summary.json) · [Headless render matrix](../output/environment-realism-01/corridor-headless-views/render-budget.json)
- At Mura metre 215, the preserved native structure collision stopped the 3.5 m/s test chassis 0.41 m before the selected parapet plane. With that layer disabled, the chassis passed 5.97 m beyond the same plane. This qualifies the sampled barrier. Continuous public-road protection and pedestrian colliders are still open. [Paired parapet test](../output/environment-realism-01/parapet-qualification/summary.json)
- Eleven matched pairs cover the station, Mura, Colle Aperto approach, Beltrami, Cavagnis, San Vigilio and forecourt. The surfaces read more distinctly from rider height. The Mura views and photographs still disagree on some mortar scale, wall batter and terrain interfaces. The hairpin contains angular inherited grade transitions and the accepted Colle Aperto core retains its previous flat materials. Site-specific drains, kerb levels, wall repairs and entrance levels still require registered corroboration. [Corridor review gallery](../output/environment-realism-01/corridor-review/index.html)
- Runtime-eligible GLBs total 91.1 MiB on disk versus 41.9 MiB in Castle Review 04. This is measured storage, and it includes asset duplication across parts. The largest layer remains within the 12 MiB loader budget. The main corridor uses 512 px PBR maps in its foreground meshes and retains the denser 1,024 px wall and road maps in San Vigilio. Frame time and VRAM need the native laptop session. [Failed display and GPU attempt](../output/environment-realism-01/rtx4050-attempt/castle-approach.log)

In the launch command above, set `candidate="$batch/primary-corridor"` and omit the review-start argument to ride the whole corridor. The preserved Castle Review 04 and San Vigilio packages remain directly launchable.

```bash
cd ~/BergamoRide/repo
batch=output/environment-realism-01
geo_python="$(realpath ../toolchain/geo-venv/bin)/python"
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$PWD/output/c04-terrain-20261212/deps"
"$geo_python" -B -m tools.c04.roadside_corridor "$batch/san-vigilio" "$batch/corridor-repro"
python -B -m tools.c04.render_budget "$batch/primary-corridor" \
  --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64 \
  --output "$batch/corridor-rtx4050-$(date +%Y%m%d-%H%M%S)"
```

## Retained side roads

After the through-route qualification, the surface pass reached the existing Beltrami and Cavagnis spurs, the western San Vigilio belvedere and the eastern San Vigilio approach. These are the four archived side roads, totalling 1.406 km. Five existing tiles received 15,022 material assignments over their exact original triangles. The through-route, backdrop and native structure payloads retain the primary candidate's hashes. The municipal works notice and maintenance inventory locate the western viewpoint. Local project reporting records repairs to the Cavagnis retaining walls and flush footway on part of San Vigilio. The existing surface categories remain the basis for placement and exact repair footprints are still unresolved. [Branch build receipt](../output/environment-realism-01/retained-branches/branch-roadside-pass.json) · [Municipal Belvedere entry](https://bergamo2030.it/cantiere/interventi-di-riqualificazione-di-citta-alta/) · [Local Cavagnis wall repairs](https://www.ecodibergamo.it/stories/premium/bergamo-citta/da-san-vigilio-castagneta-890mila-euro-riparare-muretti-o_2741681_11/) · [San Vigilio street context](https://bergamo.corriere.it/notizie/26_ottobre_19/bergamo-a-citta-alta-i-nodi-sosta-e-traffico-le-proteste-pochi-posti-riservati-lavoratori-e-turisti-spesso-li-occupano-tutti-08644589-4ae1-4800-b872-4db2737c6xlk.shtml)

All four named Godot starts passed departure, braking, pause and reset, plus 223,266 floor probes each. The native powered tests reached each branch endpoint. Both tyres stayed supported throughout Beltrami, Cavagnis, the western belvedere and the eastern ascent. The eastern descent reached its endpoint with 18 consecutive rear-wheel contact ticks lost on the inherited steep alignment. Its approximately 32% maximum sampled grade and crossfall remain provisional. The descent is available for inspection with that limitation. [Eastern descent trace](../output/environment-realism-01/retained-native/san-vigilio-east/summary.json) · [Retained side-road gallery](../output/environment-realism-01/retained-renders/index.html)

Use the same launch command with `candidate="$batch/retained-branches"`. The review starts are `beltrami-branch`, `cavagnis-branch`, `san-vigilio-belvedere` and `san-vigilio-east`.

```bash
cd ~/BergamoRide/repo
batch=output/environment-realism-01
geo_python="$(realpath ../toolchain/geo-venv/bin)/python"
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$PWD/output/c04-terrain-20261212/deps"
"$geo_python" -B -m tools.c04.roadside_branches build \
  "$batch/primary-corridor" "$batch/retained-branches-repro" \
  --dbgt output/c04-primary-20261212/dbgt.gpkg --include-east
"$geo_python" -B -m tools.c04.roadside_branches ride \
  "$batch/retained-branches" "$batch/retained-native-repro" \
  --runner ../builds/castle-review-04-baseline/br_jolt_bike_runner
```
