# C04 Funicolare Bassa and Viale Vittorio Emanuele II

## Decisions

Start from the Funicolare 04 receipt. Preserve the route geometry and spawn, the accepted Colle Aperto files and seam, and Zontes Scan 02. Use the same powered test controls to diagnose the stall before evaluating any driving model change.

At 514–524 m the municipal 2013 1 m LiDAR DTM gives a 3.3% longitudinal grade, the existing triangulated surface gives 18.1%, and DBGT EL_STR FID 1913 gives 22.0%. The municipal raster also agrees in level with surveyed spot heights on the route and adjacent pavement. The building and wall behind the uphill side sit at a different level. The existing fit treats repeated samples interpolated from the same few graph vertices as independent observations. This gave metre-scale graph-level errors greater weight than the road interior samples.

The same shape occurs along road graph FIDs 3113, 1913 and 1765 where the street is open to the sky. Use the municipal road interior for those disputed vertical observations. Preserve graph XY, all other seams and source-specific separation of stacked levels. Review the upper approach independently where the adjacent street and historic retaining structures are on different levels. [Comune di Bergamo LiDAR DTM](https://www.dati.gov.it/node/view-dataset/dataset?id=914f9185-f4fc-4087-83da-e15cf91d6548) · [Lombardia DBGT](https://www.geoportale.regione.lombardia.it/stato-database-topografici)

## Design

Fit the lower forecourt from the municipal DTM samples on clear paving and check against surveyed street and pavement spot heights. The ATB public 271 m figure describes the lower end of the funicular line. A visible door sill requires a separate height measurement, so use the pavement plane and photo-visible level relationship for the entrance candidate. Keep the hillside and railway behind the station. [ATB elevation and line information](https://www.atb.bergamo.it/altri-servizi/servizi-turistici) · [Transport agency property inventory, page 6](https://www.agenziatplbergamo.it/images/documents/Consult_beni/Relazione-ex-Mis2.6_DelART-49_20190424-All-1_r0-s.pdf#page=6)

Use the existing Shapely constrained ground, DBGT building shell generator and Jolt facade layer. Batch rider-visible building and roadside meshes by material and source window. Derive collision faces from the same visible geometry after checking for road overlap. Road paint carries no collision and follows the triangulated road. Pavement and ground stay on the existing shared topology. Use AGEA 2024 to trace hardscape and verify approach composition.

Roofer can reconstruct roof forms from ground-classified point clouds and roofprints. A usable high-density roof cloud is still needed. COLMAP is viable for a measured facade or gate scan using overlapping permitted street photos and surveyed control points. The municipal wall project provides a visual reference, with source mesh access and redistribution rights still unverified. AmbientCG and Poly Haven are CC0 sources for physical materials and vegetation. Keep geometry coordinates and the reference register independent of material choices. [Roofer](https://github.com/3DBAG/roofer) · [COLMAP](https://colmap.github.io/) · [Le mura in 3D](https://muraveneziane.bergamo.it/le-mura-in-3d/) · [ambientCG](https://docs.ambientcg.com/license/) · [Poly Haven](https://polyhaven.com/license)

## Building

- The lower entrance uses a separate, source-bound paved court in the canonical floor. The clear street and driveway fix the plane. The treatment follows the low part of AC_VEI 1269 through its junction with AC_PED 2286 and keeps the separate hillside level behind the station. A small planimetric collar accounts for the pavement boundaries being quantized during triangulation.
- On Viale, the road profile comes from the median of the centerline and the municipal LiDAR samples 1 m to either side. The fitted crossfall preserves the measured longitudinal rise, and the strip meets the existing survey terrain across a short collar. The retaining mesh and visual street come from the same floor payload. The geometry preserves the route centerline, existing coverage, and 514-edge connection to Colle Aperto.
- The station ensemble and nearby buildings use DBGT plan geometry. The entrance, canopy, plinth, sign, glazing and lanterns follow the visible relationship in the reference. The upper clay roof, shuttered facades and tree rows give the avenue continuous context. The new native layer uses the vertical faces of the same visible building shells, canopy posts and gate piers. The roadway and lateral masonry that support the tyres remain in the unified ground mesh. The arch ceilings and decorative details are visual in this motorcycle candidate.
- Porta Sant’Agostino uses the outline of DBGT MN_MAU_MN_MAU_SUP FID 22. Its three passages, pilasters, cornice and tiled roof are a measured-plan, photo-based reconstruction. Passage heights, spring lines and roof form are approximate. The municipal 3.5 m traffic restriction gives an independent scale cue. [Regional heritage catalogue](https://www.lombardiabeniculturali.it/architetture/schede/BG020-00659/) · [Comune di Bergamo bid documentation](https://www.comune.bergamo.it/sites/default/files/2023-12/DD%203794%20del%2021dic23%20declaratoria%20gara%2057.pdf#page=102)
- Paint uses the 2024 aerial composition and conforms to the exact road triangles. Stripe positions and paint pattern remain approximate. Fixtures on the landmarks are visual approximations. The cached OpenStreetMap snapshot had no road lamp points that passed the local scope and clearance checks. The main avenue lighting inventory remains open. The material swatches are project-authored and tiled in metre space. [AGEA imagery metadata](https://geodati.gov.it/geoportal-catalog/rest/metadata/item/agea%3AOI%3AORTOIMMAGINI%3Am005%2B-%2B%2B-%2B2026-09-25%2B13%3A30%3A51/html)

The reusable workflow starts with registered aerial, DBGT and terrain inputs for a bounded route section. Review coincident road and wall levels against on-surface spots, then stage the shared floor once. Use that stage to ground surveyed volumes and trees, drape paint, and export the source-matched facades with the scenery. Reuse the corridor launch and powered run before owner visual review. Add measured landmark geometry as a zone-specific layer. Keep individual package receipts and work in fresh output directories.

```bash
cd ~/BergamoRide/repo
batch=output/c04-primary-20261212
geo_python="$(realpath ../toolchain/geo-venv/bin)/python"
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$PWD/output/c04-terrain-20261212/deps"

"$geo_python" -B -m tools.c04.corridor_ground \
  --audit "$batch/audit-03" --dbgt "$batch/dbgt.gpkg" \
  --dtm cache/dtm-probe/source-mosaic.tif \
  --accepted output/c04-terrain-20261212/final-ride \
  --output "$batch/viale-repro-ground"

"$geo_python" -B -m tools.c04.corridor_departure \
  --session "$batch/viale-repro-ground" --audit "$batch/audit-03" \
  --dbgt "$batch/dbgt.gpkg" --osm "$batch/east-reference.osm" \
  --output "$batch/viale-repro-review"

cmake --build build-zone -j4
python -B -m tools.c04.corridor_ride "$batch/viale-repro-review" "$batch/viale-repro-native"
```

## Testing and reporting

The original bike remained firing in first gear with 100% clutch command and no brake input at the 520 m site. The first-gear reduction is about 29.86:1. Around 1,430 rpm, the candidate map's 35% rider demand corresponds to roughly 4.0 Nm crank torque before the existing idle governor and losses. The rear was spinning around 4.65 rad/s, equivalent to 1.43 m/s at the tyre, while the chassis was nearly stationary. The existing rolling parameter corresponds to about 33 N at 225 kg, and aerodynamic resistance is negligible at the observed speed. The rear was traction-limited on the erroneous surface. The unchanged controller cleared that location after correcting the source-supported grade from 18.1% to 3.2%, against the municipal DTM's 3.3%. Across Viale the updated mesh retains a 30.65 m rise, with a steepest 5 m interval of about 12%.

The final powered test rode through the gate and reached 816.19 m. Both tyres retained support for all 163,743 recorded powered ticks. At the sharp turn onto Viale delle Mura, the steering follower's heading guard commanded a stop with about 4.01 km remaining. Full-route acceptance and the later zones' geography remain open. The gate pier impact check drove the chassis 3.24 m beyond the gate frontage without the collision layer. With collision loaded the chassis stopped 0.66 m in front of it. Godot 4.4.1 passed powered departure, braking, pause and reset, and found ground at all 223,266 floor probes. Ten CTest and five C04 Python checks passed.

The revised entrance sill is estimated at approximately 273 m above sea level. The pavement-to-door transition and the width and height of the monument openings are still subject to a site check. The station backdrop and steeper adjoining hillside terraces remain simplified. Rendering batches the added scenery into material groups. The local NVIDIA driver could not provide target GPU frame-time or VRAM measurements, so the 1080p60 gate remains open. [Build and test receipt](../data/receipts/c04-primary/viale-review-04.json)

For visual review:
```bash
cd ~/BergamoRide/repo
batch=output/c04-primary-20261212
xdg-open "$batch/viale-review-04-renders/comparison.jpg"
python -B -m tools.c04.ride_session launch "$batch/viale-review-04" \
  --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64
```

Choose **Ride / resume**, wait for the dash, press **Y** to start, **E** to select first, then use **V** for clutch and **W** for throttle. **A/D** steer, **S/X** brake, **Tab** changes the camera and **R** resets. Review the entrance looking across the forecourt, then ride uphill through the gate and inspect the turn onto Viale delle Mura.
