# Cycle 08 · Viale delle Mura

**Awaiting owner visual review.** The 1,697.14 m mapped section runs from Porta Sant’Agostino to Colle Aperto. Cycle 07 remains the accepted MVP baseline at `f335ad8`. Cycle 06 remains at `cde9c12`. No new riding surface or San Vigilio development.

## Ride and review on the prepared laptop

```bash
cd ~/BergamoRide/repo
__NV_PRIME_RENDER_OFFLOAD=1 __VK_LAYER_NV_optimus=NVIDIA_only python -B -m tools.c04.ride_session launch output/cycle08/owner-review --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64 --dynamics-candidate --start mura-east
xdg-open output/cycle08/qualification/index.html
```

Omit `--start mura-east` to ride from Funicolare through the gate. Other existing starts include `cento-piane`, `san-giacomo`, `santa-grata` and `san-giovanni`. To launch Cycle 07, replace the package with `output/cycle07/review`.

Keep the ignored output tree, including `output/cycle08/review`, the parent packages and the existing Godot and Jolt toolchain. The owner package uses links to immutable payloads. Its Cycle 08 content totals about 82 MiB. Git contains the authoring tools, documentation and [qualification hashes and measurements](../data/receipts/c04-primary/cycle08-review.json). The generated scenes and [local gallery](../output/cycle08/qualification/index.html) live on the laptop.

## Evidence and limits

