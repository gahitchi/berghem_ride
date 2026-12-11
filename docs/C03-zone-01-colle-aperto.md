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
