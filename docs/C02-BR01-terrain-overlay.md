# C02 MVP — visual terrain surround

Add an optional bounded DTM surround in the real-road riding scene. Reuse the pinned municipal lossless mosaic and canonical 128-cell tile compiler. Preserve original grid, heights, NoData and NE–SW triangle topology outside the road mask. Where terrain intersects road footprint plus a 2 cm visual clearance, clip the existing triangle in XY and interpolate newly introduced boundary vertices on the original triangle plane; retain source-cell identity. No road movement, smoothing, vertical fitting, or replacement of original source samples. Reuse constrained triangulation and check the serialized visual terrain for positive road overlap. Empty tiles explicitly recorded. Tile batches share the road origin. Default 100 m selection extent around road bounding box; full intersecting tiles retained. Both radius and clearance are engineering defaults, not survey facts.

Important: the DTM frame and vertical datum remain unresolved. Numeric identity with the DBGT road coordinate system is a deliberate, explicitly opt-in visualization hypothesis, not a verified transformation. Raw elevations are unchanged, so discontinuities or visible gaps may remain. No terrain collision or physical fusion. Road remains sole motorcycle contact surface. Buildings remain visual-only. The viewer now shares one bounded overlay loader for both kinds; add procedural sky and ambient light to road mode. Synthetic station appearance unchanged.

Local generation after building the road bundle and pinned mosaic:
```sh
python3 -m geo.br01_terrain_overlay output/mura-ride cache/dtm-probe/source-mosaic.tif cache/dtm-probe/mosaic-audit.json --assume-numeric-alignment
godot --path game res://jolt_bike_viewer.tscn -- "$PWD/output/mura-ride" 4 --lean-assist --road-preview --terrain-preview
```
Requires rebuilt native extension, pinned data and existing geo dependencies. Generated data stays local; no new dataset distributed. Neither generation, compilation, rendering nor tests executed on this revision by design (MVP-first). Full city coverage, road-side transition geometry, wall and building collision, true coordinate registration and rideability still pending.
