# Cycle 07 · Viale Vittorio Emanuele II

**Owner accepted as the MVP environmental baseline on 17 December 2026.** Keep Cycle 06 at `cde9c12` and `output/cycle06/accepted`. Cycle 07 runs from `output/cycle07/review` on `environment/cycle07-viale-vittorio-emanuele`. Its manifest starts with `be04d98f`. Preserve checkpoint `f335ad8053ee9f9af3926c8b63ccb5dc3be3c126` and the earlier landmarks package. [Cycle 08](C04-cycle08-mura.md) uses a separate branch and scene delta.

## Run on the laptop

```bash
cd ~/BergamoRide/repo
__NV_PRIME_RENDER_OFFLOAD=1 __VK_LAYER_NV_optimus=NVIDIA_only python -B -m tools.c04.ride_session launch output/cycle07/review --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64 --dynamics-candidate
```

Open [the local comparison](../output/cycle07/evidence/index.html) with `xdg-open output/cycle07/evidence/index.html`. It includes ten matched street and cockpit pairs, two photograph comparisons and [the continuous ride](../output/cycle07/evidence/film/ride.mp4). Preserve the ignored output tree, pinned native extension and parent toolchain. A Git checkout alone lacks the licensed inputs and generated scenes.

## Design and evidence

Limit the pass to the existing first route feature, from the end of the detailed lower station block to the outer and inner faces of Porta Sant’Agostino. Preserve the 13 ground payloads, starts, tyre classes and the accepted closure geometry. The new visuals supplement the old surveyed shells. Replace only obsolete repeated windows and crowns in the working section. Add visible wall and post faces through the existing chassis mesh. No new playable ground. Reuse the proven GEOS/trimesh workflow and Blender templates. Roof reconstruction from point returns remains inappropriate for the bare-earth model.

