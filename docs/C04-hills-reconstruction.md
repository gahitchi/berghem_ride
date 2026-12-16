# C04 Beltrami, Cavagnis and the San Vigilio connection

## Decisions

Use Mura Review 08 at the owner's approved prototype fidelity. Keep its reviewed road and scenery, the accepted Colle Aperto package, the Funicolare approach, the 4.83 km route and the stock motorcycle baseline. Work inside the existing terrain footprint. Complete the next ride through Beltrami and Cavagnis to the San Vigilio junction and through connection. The castle paths remain pedestrian context.

The municipal graph supplies the route and the regional survey supplies the actual carriageway boundaries and buildings. Use the existing municipal 1 m LiDAR mosaic for local cross-sections and the cached AGEA orthophoto as visual evidence. Near Cavagnis metre 554 the earlier mesh falls 5.34 m over five metres where the LiDAR rises about 0.38 m. Compare the road and adjacent terraces at each bend. Roofer needs classified above-ground points for meaningful roof reconstruction. OpenDroneMap needs overlapping permitted frames for this section. The pinned inputs supply bare earth, surveyed volumes and aerial review imagery, so reuse the existing BRMESH, surveyed-volume and textured GLB tooling for this batch. [Municipal LiDAR](https://www.dati.gov.it/node/view-dataset/dataset?id=914f9185-f4fc-4087-83da-e15cf91d6548) · [Lombardia DBGT](https://www.geoportale.regione.lombardia.it/stato-database-topografici) · [Roofer](https://github.com/3DBAG/roofer) · [OpenDroneMap](https://github.com/OpenDroneMap/ODM)

## Design

Preserve the indexed ground footprint and reuse the exact Colle Aperto and Mura boundary. Fit road levels to the LiDAR within the mapped road, let both sides of the hills follow the surrounding terrain, and check close switchbacks as separate levels. Keep the rider line and both tyres within the real carriageway during the powered test. Keep stone walls, their visible road-facing impact faces and any fall-protection evidence tied to the same geometry. Distinguish surveyed masonry, documented rail or wall locations and inferred retaining stone over exposed slopes. Treat the pavement projects at San Vigilio as a source of date uncertainty. [Regional survey specification](https://www.geoportale.regione.lombardia.it/documents/10180/0/Specifiche_Contenuto_Regionali_DBGT.pdf/19458997-44c0-4d54-b07d-d26ae5d4c6d8?t=1681218372225#page=173) · [2026 paving works](https://bergamo2030.it/cantiere/interventi-di-riqualificazione-di-citta-alta/)

Build the Liberty-era Beltrami approach, the low sandstone Polveriera behind its enclosure, the wooded Cavagnis bends and the compact roadside Caravaggio chapel. Give the approach to San Vigilio and the upper funicular station real surveyed massing. Use authored stone, plaster and asphalt and the existing city backdrop. Keep low-poly woodland and nearby details in spatial batches. [Visit Bergamo on the Polveriera](https://www.visitbergamo.net/oggetto/polveriera-veneziana/) · [Lombardia Cristiana chapel survey](https://www.lombardiacristiana.it/locations/chiesa-della-beata-vergine-di-caravaggio-bergamo/) · [ATB San Vigilio route guide](https://www.atb.bergamo.it/public/atb/Servizi%20turistici/funicolari.pdf.PDF)

## Building

- Regraded Beltrami, Cavagnis and the San Vigilio connection plus their retained branches. The road uses LiDAR cross-sections sampled inside the surveyed carriageway. The terrain follows the original mosaic. At the narrow eastern San Vigilio shelf we used the corresponding part of the survey's 3D centreline, `EL_STR` FID 2697, to resolve a local LiDAR break. Every ground triangle and planar vertex keeps its earlier topology and position. The five edited tiles exclude the accepted Colle Aperto and Viale delle Mura ground parts.
- Added surveyed building volumes with hillside foundations, level eaves, terracotta roofs and street-facing detail. The Polveriera uses the DBGT footprint and the published sandstone form. The Caravaggio chapel uses its surveyed nave and bell tower with a modelled open belfry and steps. The approach includes surveyed context for San Rocco, San Vigilio church and the upper funicular station. The exact façade, roof and step dimensions are provisional. [Polveriera inventory](https://ortobotanico.comune.bergamo.it/visita/citta-alta/polveriera-seicentesca/) · [Cavagnis chapel building description](https://www.lombardiacristiana.it/locations/chiesa-della-beata-vergine-di-caravaggio-bergamo/)
- Reused the survey masonry outlines and mapped roadside barrier lines. The collision mesh inherits all 9,990 earlier structure triangles and adds wall and building faces. Visible stone at abrupt unsurveyed cut banks is a terrain treatment. The historic walls, modern roadside structures and masonry repair dates vary, especially around the Cavagnis landslide and San Vigilio works. Added kerbs, asphalt, cobbles where indicated and planted slopes following survey tree positions and woodland polygons. [Cavagnis repair report](https://www.ecodibergamo.it/stories/cronaca/da-san-vigilio-castagneta-890mila-euro-riparare-muretti-o_2741681_11/) · [Municipal paving programme](https://bergamo2030.it/cantiere/interventi-di-riqualificazione-di-citta-alta/)
- The city panorama assets keep the same hashes as Mura Review 08. New scenery uses 24 spatial tiles with distance culling for smaller details and coarser woodland farther from the road. Native ride coverage and the original route file keep their existing extents. Regione Lombardia DBGT and the municipal LiDAR are credited under CC BY 4.0. OpenStreetMap ODbL 1.0 provides mapped barrier lines and surface classifications. AGEA aerial imagery and the heritage photographs served as references. [OpenStreetMap attribution and licence](https://www.openstreetmap.org/copyright)

## Testing and reporting

The paved diagnostic line starts inside accepted Colle Aperto, follows Beltrami and Cavagnis, and finishes at the upper San Vigilio connection. It reached its endpoint on the 2.10 km test with both tyres supported throughout. The original 4.83 km route remains the reference for normal play. The repaired Cavagnis bend now follows the approximately 8% LiDAR climb where the previous mesh reported a 107% drop. The short eastern San Vigilio branch still reaches about 32% at its steepest sampled interval. Its exact crossfall and pavement elevations deserve a site check. The castle road beyond this connection is outside this batch.

Godot passed powered departure, braking, pause and restart at Funicolare Bassa, Beltrami Fork, Cavagnis Hairpin and upper San Vigilio, with zero misses across 223,266 floor probes in each run. At the steeper Beltrami review spawn, the standing keyboard start crept uphill and fell below the smoke test's speed requirement. Both tyres stayed in contact while the rear wheel spun. Removing the new structure collision produced identical telemetry, while the powered through ride crossed this location. The hill start remains open for rideability review. The road and motorcycle physics retain their measured grade and existing settings. Paired 3.5 m/s chassis checks stopped before the selected walls on Beltrami and San Vigilio. Those impacts qualify the sampled faces. Edge protection and current roadside barrier placement still require visual review along the full section. [Hills Review 03 qualification receipt](../data/receipts/c04-primary/hills-review-03.json)

The Godot rendering harness now covers eight Mura baseline workloads, including a same-camera panorama comparison, and two additional hillside views. All headless workloads passed. The command sandbox lacked access to a graphical session and Vulkan device, so the 1080p60 and VRAM targets still require a graphical RTX 4050 run. [Benchmark commands and method](C04-mura-reconstruction.md#rtx-4050-rendering-budget)

### Rebuild and exercise the western corridor

```bash
cd ~/BergamoRide/repo
batch=output/c04-primary-20261212
geo_python=/home/blob/BergamoRide/toolchain/geo-venv/bin/python
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$PWD/output/c04-terrain-20261212/deps"

"$geo_python" -B -m tools.c04.corridor_hills \
  --session "$batch/mura-review-08" --dbgt "$batch/dbgt.gpkg" \
  --dtm cache/dtm-probe/source-mosaic.tif --reference "$batch/west-reference.osm" \
  --output "$batch/hills-repro"

"$geo_python" -B -m tools.c04.corridor_hills_ride "$batch/hills-repro" \
  "$batch/hills-repro-powered" --dbgt "$batch/dbgt.gpkg"
```

### Visual review

```bash
cd ~/BergamoRide/repo
batch=output/c04-primary-20261212
xdg-open "$batch/hills-review-03-renders/comparison.jpg"
python -B -m tools.c04.ride_session launch "$batch/hills-review-03" \
  --godot ../toolchain/Godot_v4.4.1-stable_linux.x86_64 --start cavagnis-hairpin
```

Choose **Ride / resume**, hold **Y** to start, press **E** for first, then use **V** for clutch and **W** for throttle. Use `--start beltrami-fork`, `--start caravaggio` or `--start san-vigilio-upper` for the other stops.
