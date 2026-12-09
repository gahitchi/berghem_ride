# Geographical reference qualification
- DBGT primary GeoPackage verified: EPSG:7791, RDN2008 / UTM zone 32N; 106 layers, 84 spatial, 457638 records counted across layers.
- DTM ASC has no embedded reference; names end in WGS. Source values and mosaic are preserved. Candidate horizontal CRS: EPSG:32632, EPSG:25832, EPSG:7791. Similar UTM coordinates do not establish which realization the source uses.
- DBGT and DTM source years differ (index survey/update 2008 versus 2013 LiDAR). Spot-height residuals are a consistency diagnostic, not a proof of datum or independent geodetic accuracy. No fitting or vertical conversion is performed.
- Official sources: https://www.dati.gov.it/node/view-dataset/dataset?id=914f9185-f4fc-4087-83da-e15cf91d6548 ; https://epsg.io/7791 ; https://www.cartografia.servizirl.it/arcgis5/rest/services/BaseMap/DBGT_Strato05_Orografia/MapServer/layers (class 050102 spot heights).
- Do not admit terrain into production world coordinates until source-specific horizontal and vertical reference evidence, accuracy/epoch limits and release rights are documented.
- If metadata remains insufficient, request survey documentation from Comune di Bergamo / provider rather than guessing. The original source dates require modern infrastructure change detection separately.
