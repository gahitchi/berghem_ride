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
