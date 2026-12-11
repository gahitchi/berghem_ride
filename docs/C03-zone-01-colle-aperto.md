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
