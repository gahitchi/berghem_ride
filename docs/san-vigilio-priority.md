# San Vigilio priority corridor
User priority, 2026-12-09: road leading to San Vigilio Belvedere passing Castello di San Vigilio. Include Via San Vigilio climb, church junction, Via al Castello and castle approach, Belvedere area near Via San Vigilio civici 31–56. Via Cavagnis is adjacent context. Exact intended traversal/parking endpoint remains to confirm; do not imply the castle park path is a public motor road. Preserve physically accessible areas independently of legal restrictions as previously agreed.
- Named street source: https://territorio.comune.bergamo.it/arcgis/rest/services/SiCo/AreePredefinite_ArchiWeb/MapServer/2 (EPSG:32632, HasZ true; query named polylines).
- Road element source: https://territorio.comune.bergamo.it/arcgis/rest/services/AtlanteBG/CatastoStrade/MapServer/3 (XYZ, surface and structure categories).
- Castle landmark: https://www.visitbergamo.net/en/oggetto/s-vigilio-castle/ (45.708436 N, 9.650390 E).
- Current works: https://bergamo2030.it/cantiere/interventi-di-riqualificazione-di-citta-alta/ : 2026-09-28 through scheduled 2027-01-15, Via al Castello near civici 2–3 and park parking near 8, Via Cavagnis parking, Belvedere parking between civici 56 and 31. Temporary legal restrictions do not define permanent physical geometry. Finished pavement and any changed cross-sections need updated evidence.
- Qualification priorities: true horizontal alignment, grade and vertical curvature; road edges/width, camber and crossfall; actual surface transitions, walls/curbs, tight bends, physical connectivity, elevation separation, view corridors. Preserve source 3D road geometry independently of terrain; never flatten it to DTM or fabricate crossfall. Compare against source-specific control data before assigning numerical accuracy limits. User's preference makes this a priority vertical-slice candidate; it does not remove any Citta Alta scope. Confirm boundary extent from actual geometry; if outside district, include corridor separately rather than clipping.
- Raw geometry is not distributed in repo; source and reuse rights review remain required. No claim of road simulation or gameplay yet.

## User-confirmed primary route (supersedes narrower corridor)
1. Lower station of the Città Alta funicular, Viale Vittorio Emanuele II (roadside start).
2. Viale Vittorio Emanuele II uphill to Porta Sant'Agostino.
3. Entire Viale delle Mura, through to the Colle Aperto end.
4. Via Costantino Beltrami.
5. Entire Via Felice Cavagnis.
6. Via San Vigilio; previous castle and belvedere priority retained as end-area context.
This is an ordered point-to-point route, not a closed circuit, and must not be rerouted through shortcuts. Exact terminal point on Via San Vigilio is not yet fixed. Verify actual intervening junctions, clip only the starting approach as needed, and retain entire named Mura/Cavagnis roads. Do not equate complete named street lengths to ridden length. Source reference https://www.tourguidebergamo.it/en/useful-info/ ; https://www.castrumcapelle.org/dove-siamo ; https://www.unibg.it/ateneo/chi-siamo/sedi/salvecchio .
Previous live audit 48267009234: Via San Vigilio 1030.214 m and Via al Castello 246.198 m stored horizontal lengths; all Z samples zero. Felice Cavagnis actual name VIA CAVAGNIS FELICE, code 17802. Named layer is horizontal evidence only unless usable source heights independently verified. Use municipal road-element geometry and DBGT road surfaces for elevation and cross-section validation.
