# C02.6b — Conservative surface composition
Implementation only. No compilation, dependency installation, geometry generation or tests performed. The source-space kernel consumes bounded v1 height surfaces already registered in one local frame. Public CLI only admits a synthetic example; real Bergamo composition remains blocked. Candidate Shapely 2.1.2 and GEOS >=3.10.

## Algorithm
Node terrain and ground-road triangle boundaries into a planar arrangement, then polygonize and constrained-triangulate each face. Every face must be covered by exactly one original terrain triangle and, if inside a ground road, exactly one original road triangle. NoData/hole faces remain unavailable. A road replaces terrain only inside its explicit ground footprint; terrain outside retains its original piecewise planar height. Each new triangle retains original input part/triangle/source/material via the source table. No height fitting, snapping or averaging. Shared nodes must have identical float32 elevation; if they do not, reject the complete composition. Exact original boundary edge incidence and area coverage checks reject unmatched interior edges. Quantized footprints checked for overlap. This is a conservative rejection path, not a reconstruction of actual road transitions. An evidence-supported curb or retaining transition would need its own surface model.
 
Elevated roads are never carved into the ground. Each explicitly elevated input is kept as a separate vertex layer and its minimum vertical gap evaluated over polygon intersections with the base arrangement, reserving 2 mm for quantization. Reject insufficient clearance, missing base coverage and overlapping elevated decks (even potentially valid multi-level decks). This check is not bridge structural reconstruction or vehicle clearance certification. No automatic inference from height difference. No bridge/tunnel support structure added.
 
Budgets: 8192 input triangles, 32768 arrangement faces, 250000 noded line coordinates, 200000 clearance intersection candidates, BRMESH01 payload count limits. This is a bounded patch kernel, not the full city compiler; large source tiles need explicit verified subdivision. Current exact matching deliberately rejects nonconforming seams, and GEOS numerical robustness, final 3D seam/contact behavior, post-quantization geometry and clearance must be independently qualified. No production admission. The synthetic example has flat ground, a flush ground road and a separate elevated deck; no actual Bergamo geometry generated.
 
## Future invocation
```sh
python3 -m geo.surface_composition --synthetic --output output/composed-example
godot --path game res://mesh_viewer.tscn -- /absolute/path/to/output/composed-example
```
The second command requires prior native build/import. Both intentionally unexecuted. The existing diagnostic viewer can consume the result; no motorcycle spawn on it.

## Geographic gate
geo.composition_admission inspects data/catalog/composition-evidence.json against exact source hashes. A populated declaration is not verified evidence and cannot enable composition. Explicitly open: DTM horizontal CRS, both vertical datums, validated transforms, independent accuracy controls, per-feature level evidence, actual road interiors/transitions, rights review. C02 remains unqualified. BR-01 first/last endpoint and continuous physical geometry still unresolved.
