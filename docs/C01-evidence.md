# C01 evidence ledger
- Native foundation and Godot integration: https://github.com/gahitchi/berghem_ride/actions/runs/48252362089 (all six jobs passed). Synthetic fixture only, no bike or GPU validation.
- Native numerical evidence: https://github.com/gahitchi/berghem_ride/actions/runs/48247263061 . 120/240/480 Hz freefall y after 0.25 s: 1.68322/1.68833/1.69088; resting y: 0.493757/0.5/0.5. Godot 720 ticks, rest y 0.499999970197678.
- Official DTM archive acquired and hashed: 6ff0d37eb80582a32f3fe0b51ec404f114cdcd76e6d94a5b2868332a0b72f291; 19 ASC tiles, 40,535,755 valid and 7,928,802 NoData samples including overlaps; elevation raw range 204.945 to 628.807, one-unit grid. https://github.com/gahitchi/berghem_ride/actions/runs/48247263132
- Seam audit: 45 pairs, 40,950 shared pairwise samples, zero elevation or mask conflicts. https://github.com/gahitchi/berghem_ride/actions/runs/48250187869
- Lossless mosaic: 7,388 by 8,476, 40,497,949 unique valid cells, 37,806 duplicate valid cells removed; exact decoded sample roundtrip; no CRS assignment. https://github.com/gahitchi/berghem_ride/actions/runs/48252361878
- Official municipal DBGT archive and primary member SHA-256 recorded in data/catalog/bergamo.json. 106 layers, 84 spatial, 457,638 summed feature records; declared EPSG:7791. Regional index survey/update field 2008. https://github.com/gahitchi/berghem_ride/actions/runs/48252361973
- Python: 84 tests passed at 49965d2 (geography job). https://github.com/gahitchi/berghem_ride/actions/runs/48253469856
- Terrain source-specific reference, actual absolute survey accuracy, modern infrastructure change detection, full world compiler and calibrated motorcycle remain open.

## Residual and district evidence
- https://github.com/gahitchi/berghem_ride/actions/runs/48264722028 : 95,765 points matched; all PT_QUO_Q values agree with geometry Z within 1 mm. 11,722 differences >10 source units, of which 11,592 are code 0302.
- Official regional class domain: https://www.cartografia.servizirl.it/arcgis5/rest/services/BaseMap/DBGT_Strato05_Orografia/MapServer/32?f=pjson . Code 0302 refers to roof/eaves, 0301 structure foot, 01 ground, 0101 road/transport ground, 95 other. Preserve all categories but do not conflate roof heights with terrain validation.
- Code 01: 42,868 points, median absolute residual 0.145671, P95 1.335784. Code 0101: 10,535 points, median absolute residual 0.106315, P95 0.571740. These are source consistency, not certified real-world accuracy.
- 66 code-95 scale records have very large negative residuals; cause unverified. No automatic deletion or elevation correction.
- District 109 acquired and validated in https://github.com/gahitchi/berghem_ride/actions/runs/48265270892 . Projected area 739108.0395 square metres in EPSG:32632. Geometry pin recorded in catalogue. District membership is a diagnostic selection, not approval of game extent or data rights.

- Ground-only semantic qualification https://github.com/gahitchi/berghem_ride/actions/runs/48265891104 : municipality 53,403 points, median absolute 0.136333, P95 1.211120, RMSE 0.840888; official district 1,070 ground points, median absolute 0.157255, P95 4.267448, RMSE 1.787657. Raw source residuals, not absolute accuracy certification. San Vigilio now a priority corridor; no inferred road profile.

## Latest C01 runtime and BR-01 evidence (2026-12-09)
- Runtime CI https://github.com/gahitchi/berghem_ride/actions/runs/48272911860 passed all six jobs. Four CTest cases passed, seven native/Godot trace points, max position component difference 3.755849520281629e-8 m, max velocity component difference 3.552713678800501e-15 m/s, 1e-6 tolerance, mesh mirror passed. No GPU or gameplay claim.
- Geography job https://github.com/gahitchi/berghem_ride/actions/runs/48274080424 passed 180 tests. At the time of recording the latest full runtime job was still compiling; earlier parity evidence is for faa9bec.
- Named topology https://github.com/gahitchi/berghem_ride/actions/runs/48271645047 source job passed; Colle Aperto connector 68.659493 m; ordered middle 3578.025265 m; 298.180431 m Cavagnis branch retained; cadastre job failed as documented.
- Ordered XYZ baseline https://github.com/gahitchi/berghem_ride/actions/runs/48272442957 passed; 714/721 elevation candidates, 3118.025265 m connected below diagnostic gradient threshold, three intermediate junction candidates connected.
- Surveyed circulation area https://github.com/gahitchi/berghem_ride/actions/runs/48274080429 passed; 307 valid polygons, 38211 boundary vertices with nonzero Z, 361/363 candidate spans. Median spans Mura 9.215336 m, Colle Aperto 7.280624 m, Beltrami 6.425463 m, Cavagnis 6.904552 m. Sequence experiment 3128.025265 m below gradient threshold but one disconnected junction. Do not replace the baseline.
- Boundary-height extension interpolates Z only on the original ring segment at the measured cross-section endpoint; retains source ring/segment/fraction, excludes missing or conflicting heights. Signed boundary chord is not interior camber. Numerical XY tolerance 1e-5 m and source Z agreement 1e-6 are engineering intersection tolerances, not survey accuracy. Qualification pending.
