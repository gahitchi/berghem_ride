# C02 MVP — source-based building presentation

Implement UN_VOL (020101 volumetric unit) extraction in a 75 m engineering-default buffer of the actual road riding bundle, from the exact pinned regional DBGT member. Official live schema: https://www.cartografia.servizirl.it/arcgis5/rest/services/BaseMap/DBGT_Tema0201_Edificato/MapServer/0 (UN_VOL_EX type 01 absolute extrusion elevation, UN_VOL_QE elevation, UN_VOL_POR type 01 ground portion). Historical package mapping and field availability still require verification. Use only explicit ground-supported absolute (01) or relative-height (02) extrusion candidates, report missing/unsupported records, no assumed storey heights. Reuse constrained triangulation and original XYZ base rings; roof envelope at recorded absolute elevation or source boundary elevation plus recorded relative height (not actual roofs), courtyard holes retained, vertical walls with outward winding and hard normals. Whole selected parts, common road origin, bounded batched v2 mesh, feature ranges and source hashes. Uniform provisional color. No facades, roof reconstruction, bridges, walls, terrain or building collision yet. No source geometry distributed.

Local generation after road bundle:
```sh
python3 -m geo.br01_buildings output/mura-ride --dbgt-archive cache/dbgt-probe/bergamo-dbgt.zip
godot --path game res://jolt_bike_viewer.tscn -- "$PWD/output/mura-ride" 4 --lean-assist --road-preview
```
The riding viewer optionally loads the overlay via the native canonical decoder and existing render mesh builder, enforcing same origin, road checksum, bounded payload and source identity. Overlay is presentation only, never registered in the motorcycle collision world. Missing overlay preserves road-only mode. No test/build or real feature counts on this revision; deferred per MVP-first decision. Next add surrounding terrain presentation (separate unresolved registration), source-derived walls and motorcycle appearance.
The second owner-local regional inspection established 445 usable 02/01 records; the game building overlay now uses the same explicit extrusion parser. Integration not yet executed.