* D0. The municipal DBGT plan, AGEA 2024 orthophoto and 2013 terrain constrain the avenue. UN_VOL 2136 and 22676 trace the arcaded terrace under 1465 at Villa Leidi. The [regional inventory](https://www.lombardiabeniculturali.it/architetture/schede/BG020-00515/) supplies two architectural views. The [secondary location](https://it.wikipedia.org/wiki/Villa_Leidi) falls in 1465. The upper block lacks complete ground coverage, so use its footprint as background only. For the gate, use MN_MAU 22 and [regional record BG020-00659](https://www.lombardiabeniculturali.it/architetture/schede/BG020-00659/), compared with [Commons views](https://commons.wikimedia.org/wiki/Category:Porta_Sant%27Agostino_(Bergamo)). No photographic pixels in runtime materials. Sparse, mixed-epoch photographs support perspective comparisons only.
* D1. Preserve every existing support triangle. Derive roadside bases from that mesh. Compare serialized ground face multisets before and after the surface change. Keep the existing 5.2 m gate clearance even where the apparent width in the photograph differs.
* D2. Separate the lower residential façades, stone loggia and terraced villa, garden walls, upper street and gate. Reuse the station's metric components, masked leaf sprays, editable shutter array and scanned masonry. Add [Asphalt 02](https://polyhaven.com/a/asphalt_02) by Rob Tuytel, CC0, 3 m repeat. Keep original photo credits and map hashes with the local references.
* D3–D5. Compare complete native telemetry against Road Response, render matched views and measure the same route on the laptop. Stop at this gate for owner review. Independent survey accuracy and expansion stay open.

## Reconstruction

The station remains the lower anchor. The first detailed avenue trees start beyond 92 m, resurfacing beyond 95 m and residential edges beyond 103 m. The final gate opens at 777.36 m and ends at 801.37 m. The models add seven loadable GLBs, each under the existing 12 MiB limit, with 520,809 triangles in total. The loader still accepts the original packages without those fields.

| Evidence | Implemented | Remaining uncertainty |
|---|---|---|
| DBGT UN_VOL shells and AGEA aerial | 117 edges on 36 volumes, door and garage variants, balconies, stone sills, eaves, seven hipped caps | Inferred window cadence, shutter colours and roof pitches. Many secondary shells remain flat. The junction near 535 m exposes simplified distant buildings. |
| Villa Leidi, [regional photograph](https://www.lombardiabeniculturali.it/architetture/schede/BG020-00515/) | Five gridded arches, stepped return, terrace piers, pergola and planted base | Mixed survey and photo controls. Elevated fitted view, 22.3 px RMS at 768 × 576. Roadside sightlines, pergola, plinth and absolute levels remain uncertain. |
| Porta Sant’Agostino, [Geobia on Commons](https://commons.wikimedia.org/wiki/File:631BergamoPtaSAgostino.jpg), [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0/) | Rustication, cornice, relief, vault finish, flanking walls, pendant, signs and guide posts | 16.6 px RMS at 800 × 600. The centre span stays wider than pictured. Relief, arch proportions, weathering and city side are approximate. The right parapet follows the existing bank, compressing the footway. |
| ALBERO, FIL_AL, road and pedestrian plan, existing ground | 146 replacement trees, 52 planting clusters, sloping masonry, coping, iron rails, kerbs, crossing and suspended lighting | Individual trees use mapped positions. Species, plant size, garden entrances, wall profiles, crossing station and lamp spacing are inferred. Some bank transitions are abrupt, and asphalt cracks repeat. |

The photo fits constrain appearance only. They do not measure registration or establish the true camera locations. No reconstruction from dense imagery. The two photographs stay local for comparison. [Poly Haven CC0](https://polyhaven.com/license) covers Rob Tuytel’s Asphalt 02 diffuse, normal and ARM maps and the existing Castle Wall Variation stone. All image hashes are in the [receipt](../data/receipts/c04-primary/cycle07-review.json). Preserve the parent credits for Regione Lombardia DBGT, Comune di Bergamo DTM, AGEA 2024 and OpenStreetMap contributors.

## Reusable workflow

1. Keep the accepted manifest pinned. Stage a fresh delta with links to unchanged payloads. Validate survey IDs and recover wall pairs directly from the serialized shells. Reject shared walls and omit custom landmarks from automatic dressing.
2. Fit external photographic backgrounds in headless Blender. Review the saved controls and residuals. Use the same axis conversion in Godot. Reuse Cycle 06's editable Geometry Nodes louvres, exported 488 times on nearby shutters. Keep sparse references out of runtime textures.
3. Build in right, up and outward metres with ArchitectureKit. Use the existing GEOS subdivision and [trimesh](https://github.com/mikedh/trimesh) 4.11.1. Drape paint on the exact floor, classify the sloping collar separately and check the full face multiset after GLB export. Export selected vertical faces of the visible walls, tree trunks, posts and gates through the existing chassis mesh.
4. Bind matched renders, continuous native results, impact probes and timing logs to the manifest. Keep every generated package in a fresh directory. Reuse the existing camera fit in `output/cycle07/cameras` for direct comparisons.

## Qualification on 17 December 2026

Godot 4.4.1 Forward+ Vulkan, RTX 4050 Laptop GPU, 1920 × 1080, VSync off. Peak memory is the engine’s video allocation. The replay uses the same camera transforms, lighting and 90 warmup frames in both builds. A separate departure benchmark advances four 240 Hz native ticks per rendered frame with the HUD and keyboard input path active. These are throughput measurements with different workloads.

| Workload | Frames | FPS | Mean ms | p95 ms | Peak MiB |
|---|---:|---:|---:|---:|---:|
| Accepted Cycle 06, 0–810 m cockpit replay | 4,498 | 633.5 | 1.58 | 2.21 | 532.4 |
| Cycle 07, 0–810 m cockpit replay | 4,498 | 293.2 | 3.41 | 4.20 | 647.3 |
| Cycle 07, powered departure over 6.91 m | 300 | 279.6 | 3.58 | 3.85 | 656.9 |

The 13 native ground meshes and probes, road geometry, spawn and review starts match the previous ride. All three modified visual floor files preserved their serialized face multisets. The Godot smoke found zero misses across 223,266 samples, with launch, braking, pause and restart checks passing. Five C04 ground tests passed. The native Road Response run matched the baseline trace byte for byte, including five hill restarts and 630,194 counted ticks with both tyres supported. Destination stop at 4,754.87 m. The existing route beyond the gate was exercised solely for regression.

All 20,544 Cycle 06 chassis faces remain. The 5,568 new faces have a minimum projected separation of 2.948 m from the route. Six 4.5 m/s outward tests showed reduced chassis travel at the wall, gate, tree, lamp, parapet and bollard. The parapet case went from 16.08 m to 4.47 m. These are sampled impacts. Kerbs are visual, side passage clearances and arbitrary impacts remain unqualified.

Use only `output/cycle07/evidence` for the final matched set. The earlier `qualification` movie has a replay-only wheel orientation error. The final film uses the native wheel centres and steering with the Jolt model axle convention. Spin phase is integrated from 10 Hz samples. The video is a silent 720p chase replay of the native run through the gate. The full-route simulation and graphics timings were recorded separately.

## Reproduction on the prepared laptop

The pinned inputs, `output/cycle06/model.json`, `output/cycle07/refs`, headless Blender fits and built Jolt runner must remain available. The saved study from `217a76b` is still in `output/cycle07/landmarks`. In a fresh stage, generate the photo fit with `PATH=/usr/bin:/bin blender -b -t 4 --factory-startup --python-exit-code 1 --python tools/c04/viale_blender.py -- output/cycle07/cameras` only if that folder is absent. Use a new suffix for each generation.

```bash
cd ~/BergamoRide/repo
set -eu
root=output/cycle07
name="check-$(date +%Y%m%d-%H%M%S)"
pkg="$root/$name"
export PYTHONPATH="$PWD:$PWD/output/c04-terrain-20261212/deps"
geo="$(realpath ../toolchain/geo-venv/bin)/python"
"$geo" -B -m tools.c04.viale "$pkg" > "$pkg.log" 2>&1
python -B -m tools.c04.ride_session launch "$pkg" --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64 --dynamics-candidate --headless-smoke > "$pkg-smoke.log" 2>&1
"$geo" -B -m tools.c04.funicolare_ride "$pkg" "$pkg-native"
"$geo" -B -m tools.c04.viale_impacts "$pkg" "$pkg-native/impacts.json"
bash tools/c04/viale_capture.sh "$pkg-evidence" "$pkg" "$pkg-native"
"$geo" -B -m tools.c04.viale_receipt "$pkg" "$pkg-native" "$pkg-evidence" "$pkg-receipt.json"
```
