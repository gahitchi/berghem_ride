# C04 Viale delle Mura

## Decisions

Use Viale Review 04 as the package baseline. Keep its route, station, gate and integrated Colle Aperto seam. Keep the existing motorcycle deliverable and simulator controls. Diagnose the Sant’Agostino stop using the original trace, then exercise a separate riding line within the surveyed pavement.

Use the municipal 1 m terrain for the open carriageway and retaining slopes, checked against DBGT road surfaces, spots and wall edges. Carry both levels through adjacent terraces. Use the same coordinates for display and tyre support. The lower city is visual scenery outside the existing native review boundary.

The city’s wall survey documents drone imagery and a sector-by-sector photogrammetric model. Reuse an export when georeferencing and derivative rights can be confirmed. This pass uses the cached CC BY datasets, original DBGT crest geometry and AGEA aerial registration. We reviewed City4CFD and Roofer for geometry already supplied by DBGT. Reconstruct the lower city from measured building volumes without waiting for a roof point cloud. [Le mura in 3D](https://muraveneziane.bergamo.it/le-mura-in-3d/) · [Lombardia DBGT](https://www.geoportale.regione.lombardia.it/stato-database-topografici) · [Comune LiDAR DTM](https://www.dati.gov.it/node/view-dataset/dataset?id=914f9185-f4fc-4087-83da-e15cf91d6548) · [Roofer](https://github.com/3DBAG/roofer)

## Design

Use DBGT carriageway and pavement boundaries throughout the 1.70 km avenue. Retain the existing triangulated subdivision where possible. Tie the eastern grade into the reviewed Sant’Agostino approach and the western grade into the accepted Colle Aperto package. Keep level-separated features out of the carriageway estimator. Use material-batched geometry for walls, structures, vegetation and city volume shells.

From the eastern ramparts, preserve the tree-lined views across the slope. At San Giacomo show the pale gate, approach and its relationship to the palace and lower-city axis. At Santa Grata and San Giovanni, carry the outer terraces and uphill facades into the Colle Aperto join. Use source aerials and photographs as references. [Museum route](https://museodellestorie.bergamo.it/en/mura-di-bergamo-the-route/) · [Municipal landscape plan, p. 87](https://www.comune.bergamo.it/sites/default/files/2019-01/SP0.pdf#page=87) · [San Giacomo gate](https://www.visitbergamo.net/en/oggetto/san-giacomo-gate/) · [Palazzo Medolago Albani](https://www.lombardiabeniculturali.it/architetture/schede-complete/BG020-00510/) · [Lower city panorama reference](https://commons.wikimedia.org/wiki/File:Bergamo_pan.jpg)

## Building

- Regraded the full avenue on the original triangulation. The road uses a LiDAR centre profile and crossfall measured across its mapped carriageway. Wider junctions and bays follow the local DTM. The correction fades in beyond Sant’Agostino and ties into the existing Colle Aperto ground. The integrated package keeps all ground XY coordinates and triangle indices. It preserves the first 11 m on either side of the upstream axis and the 514-edge Colle Aperto seam.
- Rebuilt the wall belts from DBGT masonry footprints, pavement edges and the DTM on either side of the escarpment. The parapets follow the upper promenades, with a separate masonry face below. Added stone kerbs, mapped parking-area context, draped paint, sampled tree positions, lanterns and benches. Built collision faces from the visible parapets, piers and building walls. The geometry includes original Viale Review 04 gate and building collision.
- Recreated Porta San Giacomo’s arch, pale stone front and raised approach, with the adjoining Palazzo Medolago Albani volume and Sant’Andrea’s copper dome. DBGT spot heights 5320 and 12560 anchor the pedestrian deck near 336 and 335 m above sea level. The bare-earth LiDAR at the outer spot is about 11 m below the deck, on the ground beneath the approach. This deck is scenery beyond the vehicle carriageway. Its opening and architectural detail are estimated from reference imagery. [San Giacomo heritage description](https://www.visitbergamo.net/en/oggetto/san-giacomo-gate/) · [Sant’Andrea heritage catalogue](https://www.lombardiabeniculturali.it/architetture/schede-complete/BG020-00101/)
- Built the lower-city panorama from 11,457 DBGT volume footprints, surveyed land cover and the municipal LiDAR surface. The terrain is denser at the wall and coarser over the plain. The street grid, gardens and roof masses have real map positions. Torre dei Caduti uses its surveyed upper footprint and the published 45 m height. Tile-batched buildings and a separate terrain mesh keep the number of backdrop batches low. The existing native footprint still defines the ride boundary. Roof pitches are estimated on regular plans, distant façades are simplified, and the municipal wall scan remains unavailable as a reusable source. [Torre dei Caduti catalogue and height](https://www.lombardiabeniculturali.it/architetture/schede-complete/7q030-00013/)

The package uses Regione Lombardia DBGT and the Comune di Bergamo LiDAR DTM under CC BY 4.0. AGEA 2024 imagery and the linked photographs served as references. Runtime textures are project-authored or derived from the credited DBGT land-cover categories.

## Testing and reporting

The original trace first tripped the heading guard at 815.96 m. The look-ahead error was 1.202 rad and lateral error was 0.319 m. Both tyres remained supported. On the unchanged Viale Review 04 surface the geometry-checked riding line travelled through the junction and reached its test endpoint. This isolates the original stop to navigation. The road plan, authored route, follower limits and motorcycle physics are unchanged.

The independent Mura grade defect was approximately 73% across the worst five-metre interval around section metre 724, against 6% in the municipal DTM. The rebuilt grade there follows the DTM. Across the section the surface rises 65.2 m with a maximum sampled five-metre grade of about 11%. The powered test crossed both corridor seams, rode the reconstructed avenue and reached the Colle Aperto test endpoint with both tyre contacts throughout. This qualifies the 1.70 km Mura segment and its joins at diagnostic pace. Full-corridor completion and the RTX 4050 frame-time and VRAM targets remain open. The local NVIDIA driver could not provide GPU measurements.

Godot passed powered departure, braking, pause and reset from Funicolare Bassa and Cento Piane. All 223,266 floor probes were supported in both runs. A paired 3.5 m/s chassis impact at section metre 299 stopped about 0.40 m before the parapet with collision loaded. The chassis crossed the edge with collision disabled. A second off-carriageway approach near metre 215 crossed its sampled edge with the layer loaded, so continuous fall protection still needs validation. Ten CTest and five C04 Python checks passed.

Road paint, parking divider lengths, parapet cap dimensions and lantern inventory are still approximations. The skyline is survey-based massing. The view and exact masonry should be compared with the site before owner visual acceptance. The [qualification receipt](../data/receipts/c04-primary/mura-review-08.json) lists the evidence and preserved hashes.

### Reproduce the build and powered test

```bash
cd ~/BergamoRide/repo
batch=output/c04-primary-20261212
geo_python="$(realpath ../toolchain/geo-venv/bin)/python"
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$PWD/output/c04-terrain-20261212/deps"

"$geo_python" -B -m tools.c04.corridor_mura \
  --session "$batch/viale-review-04" --audit "$batch/audit-03" \
  --dbgt "$batch/dbgt.gpkg" --dtm cache/dtm-probe/source-mosaic.tif \
  --output "$batch/mura-repro"

cmake --build build-zone -j4
"$geo_python" -B -m tools.c04.corridor_mura_ride \
  "$batch/mura-repro" "$batch/mura-repro-powered" --dbgt "$batch/dbgt.gpkg"
```

### Visual review

```bash
cd ~/BergamoRide/repo
batch=output/c04-primary-20261212
xdg-open "$batch/mura-review-08-renders/comparison.jpg"
python -B -m tools.c04.ride_session launch "$batch/mura-review-08" \
  --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64 --start mura-east
```

Choose **Ride / resume**, wait for the dash and hold **Y** to start. Press **E** to enter first, then use **V** for clutch and **W** for throttle. **A/D** steer, **S/X** brake and **Tab** cycles the cameras. Hold **←** or **→** to look sideways from the saddle. Use `--start cento-piane`, `--start san-giacomo`, `--start santa-grata` or `--start san-giovanni` for direct access. Omit `--start` to depart from Funicolare Bassa.

### RTX 4050 rendering budget

The first performance pass uses parked rider views at Funicolare Bassa and along Viale delle Mura. Cento Piane includes a road view and two identical camera sweeps over the lower city. One sweep hides the two distant-scene meshes to isolate their draw cost while the assets remain loaded. The remaining Mura views sweep across the road and surroundings. Each view warms up for six seconds and captures twelve seconds with the ride camera, lighting and HUD. The test isolates rendering and frame delivery. Full-route riding and sustained thermal performance require a separate run. [Godot 4.4 viewport timing and adapter queries](https://docs.godotengine.org/en/4.4/classes/class_renderingserver.html)

The receipt records frame, viewport CPU and viewport GPU timing distributions, peak draw calls, rendered primitives and Godot's video-memory counter. A separate `nvidia-smi` log samples whole-device memory, load and temperature every 250 ms, including desktop and driver usage. Compare each normal view's p95 with 16.7 ms and sampled whole-device peak memory with 5 GiB. Headless results only verify scene loads and camera workloads. The first graphical attempt had no display or Vulkan adapter access from the command sandbox, so the hardware targets remain open. [NVIDIA SMI](https://docs.nvidia.com/deploy/nvidia-smi/)

Run from the laptop's graphical session and keep the measurement window in focus. Add `--fullscreen` when the desktop is set to 1920 × 1080 and the window manager constrains windowed size. Add `--view cento-piane-panorama` to run a single view. Use a fresh output directory for each run.

```bash
cd ~/BergamoRide/repo
batch=output/c04-primary-20261212
python -B -m tools.c04.render_budget "$batch/mura-review-08" \
  --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64 \
  --output "$batch/mura-perf-rtx4050-$(date +%Y%m%d-%H%M%S)"
```
