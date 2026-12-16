# Cycle 06 · Funicolare Bassa · visually accepted

Branch `environment/cycle06-funicolare-bassa` from `2b5c4f0`. Owner visually accepted the station on 16 December 2026. Preserve it as the reference for the next corridor. [Receipt](../data/receipts/c04-primary/cycle06-checkpoint.json).

The accepted package is `output/cycle06/accepted`, derived from `output/cycle06/review`. Keep the entire ignored cycle06 tree, including candidate (shared distant terrain), and `output/environment-realism-01/retained-branches` (shared assets). Launch from this checkout on the laptop with the installed extension.

```bash
cd ~/BergamoRide/repo
__NV_PRIME_RENDER_OFFLOAD=1 __VK_LAYER_NV_optimus=NVIDIA_only python -B -m tools.c04.ride_session launch output/cycle06/accepted --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64 --dynamics-candidate
```

DBGT 24961, 24610, 16260 and 7626 constrain the footprints and relative heights. The entrance datum, shop wing details, garage, pavement finishes, opposite bays, wall profile and furniture are provisional. The planter encloses an existing bank protrusion. The stairs are compressed behind a non-rideable threshold. No COLMAP solve. AGEA 2024 aerial and 2013 DTM are references, without independent position or height acceptance.

Blender 5.3.1 camera and Geometry Nodes source, match.blend, model.json, refs and author.sh are under tools/c04 or output/cycle06. The eight-point fit mixes surveyed and estimated controls. Review-only [TPL exterior p6](https://www.agenziatplbergamo.it/images/documents/Consult_beni/Relazione-ex-Mis2.6_DelART-49_20190424-All-1_r0-s.pdf#page=6) and [Commons entrance photographs](https://commons.wikimedia.org/wiki/Category:Bergamo_Citt%C3%A0_Alta_Funicular_-_Lower_station) stay local. [Poly Haven Castle Wall Variation](https://polyhaven.com/a/castle_wall_varriation) CC0 1K JPG diffuse, nor_gl and arm are pinned. Other textures use the project's library, procedural foliage and Noto Sans signs. DBGT Regione Lombardia and AGEA imagery credited under CC BY 4.0. Preserve parent attribution.

## Closure

[Qualification receipt](../data/receipts/c04-primary/cycle06-accepted.json) · [Photo and model](../output/cycle06/accepted-01/comparison.jpg) · [Rider](../output/cycle06/closure-graphics/rider.png)

The accepted manifest starts with `55a87db7`. All GLBs match review exactly. The physical change extends the two benches’ existing seat rim faces upward by a nominal wheel radius (0.30 m) for the chassis-only contact model, preserving the original 13 ground meshes and all old façade triangles. The centre impact now stops at 4.21 m instead of 0.53 m from the frontage. The planter edge, piers, bin and bollard also arrest the chassis. Central planter tests encounter the original bank first. This approximation cannot certify arbitrary off-route approaches.

The Road Response runner matched the checkpoint trace byte for byte through the castle, with five restarts and zero gaps in 630,194 counted ticks. Corrected Blender-to-Godot rotation order and verified the 1920 × 1080 render texture. On the RTX 4050 Laptop GPU, the 610-frame Forward+ cockpit replay of the first 105 m averaged 513.6 FPS, 1.95 ms mean, 2.36 ms p95 and 532.4 MiB peak Godot video allocation. VSync disabled, 90 warmup frames, simulation paused, approximate wheel placement. This measures rendering independently of live physics. Independent geodetic and production qualification remain open.
