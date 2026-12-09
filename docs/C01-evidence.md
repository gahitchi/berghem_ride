# C01 evidence ledger
- Native foundation and Godot integration: https://github.com/gahitchi/berghem_ride/actions/runs/48252362089 (all six jobs passed). Synthetic fixture only, no bike or GPU validation.
- Native numerical evidence: https://github.com/gahitchi/berghem_ride/actions/runs/48247263061 . 120/240/480 Hz freefall y after 0.25 s: 1.68322/1.68833/1.69088; resting y: 0.493757/0.5/0.5. Godot 720 ticks, rest y 0.499999970197678.
- Official DTM archive acquired and hashed: 6ff0d37eb80582a32f3fe0b51ec404f114cdcd76e6d94a5b2868332a0b72f291; 19 ASC tiles, 40,535,755 valid and 7,928,802 NoData samples including overlaps; elevation raw range 204.945 to 628.807, one-unit grid. https://github.com/gahitchi/berghem_ride/actions/runs/48247263132
- Seam audit: 45 pairs, 40,950 shared pairwise samples, zero elevation or mask conflicts. https://github.com/gahitchi/berghem_ride/actions/runs/48250187869
- Lossless mosaic: 7,388 by 8,476, 40,497,949 unique valid cells, 37,806 duplicate valid cells removed; exact decoded sample roundtrip; no CRS assignment. https://github.com/gahitchi/berghem_ride/actions/runs/48252361878
- Official municipal DBGT archive and primary member SHA-256 recorded in data/catalog/bergamo.json. 106 layers, 84 spatial, 457,638 summed feature records; declared EPSG:7791. Regional index survey/update field 2008. https://github.com/gahitchi/berghem_ride/actions/runs/48252361973
- Python: 84 tests passed at 49965d2 (geography job). https://github.com/gahitchi/berghem_ride/actions/runs/48253469856
- Terrain source-specific reference, actual absolute survey accuracy, modern infrastructure change detection, full world compiler and calibrated motorcycle remain open.
