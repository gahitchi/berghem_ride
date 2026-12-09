# C02.6d — Geographical admission evidence and road-only seam audit
Review date: 2026-12-09. Implementation and public documentation review only. No tests, builds, data downloads, or real geometry generation.

## Verified documentary evidence
- Municipal DTM catalogue: https://www.dati.gov.it/node/view-dataset/dataset?id=914f9185-f4fc-4087-83da-e15cf91d6548 . Municipal 2013 LiDAR, 1 m spacing, CC BY 4.0. Does not declare original CRS, vertical datum or survey accuracy. Regional API could not be opened during this review; earlier pinned archive receipt remains the byte identity evidence.
- Regional DBGT series: https://geodati.gov.it/geoportale/visualizzazione-metadati/scheda-metadati?metadataid=r_lombar:0092b7ba-c697-433b-b5f2-9f9d9b8694e3 . Metadata 2026-11-13, RDN2008/UTM32N, CC BY 4.0. Series-level positional accuracy field 4 m; not a Bergamo-specific measured error or evidence of sub-metre accuracy. No explicit vertical datum in this record.
- Regional AC_VEI live service: https://www.cartografia.servizirl.it/arcgis5/rest/services/BaseMap/DBGT_Viste/MapServer/840?f=pjson . Class 010101, XYZ polygon, EPSG:7791, separate code/description fields for surface, level, structural setting and zone. These field definitions have null domains; service metadata does not establish historical pinned-package code meanings. XY/Z tolerance 0.001 is database topology tolerance, not survey accuracy. No vertical CRS declared. No join to original local FIDs verified.
- Dataset licence declarations recorded separately from complete release review. Preserve attribution, source/date/hash and modifications. Do not assign GPL to third-party geographic data.

Machine-readable observations in data/catalog/geographic-admission-sources.json. Existing composition evidence gate stays closed: a catalogue description cannot supply the missing CRS or height reference. Regional 5 m DTM is a candidate comparison source; because it uses DBGT in parts of the region, it cannot automatically count as independent validation. Published 2016 Citta Alta mobile-mapping study is a further lead only, no underlying point cloud or licence acquired.

## Road-only seam qualification path
Implement geo.road_seams for original compiled AC_VEI parts. Independently validate canonical boundary incidence and original source vertex table, preserve code/label field values without interpretation, find exact shared XY boundary segments in local float64 coordinates, measure raw endpoint height discrepancies and predicted common-origin float32 boundary gaps. For linear boundary segments, the maximum difference occurs at overlap endpoints. Positive-area polygon overlaps remain unresolved, point contacts do not establish road connectivity. Emit candidate adjacency graph, part/segment identities, source and payload hashes, and length by status. No snapping, height adjustment, road-material coefficients, or automatic level admission. The 1 mm numerical budget is not a physical seam acceptance threshold. Near-but-not-identical edges remain unconnected, not bridged. No terrain dependency for this diagnostic. Does not yet reconcile split/overlapping levels, compile interior breaklines, or establish continuous native wheel contact.

Future usage (not executed):
```sh
python3 -m geo.road_seams --part output/road-part-A --part output/road-part-B --output output/road-seams.json
```
Use actual original mesh directories, not rebased collection parts. Pinned Shapely candidate required. Bound 512 parts, 100000 boundary segments, 500000 pair checks, 128 MiB input, 100000 output rows. No source download or modification. Exact candidate graph is not an admitted route. Real road-only collision integration remains conditional on actual compiled geometry and seam qualification.

## Remaining blockers
Official original DTM CRS and vertical datum; DBGT height reference; independent controls; old-package code domains and feature level evidence; current surface verification; road interiors and actual seams; route endpoints; full redistribution review. No claims of completed BR-01 or C02. Tests remain deferred.
