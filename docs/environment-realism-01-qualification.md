# Environment Realism Pass 01 user qualification

The qualification package uses the saved `retained-branches` candidate. It opens at Funicolare Bassa for the 4.831 km through route to Via al Castello and includes the four previously retained side roads. The candidate manifest SHA-256 is `2f72533d32c9286c6b8a543ebce7374e9550a1453ec16d7c6e2ec88019d28327`. The review launcher wraps the archived Godot scene and adds the inspection camera and overlay at runtime. The package, archived motorcycle build and earlier environment candidates retain their saved hashes. [Environment pass and candidate lineage](environment-realism-01.md)

## Launch on the Linux laptop

Run each command from the local checkout. The ride and viewer use Godot 4.4.1 Forward+ with Vulkan and request a 1920 × 1080 window.

```bash
cd ~/BergamoRide/repo
python -B -m tools.c04.qualify_environment ride
python -B -m tools.c04.qualify_environment viewer
python -B -m tools.c04.qualify_environment galleries
```

Exit one Godot window before starting the other so their rendering workloads stay separate. Add `--fullscreen` on a 1080p desktop if the window manager constrains the window. Both modes accept `--start`, and `--list-starts` prints all named starts.

```bash
python -B -m tools.c04.qualify_environment viewer --start cavagnis-hairpin
python -B -m tools.c04.qualify_environment ride --start castle-forecourt
python -B -m tools.c04.qualify_environment viewer --list-starts
```

In the ride, select **Ride / resume**, hold **Y** to start, select first gear with **E**, and use **V** and **W** for clutch engagement and throttle. **Tab** cycles the riding cameras.

In the viewer, **right-click** to capture the mouse. Look with the mouse, fly with **W/A/S/D**, and descend or rise with **Q/E**. Use the **mouse wheel** or **− / =** to change the base speed from 2 to 160 m/s. **Shift** boosts by 3× and **Ctrl** gives quarter-speed control. **Home** returns to the selected starting viewpoint, **Esc** releases the mouse, and **F1** hides the controls and local coordinates. The camera can pass through geometry for close inspection. The archived loader supplies the same scenery and lighting as the ride. The viewer pauses the riding scene and hides the bike and ride HUD.

