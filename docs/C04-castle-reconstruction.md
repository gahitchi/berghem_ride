# C04 Castle Review 04

## Decisions

Hills Review 03 is the owner-ridden baseline. The primary route retains the original 4.83 km alignment. Castle Review 04 finishes the approach to the Via al Castello forecourt, then presents the castle park and outlook as pedestrian context. The permanent street layout is used for a closed-course simulation. The published park visiting hours apply to pedestrian visits. The municipal works notice lists vehicle restrictions on Via al Castello through 15 January 2027, including the parking area by civic 8. The simulation does not reproduce temporary barriers or claim unrestricted public access. [Municipal works notice](https://bergamo2030.it/cantiere/interventi-di-riqualificazione-di-citta-alta/), [public park access](https://www.visitbergamo.net/en/oggetto/orari-dei-musei-e-dei-siti/), [pedestrian itinerary](https://itinerari.visitbergamo.net/en/the-green-city/), and [ATB traffic zones](https://atb.bergamo.it/ztl/ztl-di-bergamo)

The archived road data shows the saved direction runs against two mapped one-way segments near the end of Cavagnis and the western section of Via San Vigilio. The diagnostic treats these as a closed course. The signed direction in the archive follows ways 27424537 and 861192570. The public-road approach via Porta Sant’Alessandro, Via Sudorno and the eastern Via San Vigilio branch is a candidate for an open-road itinerary. Its controls were checked against the archive and it still crosses a roughly 20 m gap in the current native ground. The candidate has not been integrated as a public-road route. [OSM archive attribution](https://www.openstreetmap.org/copyright) and [Comune mobility plan](https://www.comune.bergamo.it/sites/default/files/2019-03/PUMS-Bergamo_Quadro-conoscitivo-obiettivi_v4.pdf#page=128)

## Design and building

The lower arm of Via al Castello had a short bump and steep lip that stalled the motorcycle at the same spot under sustained power. The baseline ride finished 166 m short of its intended destination. FID 2268 disagrees with the LiDAR road shelf by more than two metres at the lip. The 1 m municipal terrain and nearby ground spot heights establish a flatter section outside the station. Farther uphill, spots 24405 and 44988 support retaining FID 2268 where the bare-earth grid falls onto the adjacent lower shelf. Combining the sources preserves the climb and tight bends. The rebuilt road rises 10.35 m through Via al Castello and reaches about 20% grade over the steepest 5 m sample. Camber, upper drainage details and vertical datum remain provisional. Only two ground parts were repacked. The route file, Colle Aperto, Funicolare, Mura and Hills visual layers and both distant layers retain their earlier digests. [Municipal terrain dataset](https://www.dati.gov.it/node/view-dataset/dataset?id=914f9185-f4fc-4087-83da-e15cf91d6548) and [regional DBGT](https://www.geoportale.regione.lombardia.it/stato-database-topografici)

DBGT FID 10 supplied the castle's curtain and round tower shapes, and building volumes supplied the surrounding roof masses. The cobbled approach, forecourt, steps, park path and railings were added to the shared scene using the regional geometry and archived OSM. The walls, towers and Relais keep simplified profile and materials. The outlook camera references a mapped park viewpoint and the surveyed upper masonry crest. F10 at the forecourt shows the on-foot view and returns to the parked bike. Underground interiors and pedestrian locomotion are outside the preview. Roofer and City4CFD require roof points or separate ground and above-ground point clouds for useful building reconstruction. The municipal raster is bare earth. Historical plans and photography were used for reference. [Lombardia heritage catalogue](https://www.lombardiabeniculturali.it/architetture/schede/RL560-00132/), [Le Nottole survey](https://www.nottole.it/pubblicazioni/Nottografia_castello_di_San_Vigilio_settembre_2010.pdf#page=27), [Relais history](https://www.visitbergamo.net/oggetto/relais-san-vigilio-al-castello/), [Roofer](https://github.com/3DBAG/roofer), and [City4CFD](https://github.com/tudelft3d/City4CFD)

The edge pass compared photographed and mapped structures, roadside height drops and the existing collider. New fence and retaining-wall faces follow mapped features. The inherited Mura parapet at metre 215 was physically overrun in the previous paired test. Its exposed coping was restored over 18.6 m using the survey footprint and adjacent promenade height. With the new visible face and collider enabled, the 3.5 m/s test stopped the chassis 0.41 m before the selected plane. With structure collision disabled, the chassis passed 5.97 m beyond it. The audit still has 21.0 m of uncertain survey candidates, including sections close to existing walls and features at a different height. This pass establishes sample protection and documents remaining field checks. [Regional structure classifications](https://www.geoportale.regione.lombardia.it/specifiche-tecniche)

## Testing and reporting

With the new riding profile, one continuous powered run from Funicolare Bassa reached the forecourt, with stops and restarts on Viale, the Mura, Beltrami, Cavagnis and Via al Castello. Both tyres stayed supported over all 493,286 counted ticks. The Cavagnis hairpin was sampled with both tyres supported through the 48 m window. End-to-end test distance was 4.755 km on the in-pavement steering line from the station start to the forecourt. The source 4.83 km route is preserved. Live scene checks at Beltrami, the hairpin and the forecourt passed all 223,266 floor probes each, with zero misses. The F10 handoff left the motorcycle pose and tick unchanged. [Riding qualification](C04-riding-controls.md) and [Castle Review 04 receipt](../data/receipts/c04-primary/castle-review-04.json)

The new scene adds 31 batches and 9,920 triangles. All 13 existing and castle benchmark views passed headless harness checks. The graphics attempt could not access X11, Wayland or the NVIDIA device in this workspace, so 1080p frame time and VRAM remain unmeasured on an RTX 4050.

```bash
cd ~/BergamoRide/repo
batch=output/c04-primary-20261212
godot=../toolchain/Godot_v4.4.1-stable_linux.x86_64
xdg-open "$batch/castle-review-04-renders/comparison.jpg"
python -B -m tools.c04.ride_session launch "$batch/castle-review-04" --godot "$godot"
python -B -m tools.c04.ride_session launch "$batch/castle-review-04" --godot "$godot" --start castle-forecourt
python -B -m tools.c04.render_budget "$batch/castle-review-04" --godot "$godot" \
  --output "$batch/castle-perf-rtx4050-$(date +%Y%m%d-%H%M%S)"
```

Rebuild the castle layer and repeat the continuous diagnostic from the pinned local sources.

```bash
cd ~/BergamoRide/repo
batch=output/c04-primary-20261212
geo_python=../toolchain/geo-venv/bin/python
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH="$PWD/output/c04-terrain-20261212/deps"
"$geo_python" -B -m tools.c04.corridor_castle \
  --session "$batch/hills-review-03" --mura "$batch/mura-review-08" \
  --dbgt "$batch/dbgt.gpkg" --dtm cache/dtm-probe/source-mosaic.tif \
  --reference "$batch/west-reference.osm" --output "$batch/castle-repro"
"$geo_python" -B -m tools.c04.corridor_castle_ride "$batch/castle-repro" \
  "$batch/castle-repro-powered" --dbgt "$batch/dbgt.gpkg" --rider-steering
```
