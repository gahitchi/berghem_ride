# C02 — Local map inspection (no Godot or Jolt build required)

Export actual local compiled BR-01 meshes, not a fictional reconstruction or an external basemap. Standard-library Python only for inspection after generation. Reuse canonical BRMESH decoder, source hashes and origin checks. Offline HTML is north-up Canvas2D, independent layer toggles, drag/pan, zoom, fit, scale, named-route guide and roadside points. GLB includes separate named mesh nodes and provisional per-layer material colors, using the original triangle positions/winding and local metric frame. No roadside proxies in GLB; point locations appear in HTML. GLB is glTF 2.0 indexed triangles, Y-up, no rescaling, no external assets, no collision. Blender can import via File > Import > glTF 2.0 and frame all with Home, use Numpad 7 for top view. No new dependencies or external imagery. Review glTF specification https://registry.khronos.org/glTF/specs/2.0/glTF-2.0.html and existing canonical decoder rather than introducing a GIS runtime.

From repo:
```sh
python3 -m geo.br01_inspect output/br01-session-01/ride --output output/br01-session-01/inspection
xdg-open output/br01-session-01/inspection/map.html
```
If no prepared session exists, first use the documented geo environment and cached source data to run `python3 tools/br01_session.py prepare output/br01-session-01`. A partial session with valid ride bundle can be inspected even if optional overlay stages failed; missing/rejected layers explicitly reported. Optional terrain only when an existing pinned mosaic and receipt are available with explicit registration hypothesis. Existing session files are never overwritten. Actual survey files and exports stay local; redistribution rights unresolved.

Current coverage remains the bounded first 200 m named Viale delle Mura selection, plus nearby selected source polygons where generated. It is not complete Città Alta. No gameplay or geographic admission claimed. Test fixture added for exact GLB vertex export, omission reporting and no overwrite. Runtime browser/Blender and actual map export not exercised at authoring. Environmental collision deferred to next integration batch.
