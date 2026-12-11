# C03 — Zone 01: Colle Aperto

The owner could not recognize Bergamo in the broad regional inspection. Suspend detailed geographic expansion until one compact zone is visually accepted. Preserve C02's survey compiler, local frame, physics and source provenance; the regional output is a reference skeleton, not finished scenery.

## Frozen first selection
- Registry: data/zones/colle-aperto-01.json.
- EPSG:7791 selection rectangle [551120, 5061520, 551340, 5061740] (220 x 220 m).
- The older 600 x 620 m selection is background/context only. Whole source features that intersect the core may extend outside it.
- Gate and tower positions in the registry are approximate POI locators, not survey controls. The alternative gate locator differs by roughly 26 m, so identify actual source features before placing an asset. Do not shift the underlying map to force a POI match.
- Current appearance is the target. Dated DBGT, 2013 DTM and historical photographs do not establish present-day paving, furnishings or vegetation.

## Reconstruction order
1. Compile the exact registered baseline and identify the source FIDs corresponding to both sides of Porta Sant'Alessandro, the actual road approaches, nearby frontage and Torre di Adalberto. Record candidate and confirmed matches separately. Inspect unresolved wall/retaining source codes and terrain overlaps. Keep the original data immutable.
2. Seek available official survey geometry before recreating it. Comune di Bergamo / Universita degli studi di Bergamo describe a georeferenced drone photogrammetry project based on 6313 photos. The official archive contains the gate's maintenance drawing, including roof plan and site plan, and a 2016–17 conservation report. These are reference leads; no reusable scan has been obtained, and copying published survey models, photographs or drawing files into distributed game assets is not authorized by availability alone. Review license or obtain permission first.
3. Reconstruct the gate and surrounding fortifications with actual open carriage/pedestrian passages, roof silhouette, masonry, arch profiles, facade articulation and physically clear routes. Use calibrated multi-view observations, orthographic plans and measured controls rather than guessed dimensions. Replace only identified coarse source geometry, with explicit provenance and no duplicate blocking shell.
4. Reconstruct the adjoining Colle Aperto road surface, curb and pedestrian transitions, public frontage and La Marianna exterior, tower, trees, street furniture, signs, railings and verified current materials. Generate repeatable small details from evidenced geometry, reusable materials and placement data. Keep unknowns visible in the register.
5. Establish street-level reference cameras, held-out photos and side-by-side reviews. Report errors per landmark and interface, not average map coverage alone. Check terrain/road seams and openings, native collision, rideability and 1080p/60 FPS on the primary laptop. Owner visual acceptance is required before detailing Zone 02. Do not infer legal road access from geometric connectivity.

## Local inspection baseline
From the repository root, using already acquired archives and the existing geo venv:
```sh
OUT="output/colle-aperto-01-$(date +%Y%m%d-%H%M%S)"
"$HOME/BergamoRide/toolchain/geo-venv/bin/python" -m geo.dbgt_inspect \
  --zone colle-aperto-01 \
  --dbgt-archive cache/dbgt-probe/bergamo-dbgt.zip \
  --dtm-archive cache/dtm-probe/comune_bergamo_modello_digitale_del_terreno_dtm.zip \
  --assume-numeric-alignment --spatial-package --output "$OUT"
```
This generates map.glb, map.html, stream/ and receipt.json with the registered-zone digest and per-part source identities, bounds and height ranges. The GLB is still the survey baseline, not a reconstruction of the landmark. The zone registry's acceptance gates are all false. No source geometry, binary assets or builds committed. Existing broader diagnostics remain independent.

## First landmark recovery pass (2026-12-11)

The qualified broad browser artifact from run 48810631460 (GLB SHA-256 30ee3711dbb795376c8b744d09fe088ba8dd3022f38fb22698a8cce22826995c; verified source receipt origin [551250,5061690,0]) was independently decoded. Using unions of projected compiled building triangles, the first registered gate POI is approximately 27.58 m from the nearest compiled building, UN_VOL-2585-0. The tower POI is inside UN_VOL-26619-0 (81.27 m² projected footprint, local height range 368.61–394.93); that is an unconfirmed candidate, not an accepted identification. Do not copy any approximate POI as a measured placement. The older source receipt lists eleven omitted UN_VOL records, ten classified 02/04 and one 02/03. The gate FID remains unconfirmed.