* **Walls and street.** Retain 6,310 earlier wall faces from the [mapped Mura belts and pavement edges](C04-mura-reconstruction.md). Reuse the mapped bastion returns, capped parapets and stone kerbs. Apply the scanned masonry and add a stone cordon from the exported battered faces. Sample the DTM and existing support independently for 1,086 m of uphill retaining sections, with 438 m of additional stone footing at sharp slopes. These are model lengths. Wall heights, joints, batter and coping are approximate. There are visible material transitions and abrupt banks, especially near San Giovanni.
* **San Giacomo.** DBGT masonry 42 and spots 5320 and 12560 anchor the two threshold axes and levels. The outer elevation has paired columns, an attic relief and obelisks. The inner face has three vaults. EL_STR 2803 guides the curved visual bridge within the AC_PED 1035 approach. The arch profiles, steps, lion and bridge slope beyond the controls are inferred. Some lower arches are occluded by the retained grade. Keep the existing central clearance and collision restrictions. The bridge and side openings are scenery. [Visit Bergamo describes the bridge and palace setting](https://www.visitbergamo.net/oggetto/11/).
* **Colle Aperto.** Sant’Alessandro uses the six existing jambs on each side of the mapped three-passage shell. The rustication, attic, gallery and adjacent Marianna frontage are estimates. The Adalberto tower uses UN_VOL 26619. DBGT masonry 54 covers a larger complex, so the existing OSM outline remains the gate control. Side passage levels and storefront finishes remain uncertain. [Western gate context](https://www.visitbergamo.net/oggetto/porta-santalessandro/).
* **Buildings and gardens.** 315 dressed edges across 122 volumes, 540 shutter arrays, 487 mapped trees and 28 replacement arrival trees, 338 planting clusters, 16 lamps and eight benches. The [regional palace inventory](https://www.lombardiabeniculturali.it/architetture/schede/BG020-00510/) and [historic photograph](https://commons.wikimedia.org/wiki/File:Bergamo_-_Citt%C3%A0_Alta_-_Via_S._Giacomo_e_Palazzo_Medolago.jpg) informed the five-bay return, balcony, clock and attic on UN_VOL 17923. Reliefs and statues are simplified. Secondary windows, roof pitches, lamp positions, tree heights and planting are inferred. Some roadside walls and background volumes remain plain toward the junction.
* **Panorama.** Retain the lower-city DTM and building volumes. Detail the Torre dei Caduti clock on 7198 and add a belfry and cupola at 7092 and 3111 near [Sant’Alessandro in Colonna](https://www.visitbergamo.net/oggetto/chiesa-di-santalessandro-in-colonna/). Landmark identification for the latter pair is provisional. The lower city remains low-detail, especially rooflines, haze and streets. Open views and shadowing vary with the existing tree locations.

The source stack is Regione Lombardia DBGT and Comune di Bergamo DTM, CC BY 4.0, with [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) under ODbL. AGEA 2024 imagery was used for visual cross-checks. The Cycle 06 and 07 kit supplies Geometry Nodes louvres, leaf sprays, Poly Haven CC0 Castle Wall Variation and Asphalt 02. Paving uses the existing generated cobbles. Keep the parent attribution and material receipts. The authoring pass reused GEOS, Shapely 2.1.2 and [trimesh](https://trimesh.org/trimesh.visual.texture.html) 4.11.1. Sparse photographs supported camera matching in Blender 5.3.1. No photogrammetric mesh or photographic texture was imported.

The gallery pairs 18 street and 18 rider viewpoints, six detail views and three fitted views in both packages. The 4:3 photo panels crop the 16:9 renders horizontally. Residuals at 800 × 600 are 8.4 px for [San Giacomo outside](https://commons.wikimedia.org/wiki/File:019BergamoPortaSGiacomo.JPG), 16.6 px for [inside](https://commons.wikimedia.org/wiki/File:023BergamoPortaSGiacomo.JPG) and 21.1 px for [Sant’Alessandro](https://commons.wikimedia.org/wiki/File:750BergamoPtaSAlessandro.jpg). These measure agreement with selected controls only. Reference files 0 and 4–8 are by MarkusMark, public domain, including the [avenue view](https://commons.wikimedia.org/wiki/File:077BergamoVialeMura.JPG). Files 1–3 are by Geobia, [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/). File 9 is a public-domain historical postcard, author unknown. The receipt gives exact URLs and digests. Images stay local.

## Qualification · 17 December 2026

All 13 native meshes and probe sets, route, starts, Scan 02 and motorcycle dynamics are unchanged. The original 26,112 chassis faces remain an exact prefix. The additional 8,442 vertical faces are at least 3.435 m from the mapped axis. The eight changed presentations match the source ground triangles after export. An intermediate roof cap shared vertices with the Colle Aperto shell. The corrected export uses an independent copy and compares against a freshly loaded original. Use only `owner-review`, `ride` and `qualification` for acceptance evidence.

The Godot smoke passed 223,266 samples with zero misses and passed powered departure, brake, pause and restart checks. All five C04 ground tests passed. The continuous native Road Response ride matched the original trace byte for byte, with both tyres supported for 630,194 counted ticks, five restarts and destination stop at 4,754.87 m. The existing route beyond the junction was exercised for regression only.

**The strict impact gate failed one of six probes.** At 4.5 m/s the chassis travelled less at 60, 385, 515, 1,035 and 1,125 m. At 1,360 m both builds reached 3.913 m. The nearest new face is 4.335 m from the axis and the original bank rises 0.94 m from offsets 4.4 to 4.6 m. Separate 6 and 8 m/s checks reduced travel from 4.364 to 4.042 m and from 4.486 to 4.194 m. The strict result remains open. No threshold or road change was made.

Godot 4.4.1 Forward+ Vulkan on the RTX 4050 Laptop GPU, 1920 × 1080 uncapped. The replays share camera transforms, lighting, 90 warmup frames and 9,371 telemetry poses with physics paused. Peak memory is the engine's video allocation.

| Workload | FPS | Mean ms | p95 ms | Peak MiB |
|---|---:|---:|---:|---:|
| Cycle 07 cockpit | 534.5 | 1.87 | 2.93 | 647.3 |
| Cycle 08 cockpit | 253.5 | 3.94 | 5.22 | 837.4 |
| Cycle 08 powered launch at mura-east | 217.7 | 4.59 | 6.07 | 847.4 |

The powered test covered 6.70 m in 300 frames with the HUD and four native ticks per frame. Godot logged an ObjectDB leak warning on exit. A verbose diagnostic did not reproduce it. The [continuous video](../output/cycle08/qualification/film/ride.mp4) is a silent 720p chase replay of the native ride at 10 Hz. Wheel phase is integrated from telemetry. The movie and timing runs are separate.

## Rebuild on the prepared laptop

Use a fresh destination below `output/cycle08`. Keep the local `refs` and `cameras` folders. To recreate missing camera fits with the original references, run `PATH=/usr/bin:/bin blender -b -t 4 --factory-startup --python-exit-code 1 --python tools/c04/viale_blender.py -- --mura output/cycle08/cameras` in the repository. The local review reuses the first bake's unmodified wall, vegetation, building and floor batches. A fresh build creates all batches.

```bash
cd ~/BergamoRide/repo
export PYTHONPATH="$PWD:$PWD/output/c04-terrain-20261212/deps"
geo="$(realpath ../toolchain/geo-venv/bin)/python"
pkg="output/cycle08/check-$(date +%Y%m%d-%H%M%S)"
"$geo" -B -m tools.c04.mura "$pkg" > "$pkg.log" 2>&1
python -B -m tools.c04.ride_session launch "$pkg" --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64 --dynamics-candidate --headless-smoke > "$pkg-smoke.log" 2>&1
"$geo" -B -m tools.c04.funicolare_ride "$pkg" "$pkg-ride"
"$geo" -B -m tools.c04.viale_impacts "$pkg" "$pkg-ride/impacts.json" --mura
```

The last command writes the measured impacts before exiting nonzero on the unresolved probe. The evidence collector records that failure. To collect the graphics evidence separately, use the same shell and paths.

```bash
bash tools/c04/mura_capture.sh "$pkg-gallery" "$pkg" "$pkg-ride"
"$geo" -B -m tools.c04.mura_receipt "$pkg" "$pkg-ride" "$pkg-gallery" "$pkg-receipt.json"
```
