# C02.1 — Canonical diagnostic mesh v1
Implementation started on c02/metric-world-foundation, stacked on C01 design commit d07243f. User requested development without tests for now. C01 remains unmerged; its outstanding target smoke and source repeat are not waived. C02 is unqualified and must not merge before C01 is resolved and C02 qualification completed. No CI/test runs intentionally launched for this revision.
 
## Binary format
All fields little-endian, tightly packed. Header 96 bytes: ASCII BRMESH01 (8), u32 version=1, u32 admission=0 (diagnostic only), u32 vertex count, u32 triangle count, 3 f64 origin east/north/height, 6 f64 local bounds min XYZ/max XYZ. Empty mesh has zero counts and bounds. Vertex 16 bytes: 3 f32 local XYZ, u32 source key. Triangle 20 bytes: 3 u32 vertex indices, u32 material ID (0 unknown only), u32 source key. Limits 65536 vertices and 131072 triangles. V1 supports upward-facing height surfaces only; retaining walls/overhangs need a subsequent format extension. Unknown material is not a tire friction coefficient. Native decoder must independently validate format, bounds, finite values and indices before loading. Python encoding checks quantized representation and rejects local component error above 0.001 source units.

## Terrain tile contract
Only the previously qualified exact mosaic digest and associated receipt accepted in this initial version. Re-encoded mosaics even with identical decoded heights require a separate qualification/admission path. 128x128 owned cells, 129x129 sampled vertices including positive halo; final partial tiles clipped to source extents. Tile indices start at zero from the north-west raster sample. Valid cells need four valid source samples; otherwise record the cell key as unavailable and generate no triangles. Consistent NE-SW diagonal, upward normal. Source keys are global raster row*width+column; triangle keys refer to NW source cell. No resampling, no inferred CRS or vertical datum, no extrapolation and no global float coordinates. Tile origin is NW sample center horizontally and zero height; neighboring tiles retain identical raw Z quantization. Side hashes encode original global sample keys, mask and f64 heights in increasing row/column order, not interpolated values. Compare corresponding full sides with matching sample ranges. No physical world admission.
 
## Invocation once testing resumes
From the repository root with GDAL and NumPy installed, using actual source mosaic and receipt acquired via the existing qualified mosaic pipeline:
```sh
python3 -m geo.terrain_mesh cache/dtm-probe/source-mosaic.tif cache/dtm-probe/mosaic-audit.json --tile-x 23 --tile-y 20 --output output/terrain/dtm-23-20
```
The indices above are illustrative, not verified BR-01 coverage. Manifest is the completion marker, output path must not exist. The original source mosaic is immutable. No download is triggered by compilation. No real tile has been compiled in this development pass.
 
## Deferred
Real-data compile and seam comparisons; native C++ decoder; Jolt mesh and Godot mirror; explicit coordinate/datum admission, real road triangulation qualification and layer composition; test ground and rig. No claim of rendered/colliding/rideable world.

C02.2 road compiler implemented in geo/road_mesh.py; see C02-road-mesh.md. Same BRMESH01 encoding, with per-part source vertex table rather than raster cell keys. Still diagnostic.
