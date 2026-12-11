# C02 — Spatial packaging and linear survey evidence

Optional spatial package from regional inspector --spatial-package. Preserve common local origin, 128 m owner cells, each complete source part stored once, grouped by layer, split at existing canonical limits. Index batch bounding rectangles in all intersected cells; position and triangle topology unchanged, original payload digests retained. No clipping, welding, LOD, collision or fusion. Package-local cells, not globally stable city tile IDs. Current selection <=1200 m per axis; bounded 512 batches/128 MiB encoded. Radius lookup provided for future runtime. Original EL_DIV_EL_DIV_TRA_SG and PALO surveyed XYZ and raw attributes in linear-evidence.json; HTML shows survey lines and pole markers. Parent codes, barrier height/width, pole function and dimensions unresolved; no collision or invented geometry. Godot 4.4.1 MIT mesh APIs reviewed at 49a5bc7b616bd04689a2c89e89bda41f50241464, no third-party code copied. Source fixture added, real archive execution and native streaming not yet qualified.

## Visual runtime prototype

Separate Godot scene res://regional_stream_viewer.tscn accepts the generated stream directory. Native render-only bridge verifies SHA, frame, version and extent without allocating a Jolt world. Runtime independently rebuilds cell membership, verifies payload extents on load, prioritizes nearer batches, and reports budget omissions. Engineering defaults: 180 m load / 240 m retention, 96 resident batches, 32 MiB encoded residency (not actual CPU/GPU usage), at most two synchronous loads per frame. WASD pan, Q/E elevation, PageUp/PageDown zoom. No LOD or asynchronous I/O, no physics or full-world streaming. The existing regional CI workflow now requests the spatial package and adds its synthetic boundary fixture. Native compilation, real-archive generation and Godot execution pending; owner need not run tests now.


## Riding scenery integration

Optional session preparation --stream-visuals packages existing accepted visual overlays, using the existing road frame and source digests. Road and pedestrian remain resident in every mode; buildings also remain resident when facade collision requested. Only other eligible scenery is loaded/evicted; no collision bodies created or removed while riding. Source overlay manifests, road payload identity and session stream manifest digest checked before use, no duplicated visual overlays. Terrain is included only with a successful explicit terrain stage and matching permanent pedestrian mask. Existing accepted overlay batches are preserved whole (spatial granularity may be coarse). Session fails clearly if no eligible scenery; existing resident mode remains available.

Asynchronous disk reads: one low-priority Godot Thread on a separate RefCounted worker, one bounded payload in flight, no shared scene mutation, completed read joined before decoding, stale results discarded, thread joined on scene exit. Main-thread hash verification, mesh decode and node creation limited to one completed result per frame. Pinned Godot 4.4.1 MIT Thread/FileAccess API consulted at 49a5bc7b616bd04689a2c89e89bda41f50241464, no external code copied. 32 MiB resident encoded budget plus one canonical payload in flight, not actual GPU memory. HUD exposes pending/omitted batches; first resume is blocked while pending. Initial scene still starts paused. No dynamic collision streaming or claimed full-city coverage. New pure selection fixture and existing source gates retained; no native/Godot execution or owner test required in this pass.

Integration review: require the actual accepted permanent pedestrian overlay digest, not only its on-disk manifest, before enabling streamed terrain; prime the scenery request after initial chassis presentation so the first resume gate sees pending work. No runtime execution.

## Editor-style regional map inspection

The existing regional inspector exports `map.glb` (actual 3D geometry, importable in Blender), `map.html` (offline 2D layer inspection), and, with `--spatial-package`, the native visual stream directory. These are local generated files and are not committed or redistributed. For a fresh local inspection, from the repository root and with the existing geography venv:

```sh
"$HOME/BergamoRide/toolchain/geo-venv/bin/python" -m geo.dbgt_inspect \
  --dbgt-archive cache/dbgt-probe/bergamo-dbgt.zip \
  --dtm-archive cache/dtm-probe/comune_bergamo_modello_digitale_del_terreno_dtm.zip \
  --assume-numeric-alignment --spatial-package \
  --output output/regional-flyover-01
"$HOME/BergamoRide/toolchain/Godot_v4.4.1-stable_linux.x86_64" \
  --path game res://regional_stream_viewer.tscn -- "$PWD/output/regional-flyover-01/stream"
```

The DTM flags require the exact pinned local archive; omit both flags if only regional DBGT is available. The viewer requires the existing native GDExtension and pinned Godot runtime. A fresh output directory is required. The independent terrain layer has unresolved registration and may obscure roads; it is not the clipped riding overlay.

The viewer starts in free-flight mode. Hold RMB to look, WASD to move relative to view, Q/E for world vertical, Shift for faster movement, Ctrl for precision, mouse wheel to change speed, Tab for the previous overview camera, Home to reset, Esc to release the mouse. Keys 1–6 toggle road, pedestrian, buildings, walls, retaining and terrain layers without changing mesh data or residency. New streamed batches honor layer visibility. The same 180/240 m spatial residency and encoded byte budgets apply. Free flight is bounded around the inspection region, not a claim of whole-city streaming. Headless camera math, speed, layer visibility and scene-load tests have been wired to C02 CI; actual real-data rendering and physical laptop performance are pending.

## Phone-only inspection export

`tools/mobile-map/` implements an independent touch-first offline WebGL2 viewer. The workflow `.github/workflows/c02-mobile-map.yml` acquires the exact DBGT member and optionally the pinned DTM archive, calls the existing regional GLB exporter without a desktop engine, then packages the verified GLB and locally bundled Three.js 0.180.0 into one HTML file. The default regional selection remains the existing 600 x 620 m engineering window near Colle Aperto, with whole source polygons preserved. One merged draw mesh per semantic layer preserves all original triangles and local coordinates; no collision, resampling, geometry fusion, runtime network access or terrain admission. Mobile frame rate, memory and device compatibility have not been tested.

The browser controls are a simultaneous touch joystick and drag-to-look, hold-to-ascend/descend, movement speed and view reset, and independent layer visibility. The CI browser smoke validates offline loading, camera movement, touch buttons and layer controls in a mobile-sized Chrome viewport. This is not an Android device execution receipt.

The existing catalogue records CC BY 4.0 for the two sources. Official metadata rechecked 2026-12-11: [DBGT](https://www.geoportale.regione.lombardia.it/metadati?_detailSheetMetadata_WAR_gptmetadataportlet_identifier=r_lombar%3A0092b7ba-c697-433b-b5f2-9f9d9b8694e3) and [Comune Bergamo DTM](https://www.dati.gov.it/node/view-dataset/dataset?id=914f9185-f4fc-4087-83da-e15cf91d6548). This bounded inspection export includes attribution, source links, exact hashes, modification notice, separate CC BY data terms, GPL viewer source link and Three.js MIT notice. It does not extend production admission or the rights policy to other sources. No binaries or geographic assets in Git. A short-lived attributed CI artifact is published only on successful browser smoke; if DTM acquisition fails, the export explicitly excludes terrain. Source archives remain unredistributed.

On Android, extract the `BergamoRide-mobile-map` artifact ZIP and open `BergamoRide-mobile.html` in a WebGL2-capable browser. If the file manager cannot open HTML, run a loopback-only server in Termux in the extracted directory: `python -m http.server 8765 --bind 127.0.0.1`, then open `http://127.0.0.1:8765/BergamoRide-mobile.html`. Use landscape for more space. No laptop or APK required. First actual source/browser run: 48807845906 (pending at authoring).
