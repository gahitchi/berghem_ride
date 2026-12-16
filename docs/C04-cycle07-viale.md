# Cycle 07 · Viale Vittorio Emanuele II

## Design and evidence

Limit the pass to the existing first route feature, from the end of the detailed lower station block to the outer and inner faces of Porta Sant’Agostino. Preserve the 13 ground payloads, starts, tyre classes and the accepted closure geometry. The new visuals supplement the old surveyed shells. Replace only obsolete repeated windows and crowns in the working section. Add visible wall and post faces through the existing chassis mesh. No new playable ground. Reuse the proven GEOS/trimesh workflow and Blender templates. Roof reconstruction from point returns remains inappropriate for the bare-earth model.

* D0. The municipal DBGT plan, AGEA 2024 orthophoto and 2013 terrain constrain the avenue. UN_VOL 2136 and 22676 trace the arcaded terrace under 1465 at Villa Leidi. The [regional inventory](https://www.lombardiabeniculturali.it/architetture/schede/BG020-00515/) supplies two architectural views. The [secondary location](https://it.wikipedia.org/wiki/Villa_Leidi) falls in 1465. The upper block lacks complete ground coverage, so use its footprint as background only. For the gate, use MN_MAU 22 and [regional record BG020-00659](https://www.lombardiabeniculturali.it/architetture/schede/BG020-00659/), compared with [Commons views](https://commons.wikimedia.org/wiki/Category:Porta_Sant%27Agostino_(Bergamo)). No photographic pixels in runtime materials. Sparse, mixed-epoch photographs support perspective comparisons only.
* D1. Preserve every existing support triangle. Derive roadside bases from that mesh. Compare serialized ground face multisets before and after the surface change. Keep the existing 5.2 m gate clearance even where the apparent width in the photograph differs.
* D2. Separate the lower residential façades, stone loggia and terraced villa, garden walls, upper street and gate. Reuse the station's metric components, masked leaf sprays, editable shutter array and scanned masonry. Add [Asphalt 02](https://polyhaven.com/a/asphalt_02) by Rob Tuytel, CC0, 3 m repeat. Keep original photo credits and map hashes with the local references.
* D3–D5. Compare complete native telemetry against Road Response, render matched views and measure the same route on the laptop. Stop at this gate for owner review. Independent survey accuracy and expansion stay open.

## Resume from 2026-12-16

This checkpoint implements only the provisional Villa Leidi and Porta Sant’Agostino exteriors. The opt-in overlay uses the shared ArchitectureKit and leaves the accepted ground, collision, motorcycle and dynamics unchanged. The rest of the design above is pending.

Launch the saved preview from the checkout on the laptop.

```bash
__NV_PRIME_RENDER_OFFLOAD=1 __VK_LAYER_NV_optimus=NVIDIA_only python -B -m tools.c04.ride_session launch output/cycle07/landmarks --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64 --dynamics-candidate
```

The accepted baseline remains in `output/cycle06/accepted`. Keep both local candidates and the references in `output/cycle07/refs`. For a new generation use a fresh destination with `PYTHONPATH=.:output/c04-terrain-20261212/deps ../toolchain/geo-venv/bin/python -B -m tools.c04.viale output/cycle07/landmarks-next`.

The headless native runtime smoke passed ground probes, powered launch, braking, pause and restart. See `output/cycle07/landmarks-smoke.log` and `data/receipts/c04-primary/cycle07-landmarks.json`. Next inspect the rendering and fit cameras to g3.jpg and l1.jpg. Complete intervening façades, banks, gardens, pedestrian infrastructure, furniture and surfacing. The asphalt maps are staged only. Full native riding, matched captures, GPU profiling and owner visual review remain open.
