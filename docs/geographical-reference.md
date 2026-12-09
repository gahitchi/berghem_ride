# Geographical reference qualification
- DBGT primary GeoPackage verified: EPSG:7791, RDN2008 / UTM zone 32N; 106 layers, 84 spatial, 457638 records counted across layers.
- DTM ASC has no embedded reference; names end in WGS. Source values and mosaic are preserved. Candidate horizontal CRS: EPSG:32632, EPSG:25832, EPSG:7791. Similar UTM coordinates do not establish which realization the source uses.
- DBGT and DTM source years differ (index survey/update 2008 versus 2013 LiDAR). Spot-height residuals are a consistency diagnostic, not a proof of datum or independent geodetic accuracy. No fitting or vertical conversion is performed.
- Official sources: https://www.dati.gov.it/node/view-dataset/dataset?id=914f9185-f4fc-4087-83da-e15cf91d6548 ; https://epsg.io/7791 ; https://www.cartografia.servizirl.it/arcgis5/rest/services/BaseMap/DBGT_Strato05_Orografia/MapServer/layers (class 050102 spot heights).
- Do not admit terrain into production world coordinates until source-specific horizontal and vertical reference evidence, accuracy/epoch limits and release rights are documented.
- If metadata remains insufficient, request survey documentation from Comune di Bergamo / provider rather than guessing. The original source dates require modern infrastructure change detection separately.

## Residual evidence
Run 48253469944: 95,765 PT_QUO points matched across all candidate frames; EPSG:7791 hypothesis median signed +0.058776, median absolute 0.314080, P95 absolute 16.516289, RMSE 9.463366. Candidate frames are numerically indistinguishable at this scale. The source heights are compared in raw units, not datum-certified metres.
- Classify using original spot-height fields (PT_QUO_SED, PT_QUO_RIL, PT_QUO_SCA, FONTE, SCALA, MD_UPDSTY when present) without reinterpreting unknown codes. Compare PT_QUO_Q to actual geometry Z independently.
- Schema sources: https://www.cartografia.servizirl.it/arcgis5/rest/services/BaseMap/DBGT_Strato05_Orografia/MapServer/layers and https://territorio.comune.bergamo.it/arcgis/rest/services/AtlanteBG/DBT_2k/MapServer/layers . Municipal DBT service declares EPSG:32632; useful corroboration, not proof for the DTM archive.
- Diagnostic 2 km square centred on Piazza Vecchia (9.662792 E, 45.704150 N, source https://www.visitbergamo.net/en/oggetto/piazza-vecchia/), projected into DBGT frame. Not an official Citta Alta boundary or a scope decision. 250 m bins use projected DBGT coordinates; report counts and residual distributions, no geometry changes.
- Ground, bridge, roof, and other spot-height contexts must not be conflated. Preserve original point heights and classify only according to documented source semantics.
