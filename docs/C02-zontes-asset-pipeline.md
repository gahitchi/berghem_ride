# C02 motorcycle asset workflow

Owner's Sculta 0.4.6 MCP and Blender 5.3.1 cylinder fixture passed locally; repository receipt records the supplied artifact hashes and independent GLB inspection. The clean PATH workaround prevents uv Python contamination on Arch. No compressed export admission. All new generation takes place below ignored output/ and never overwrites an existing output directory.

Run from repository root:

    python3 tools/build_zontes_brakes.py --out output/zontes-brakes-01

Two Sculta annular visual envelope candidates are generated and both original and Blender round-trip GLBs are checked for metric bounds, centering, inner/outer radius, radial resolution, connected manifold topology (Euler characteristic zero), positive expected volume and render corner normals. Diagnostic topology welding only corrects render normal/UV seams in a copy; no source mesh is silently repaired. Logs and hashes retained on success or failure. New pipeline is not executed here. The cylinder fixture does not establish that the boolean annuli work. Keep failed receipts.

Front 300x4.5 mm and rear 230x4.5 mm are earlier OEM evidence with fitment uncertainty; 180/90 mm bore diameters are aftermarket references. Exact OEM outlines, rotor holes and offsets are not inferred. No full brake disc replica or manufacture intended. The rear 220 mm alternative remains in chassis evidence. No automatic Godot import or physics change.

Open-source discovery: use existing Sculta and Blender rather than adding CAD runtime. build123d (https://github.com/build123d/build123d, Apache-2.0 reported, verify pinned revision before importing) is a useful B-rep fallback for detailed analytic surfaces and STEP. Khronos glTF-Validator (https://github.com/KhronosGroup/glTF-Validator, license and version to be pinned before reuse) can supplement Blender's geometric checks with format conformance. Neither is required or installed here. Existing Meshroom reference remains candidate for bodywork photogrammetry. No third-party model downloaded or proprietary geometry copied.

Next: qualify candidate pipeline on Arch, then use dimensional/source evidence to refine discs and rims, add separate ABS rings/calipers when geometry is established, and gate Godot scene import and wheel attachment independently.
