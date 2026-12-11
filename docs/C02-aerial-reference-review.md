# C02 — Aerial and street-level cross-reference

Owner proposed checking roads from above using Google Maps/Earth. Preserve DBGT geometry and DTM heights as distinct candidate sources. This pass registers the municipal 2023 orthophoto native service and its Web Mercator alternative, regional 2024 orthophoto, and potential open street-level/OSM sources in data/catalog/imagery-review.json.

Municipal service description reports 0.10 m ground pixel size, native EPSG:32632, finest cache level ~0.1323 m/pixel, 60 listed raster layers. The native service copyright text names Comune di Bergamo. WMS and WMTS are advertised; WMS capability fetch in the authoring environment failed. No actual imagery inspected or downloaded in this pass. The original acquisition and positional accuracy reports, rights to extraction and derivative assets, and currentness of each feature remain unverified. Pixel spacing is not horizontal accuracy. The service's legacy internal document title conflicts with the endpoint year; verify survey metadata before using as dated truth.

Regional 2024 imagery is MASAF-owned; Geoportale describes viewing via viewer/WMS/WMTS and limits digital extraction of AGEA products to eligible public administrations and commissioned professionals. Obtain explicit applicable rights before any extraction or derivative use. Google policy expressly restricts imagery-based reconstruction and digitization; use ordinary viewing only, no Google-derived geometry, textures, automated extraction or training. A public endpoint is not an open license.

## Review workflow (future integration milestone)

1. Use QGIS or the official viewers for permitted visual comparison. Use local pinned DBGT in EPSG:7791, source-aware transforms to EPSG:32632, and explicit transformation accuracy. Do not equate frames or assign the DTM an inferred CRS.
2. Start with Viale delle Mura and the existing BR-01 200 m preview. Prioritize intersections, road boundaries, lane markings, surface changes, islands and retaining structures. Treat overhead occlusion and acquisition date differences as unknowns. For restricted imagery use only ordinary viewing and investigate mismatches using independently licensed sources; do not persist measurements or digitized features from restricted sources.
3. For imagery with established derivative rights, retain source identity, date, CRS, transformation, pixel scale, accuracy/uncertainty and permitted-use record. Compare independent road boundaries and landmarks, report disagreement without automatically shifting road geometry. Separate observed changes from survey error. Do not infer grade, camber or vertical datum from an overhead photo.
4. Supplement with licensed street-level imagery and attributable OSM vector data, respecting their specific licenses. Keep the software GPL-3.0-only and data licensing separate. No runtime dependency on online imagery.
5. Apply corrections only from admitted evidence, preserve original survey geometry, and perform consolidated geographic/ride checks at the milestone.

No downloads, installations, source geometry changes, or local tests requested. QGIS is an existing open-source GIS approach; no new runtime dependency or code imported.