The live [regional class domain](https://www.cartografia.servizirl.it/arcgis5/rest/services/BaseMap/DBGT_Tema0201_Edificato/MapServer/0?f=pjson) and [regional content specification](https://www.geoportale.regione.lombardia.it/documents/10180/0/Specifiche_Contenuto_Regionali_DBGT.pdf/19458997-44c0-4d54-b07d-d26ae5d4c6d8?t=1681218372225), class 020101, printed pages 130 and 133, identify POR 04 as the elevated underside of the overlying underpass volume. The existing detailed-zone compiler now admits that portion for visual inspection only: retain surveyed lower ring elevations, existing EX/QE extrusion, add downward-facing underside triangles using the original constrained triangulation. No projection to ground, no inferred semicircular arch, no new collision or ground-supported POR admission. POR 03 remains unresolved. Surveyed edge elevations do not establish the curved intrados interior. The regional specification's generic interpretation and actual historical records must still be reconciled.

The first focused compilation retains a zone-features.json source inventory for all valid selected polygons within 45 m of a registered locator: raw source FIDs, attributes, original XYZ rings and WKB digests, exact polygon distances, compile outcome, rejected reasons and competing POIs. The selection radii and shortlist are engineering defaults. No identity assigned automatically. La Marianna remains address-only until a reliable locator or source identity is available. The municipal maintenance drawing (Tav. 02, page 1) shows a tiled hip roof with a small additional triangular feature and two small rectangular elements; their exact construction/dimensions must be resolved. The municipal official gate description confirms the main and two lateral passages and three stone types; compare both elevations independently. Existing photogrammetry is described publicly, but no downloadable authorized source mesh was obtained. No copied architectural imagery or source drawings committed.

The archived DBGT schema receipt lists 106 layers but no ELE_CP roof-element layer. Roof pitch, arch geometry, openings and material layout therefore require separate architectural references. The focused browser workflow now compiles the registered zone, runs the source/intrados tests and uploads the evidence receipt separately from the qualified browser map. Generated geometry is not committed. Real zone results and owner visual acceptance remain pending.

## Focused real-source compilation result

Owner-local fc394ea and CI 9d0b4ebc (run 48816477299, receipt artifact 16539621543, browser artifact 16539237046) independently produced identical map.glb SHA-256 104e7bf0a067eb12eba50f54999619c0c4b95f3703fbd849d4b76dbfd710c5f4. The owner-local feature inventory SHA differs because its newer schema retains original XYZ. The CI inventory has 45 near-locator selected polygons. The real browser smoke passed with 102262 triangles (96800 terrain and 5462 surveyed surface/building triangles), four layers and zero HTTP requests. Owner-local selection includes 17 road and 26 pedestrian features, 42 of 43 volumetric units, 136 tree positions, 45 dividing lines, one pole, and 18 spatial batches. Trees remain points, not reconstructed vegetation. No zone acceptance.

The two admitted underpass volumes are UN_VOL 12570 and 14695, both east of the gate POIs, near Torre di Adalberto. Their lower-ring elevations are respectively 369.5444–371.0200 and 368.8216–370.4945; extrusion values 10.369 and 14.620. This does not identify either as a named arch, and neither is evidence of recovery of Porta Sant'Alessandro itself. UN_VOL 26619 is a strong unconfirmed tower candidate: registered tower point lies inside footprint, source bounds [551282.1392,5061599.9781,551293.0482,5061610.5001], base elevation 368.6147–369.2464, relative extrusion 25.68. UN_VOL 9284 remains outline-only (02/03). MU_DIV geometry FIDs 14 and 38 are historic city wall candidates with resolved type 06 and missing EX, QE and LIV; the third outline-only wall FID is 34. Do not invent missing wall heights or claim that a wall footprint is a complete architectural survey. Regional content specification class 020210, printed page 176, defines type 06 as historic city enclosure walls and the reference surface as the ground footprint.

The former gate POIs have conflicting locations; Wikimedia Commons adds a third object-location estimate [9.657083,45.70625], roughly 66 m from the Mapcarta gate locator. La Marianna previously had no numeric locator, so its zero candidates was a registry omission, not evidence that the building is absent. Two approximate business POIs now registered (Mapcarta OSM node 4745269931 and Near-place address listing); both within the same frozen rectangle. They are search hints only; no external geometry is merged. Registry and inventory code now retain all valid selected polygon features, not only those within a locator radius, and expose separate per-layer candidate rankings. Regression tests cover the missing locator and road-ranking failure modes; new CI run 48817880019 pending. The next architectural work must identify the gate using plans and calibrated facade/roof observations, and recover the missing wall elevations. Do not model by treating a disputed POI as a survey control.


## MVP ride integration — 2026-12-11

Owner scope adjustment: prioritize recognizable surroundings, continuous riding and functional controls over architectural ornament and microscopic asset details. Retain the original geographic evidence and final fidelity targets; the visual acceptance gates are not silently promoted. Claude owns the motorcycle model; the game can use the existing temporary presentation independently.

The existing BR-01 native ride pipeline now supports a zone-bound session. The source compiler preserves whole polygons and checks an initial 10 m, 0.70 m wide buffered spawn corridor entirely within the registered core, using clipped triangle intersections only to select spawn candidates. Source road geometry, seam rejection and native collision contracts remain unchanged. The session binds the zone registry digest, source identity and selection bounds at preparation and launch. The zone is a selection, not an invisible wall; whole road parts may extend beyond it. The scene uses existing road-near overlays rather than the separate full-zone inspection mesh. No inferred road or automatic production admission.

From the existing repository, when ready for the next integration checkpoint:

```sh
PY="$HOME/BergamoRide/toolchain/geo-venv/bin/python"
SESSION="output/colle-aperto-ride-$(date +%Y%m%d-%H%M%S)"
"$PY" tools/br01_session.py prepare "$SESSION" --zone colle-aperto-01 --pedestrian-support --facade-collision --stream-visuals --terrain
"$PY" tools/br01_session.py launch "$SESSION"
```

Terrain uses the existing provisional registration and cached mosaic; omit --terrain if that cache is unavailable. Preparation refuses a failed required stage, and optional overlay failures require explicit --allow-overlay-gaps at launch. New synthetic tests cover an in-core spawn on a large whole source triangle and rejection of small or disjoint cores. The implementation and tests are not yet executed against the actual source or Godot. No physical or visual MVP qualification is claimed.

### MVP scenery coverage

Zone-bound ride sessions now select pedestrian surfaces, building/wall/retaining candidates, surveyed roadside points and whole terrain tiles from the union of the registered 220 m square and the existing road buffer. Normal BR-01 sessions retain the old corridor selection. The shared helper checks the zone registry digest, bounds, source identity and local frame; every overlay records its selection. Existing per-feature geometry validation, source eligibility, overlap filters, mesh budgets, and native collision admission rules remain unchanged. The existing instanced tree/lamp placeholders are reused at accepted source points. This expands candidate scenery, not accepted collision coverage. Missing architectural elements, missing wall attributes, unselected road components and terrain-height discrepancies remain unresolved. No decorative features or guessed source locations added. Synthetic tests cover coordinate transforms, the full core, unchanged legacy selection and invalid bindings; real-source and runtime execution pending.

### Bounded MVP terrain and real-session CI

Previous commit 59ef9ce6: C01, candidate and mobile-map workflows passed; broad BR-01 failed municipal acquisition (independent native fixture passed), terrain run 48852303466 exceeded the existing aggregate vertex/byte budget. Keep the budget intact. The optional terrain selection clip (automatic for registered zones) intersects each original triangle with the scenery extent before road/pedestrian exclusion. It preserves original planar heights, source-cell identifiers and existing quantization/overlap gates; emitted faces must stay inside the 2 mm float32 envelope of the selection. It does not smooth or fill terrain, infer road heights, or add terrain collision. Zone sessions use the entire registered square plus the existing road footprint's 25 m terrain buffer, instead of a 100 m buffer with complete intersecting tiles. The broader CI diagnostic now opts into the same clipping technique without changing its selection bounds or budget. Legacy direct calls without a zone or explicit clipping retain whole tiles. Added a synthetic clip/mask/height test and actual registered-zone session preparation to terrain CI, independent of the municipal named-road service. Preparation failures remain failures and retain session logs. Neither Godot gameplay nor real-source success is claimed before execution.
