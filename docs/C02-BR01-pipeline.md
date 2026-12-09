# C02.6c — BR-01 source-driven extraction pipeline
Implementation only, no tests, acquisition, build or source compilation run.
 
Recompute named-street topology from both original municipal responses using C01 graph audit; require complete Mura traversal and exact Largo Colle Aperto connector. Select entire five named streets, every Cavagnis branch, both San Vigilio directions, and Via al Castello when present. Vittorio Emanuele is intentionally overselected until lower funicular start is resolved. No guessed endpoint or connector. Previously observed 3578.025 m middle is not full route distance.
 
Planner uses existing no-ballpark EPSG:32632 -> EPSG:7791 horizontal transform. Select whole AC_VEI/AR_STR/AC_PED polygons intersecting 40 m default buffer (5–100 m selectable). Buffer is search width, not road width or accuracy. Report per-path raw polygon XY coverage/uncovered length, invalid candidates, within-layer overlaps across selection, source FIDs. With --compile-roads, compile selected FIDs in 64-feature batches; preserve source manifests, rejected features and digests. Cross-batch overlaps remain blockers; no automatic native assembly of batches. Selection completeness is not rideability. No source download; pinned DBGT member extracted temporarily. Raw response hashes and selected paths/connector retained. 
 
Terrain batch uses explicit native-grid tile addresses, validates pinned source once, opens raster once, compiles bounded windows, verifies source hash again and assembles same-source diagnostic collection if any valid geometry exists. No inference of DTM CRS or alignment to BR-01. Worst-case mesh budget checked before processing. Separate diagnostic path.
 
Future invocation (paths illustrative; no commands executed):
```sh
python3 -m geo.br01_corridor --named cache/priority/streets.json --junction cache/topology/junction.json --dbgt-archive cache/dbgt/bergamo.zip --output output/br01-road-plan
```
For compilation add --compile-roads and use new output directory. With GDAL/NumPy and pinned Shapely candidate.
```sh
python3 -m geo.terrain_batch cache/dtm/source-mosaic.tif cache/dtm/mosaic-audit.json --tile 23 20 --tile 24 20 --output output/terrain-batch
```
Illustrative tile indices, not BR-01 registration. Outputs must not exist. Source files unmodified.
 
Open: exact lower station and terminal, DTM and road vertical references, actual road interiors/seams, cross-layer and level relationships, rights, real compiled coverage. Native rig restricted to synthetic ground. Qualification deferred.
