# C01 source admission and remaining evidence
Software foundation and acquisition are separate from production data admission.
- DBGT primary horizontal CRS is declared EPSG:7791. DTM CRS remains unresolved; candidate EPSG:32632 is supported by WGS tile names and municipal map service conventions, not a source-specific geodetic declaration.
- Municipal survey control network uses EPSG:32632 and exposes horizontal coordinates only (no Z). It cannot establish the LiDAR height datum: https://territorio.comune.bergamo.it/arcgis/rest/services/AtlanteBG/ReteTopografica_com/MapServer/1
- Municipal district layer dated 2018: https://territorio.comune.bergamo.it/arcgis/rest/services/AtlanteBG/AAA_ConfineQuartieri2018/MapServer/0 . Inspect Citta Alta by official name; do not assume the administrative district equals the final rideable map boundary. Query for local evaluation, do not redistribute source geometry without rights review.
- Municipal 2023 orthophoto service reports 0.10 m source pixel size: https://territorio.comune.bergamo.it/arcgis/rest/services/AtlanteBG/Ortofoto2023_CGR/MapServer . Candidate visual change-detection reference; resolution is not positional accuracy, and copyright/reuse rights remain unverified. No imagery downloaded.
- Regional cartographic archive explains the official request route for LiDAR survey material and 2024 orthophotos: https://www.geoportale.regione.lombardia.it/consultazione-e-distribuzione . Regional SIT contact published at https://www.regione.lombardia.it/ambiente-e-territorio/infrastruttura-dati-territoriali-idt/idt-infrastruttura-dati-territoriali . No request has been sent.

## Outstanding source-specific information to request
Identify dataset j5ii-5h6k, DTM_ComBG.zip, survey 2013, SHA-256 6ff0d37eb80582a32f3fe0b51ec404f114cdcd76e6d94a5b2868332a0b72f291.
Request exact horizontal CRS and coordinate epoch, vertical datum and geoid model, elevation units, survey acquisition date and accuracy report, ground classification/interpolation method and whether bridge decks or tunnel openings are preserved; any newer municipal DTM or vector revisions and their reuse terms. Request documentation, not personal measurements. Until evidence is available do not mark production admission, even if residual statistics are favorable.

See [C02 aerial and street-level cross-reference](C02-aerial-reference-review.md) and data/catalog/imagery-review.json for native UTM municipal imagery metadata, newer regional imagery and explicit permitted-use gates. No imagery admitted.
