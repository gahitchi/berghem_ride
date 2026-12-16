# Cycle 06 · shutdown checkpoint

Branch `environment/cycle06-funicolare-bassa` from `2b5c4f0`. Work paused at owner request. **Owner review and final graphics qualification pending.** [Receipt](../data/receipts/c04-primary/cycle06-checkpoint.json).

Latest local package is `output/cycle06/review`. Keep the entire ignored cycle06 tree, including candidate (shared distant terrain), and `output/environment-realism-01/retained-branches` (shared assets). Launch from this checkout on the laptop with the installed extension.

```bash
cd ~/BergamoRide/repo
__NV_PRIME_RENDER_OFFLOAD=1 __VK_LAYER_NV_optimus=NVIDIA_only python -B -m tools.c04.ride_session launch output/cycle06/review --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64 --dynamics-candidate
```

DBGT 24961, 24610, 16260 and 7626 constrain the footprints and relative heights. The entrance datum, shop wing details, garage, pavement finishes, opposite bays, wall profile and furniture are provisional. The planter encloses an existing bank protrusion. The stairs are compressed behind a non-rideable threshold. No COLMAP solve. AGEA 2024 aerial and 2013 DTM are references, without independent position or height acceptance.

Blender 5.3.1 camera and Geometry Nodes source, match.blend, model.json, refs and author.sh are under tools/c04 or output/cycle06. The eight-point fit mixes surveyed and estimated controls. Review-only [TPL exterior p6](https://www.agenziatplbergamo.it/images/documents/Consult_beni/Relazione-ex-Mis2.6_DelART-49_20190424-All-1_r0-s.pdf#page=6) and [Commons entrance photographs](https://commons.wikimedia.org/wiki/Category:Bergamo_Citt%C3%A0_Alta_Funicular_-_Lower_station) stay local. [Poly Haven Castle Wall Variation](https://polyhaven.com/a/castle_wall_varriation) CC0 1K JPG diffuse, nor_gl and arm are pinned. Other textures use the project's library, procedural foliage and Noto Sans signs. DBGT Regione Lombardia and AGEA imagery credited under CC BY 4.0. Preserve parent attribution.

The review run in `qualification/` matched the full Road Response reference trace with five restarts, no counted tyre gaps and 716 added chassis faces. Both piers, bin, bollard and planter edge changed impact depths. Central bench and planter probes did not distinguish the packages. Inspect these before claiming complete obstruction.

Resume by updating funicolare_capture.sh to use review, qualification and fresh capture folders. The earlier before/after screenshots, metrics and MJPEG use candidate, 1920 × 1008, with a faulty roll in the extra photo view. Correct the Blender camera rotation order and verify the actual viewport before reporting 1080p timings. Check the revised stair hall, edge materials, bank and bench in Godot. No visual acceptance or expansion.