**F9** toggles the performance overlay in both modes. It refreshes twice per second. FPS and mean frame time come from the same wall-clock sample of consecutive frames and include frame pacing. VRAM is Godot's renderer-reported allocation in MiB. Draws are the renderer's current 3D draw-call count and vary with the view. A headless run shows unavailable rendering counters as `n/a`. For the 60 FPS target, look for a sustained frame time near 16.7 ms at the main review points. [Godot 4.4 rendering counters](https://docs.godotengine.org/en/4.4/classes/class_renderingserver.html#enum-renderingserver-renderinginfo)

The browser entry opens the three before-and-after galleries, material previews and real-world comparisons. Matched game pairs use identical cameras. The street and architectural photos are online context references with different viewpoints and visible dates, while the AGEA orthophoto provides registered plan evidence. [Qualification gallery](../tools/c04/environment_qualification.html)

## Review findings and next development pass

| Priority after user review | Finding in the saved candidate | Evidence needed for the correction |
| --- | --- | --- |
| 1. Cavagnis and San Vigilio road edges | Cavagnis has a conspicuous pale wedge across the uphill wall in the rider view. On the sampled hairpin profile the largest 0.5 m off-axis step is 0.61 m while the near-axis slope is about 1.5%. On Via San Vigilio the largest off-axis change in the selected profile is 0.93 m per 0.5 m. The road often meets a triangular bank directly. The eastern spur also shows a sharp cobble-pattern boundary. | Register the visible retaining toe and crest, pavement edge, and entrance grades. Resolve the wall/ground intersection in a short section and match the paving limit to site evidence. The documented 50 m Cavagnis repair needs a plan or dated reference to locate it on the candidate. [Cavagnis repair reporting](https://www.ecodibergamo.it/stories/premium/bergamo-citta/da-san-vigilio-castagneta-890mila-euro-riparare-muretti-o_2741681_11/) |
| 2. Mura parapets, aprons and wall finish | The San Giacomo rider view retains a dark angular apron and sharply cut transitions beside the parapet. The current wall uses a repeating 4 m material and a uniform 50 mm visible cap treatment on selected sections. The municipal San Giacomo bastion item C5–C6 specifies recovered stone and squared Credaro infill, hydraulic lime pointing and sandstone coping. Its detailed joint item calls for 1–2 mm recessed pointing. Those are construction specifications for the named work. | Register the repair sheets to the archived wall lines. Use landed coping profiles, wall batter and material variants only where control can be tied to the visible segment. Exact parapet heights, cap thicknesses, repair boundaries, kerb steps and gully positions still need local verification. [Municipal quantity schedule, San Giacomo](https://muraveneziane.bergamo.it/wp-content/uploads/2019/04/05-Mura-Venete-Computo-metrico-estimativo.pdf#page=19) · [Repair drawings](https://muraveneziane.bergamo.it/archivioarticoli/il-piano-operativo-per-la-manutenzione-programmata/) |
| 3. Castle approach and park edges | The treads read clearly, but the adjacent white angular banks still dominate the stairs. The 52-step count is mapped. The individual rises, widths, gate profile, rail spacing and coping section are estimates. The orthophoto constrains the plan relationship of the bend and access. | Obtain scaled views or a measured section at the stair edges, park threshold and road/forecourt seam. Use the castle photos for masonry character and access context. [San Vigilio comparisons](../output/environment-realism-01/renders/index.html#reference) |
| 4. Material finish across the selected sections | Visible repeats, similar stone tones, and rectangular joints stand out on long masonry runs. Per-face wall projection can shift the UV phase across changes in wall direction. The asphalt has synthetic grain and no documented repair or drainage pattern. Existing 3.2 m ground tiles have no site-specific colour or roughness layer. The authored height maps are supplied for material authoring and the game uses normal maps for small-scale relief. | On the selected sections, match aggregate or stone size and mortar tone to the references. Test a scanned masonry and paving source in the same rider and close-up views, with a continuous wall UV path. Poly Haven's Castle Wall Variation is an irregular-stone comparison and ambientCG Paving Stones 131 is a scanned paving candidate. Asphalt 010 is procedural and is a comparison for fine aggregate response. Select the assets after scale and finish comparison. [Current material provenance](../output/environment-realism-01/retained-branches/material-library/provenance.json) · [Poly Haven wall](https://polyhaven.com/a/castle_wall_varriation) · [ambientCG paving](https://ambientcg.com/view?id=PavingStones131) · [ambientCG asphalt](https://ambientcg.com/view?id=Asphalt010) |

The ground audit found **1,015 exact shared plan edges across native parts**, including **514 at Colle Aperto–apron**, with identical endpoint elevations on all of them. The apron-to-core captures still show an abrupt change in surface treatment and simple off-road banks. The eight cross sections found 27 samples covered by both native ground and the panorama terrain, 11 at Beltrami and 16 at San Vigilio. At these samples the panorama surface stayed below the road mesh. The visual gaps in the captures still warrant local inspection, particularly where separately authored walls or backdrop meet an edge. Straightness and grade in these profiles describe the shipped mesh. For example, the single Beltrami transect includes a local 24.4% half-metre slope within 1.25 m of its source axis. Its classification and real crossfall need registration before any shape correction. [Terrain audit and exact positions](../output/environment-realism-01/qualification/terrain-audit.json) · [Issue contact sheet](../output/environment-realism-01/qualification/roadside-contact-sheet.jpg)

The eastern San Vigilio descent reached its diagnostic destination. The recorded rear contact loss lasted 18 ticks at 240 Hz. The trace sample inside that gap shows **0.047 m/s** horizontal speed, both brakes applied, the front tyre in contact and a finite native ground level directly beneath the rear wheel. Rear contact recovered by the next 24-tick trace sample. This places the observed event at the terminal braking stop. Its exact cause remains open. The branch's estimated maximum grade and crossfall still merit ground checks. [Native descent receipt](../output/environment-realism-01/retained-native/san-vigilio-east/summary.json)

After the user review, group changes at those roadside locations into one candidate with measured local controls. Reuse the same views and archived ride for qualification. Keep the saved candidate available for direct comparison.

## Why Castle Review 04 remains the runtime

Castle Review 04 is the fixed motorcycle reference for this environment pass. It supplies the camera, controls, sound, chassis and contact behavior used throughout the Pass 01 riding checks. The matched before renders show the geometry and materials from its archived world package. The archived native run covered 4.755 km with five stops and both tyres supported throughout the 493,286 counted ticks. Using that exact build keeps the environmental review attributable to the scene and materials.

Road Response is a distinct, opt-in handling and powertrain candidate. It changes roll control, steering response, engine losses and clutch coupling, all of which can change line choice, sightlines and contact loading in the same environment. Its 14 initial scripted gates passed and its powered run on the original corridor reached the castle. The Road Response report still calls for owner gameplay, graphical ergonomics and target-device sound checks. Its qualification record is based on the original Castle Review 04 environment. The revised runtime remains available through its separate comparison commands. [Road Response results and launch commands](motorcycle-dynamics-01.md)

## Qualification status

The wrapper launched both modes in headless Godot. The smoke checks exercised ride resume and pause, overlay sampling and visibility, and the camera's speed, movement and home controls. The gallery check validated all 222 local links and the browser command. The 3D scene, all visual layers and the archived native runtime loaded at the default ride start and Cavagnis hairpin. The graphical launch could not open a display in the workspace and the NVIDIA driver was inaccessible. Live overlay placement, rendered performance counters and the 1080p60 result remain for the user qualification run. [Ride smoke](../output/environment-realism-01/qualification/ride-headless.log) · [Viewer smoke](../output/environment-realism-01/qualification/viewer-headless.log) · [Graphical launch result](../output/environment-realism-01/qualification/graphics-attempt.log)

The terrain audit can be reproduced without writing to the candidate.

```bash
cd ~/BergamoRide/repo
OPENBLAS_NUM_THREADS=1 PYTHONPATH="$PWD/output/c04-terrain-20261212/deps" \
  "$(realpath ../toolchain/geo-venv/bin)/python" -B -m tools.c04.audit_environment_qualification
```
