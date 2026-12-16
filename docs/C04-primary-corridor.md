# C04 primary riding corridor

[Resumed corridor build, zone-by-zone audit and Funicolare Bassa visual review](C04-environment-reconstruction.md)

[Current Funicolare Bassa and Viale Vittorio Emanuele II reconstruction](C04-viale-reconstruction.md)

[Viale delle Mura and lower-city panorama reconstruction](C04-mura-reconstruction.md)

[Beltrami, Cavagnis and San Vigilio connection reconstruction](C04-hills-reconstruction.md)

## Decisions

Owner direction, 2026-12-12. Defer architectural detailing until the primary corridor is geographically faithful and playable. Keep the owner-accepted Colle Aperto–Porta Sant’Alessandro ground and visual package pinned. Use its metre scale, axes and reconstruction methods. Keep the original standalone scene available. The geographic road package is separate from motorcycle physics, controls and audio.

The through ride follows Funicolare Bassa, Vittorio Emanuele II, Porta Sant’Agostino, all of Viale delle Mura, Largo Colle Aperto, the Beltrami connection, the through branch of Cavagnis, San Vigilio and the vehicle approach on Via al Castello. Porta Sant’Alessandro remains in the accepted scene. The direct municipal connection from Mura to Beltrami uses Largo Colle Aperto north of the gate. Reconstruct the full Cavagnis tree, including 298.18 m outside the through ride, and both approaches on Via San Vigilio. The City’s works notice identifies a second viewpoint area on Via San Vigilio near civics 31–56. Preserve it as a branch. The castle paths and actual viewpoint are pedestrian context. The ride follows the surveyed vehicle approach toward civic 8 and the castle entrance. [Municipal works notice](https://bergamo2030.it/cantiere/interventi-di-riqualificazione-di-citta-alta/) · [Visit Bergamo castle approach](https://www.visitbergamo.net/en/oggetto/relais-san-vigilio-al-castello/)

## Source audit

The original pinned Regione Lombardia DBGT and 2013 1 m DTM are cached. The live municipal street service returned HTTP 503. The archived municipal graph from run 48271645047 retains the actual source coordinates for the middle and top, source edge identities, exact joins, named response hash and both San Vigilio alternatives. Municipal address points, ATB and original DBGT establish the station frontage. The approach starts on the uphill carriageway 15.34 m from the mapped address. Two municipal/DBGT axis joins differ by 37 and 62 mm inside continuous DBGT vehicle areas. The 4.831 km primary axis and all retained branches are covered by DBGT vehicle polygons. The east DBGT centerline audit records 12 sub-centimetre or near-centimetre Z disagreements between successive surveyed edges. They do not establish survey-datum offsets. The AGEA imagery is aligned and retained as review evidence. OSM is a secondary contemporary naming/reference check only. [Archived municipal graph](https://github.com/gahitchi/berghem_ride/actions/runs/48271645047) · [Municipal civic numbering](https://www.dati.lombardia.it/d/pcif-9jj7) · [ATB funiculars](https://atb.bergamo.it/altri-servizi/servizi-turistici) · [DBGT index](https://www.geoportale.regione.lombardia.it/web/geoportale/metadati?_detailSheetMetadata_WAR_gptmetadataportlet_identifier=r_lombar%3A0092b7ba-c697-433b-b5f2-9f9d9b8694e3&_jsfBridgeRedirect=true&p_p_id=detailSheetMetadata_WAR_gptmetadataportlet&p_p_lifecycle=0&p_p_mode=view&p_p_state=normal)

The DBGT subregion level code is unset across the audited corridor. Two mapped bridge polygons are in context and neither intersects the primary axis. Transport spot heights, the original EL_STR XYZ network, wall polygons, linear barriers and scarps offer local checks. The Via al Castello DTM gives slopes above 50% where it descends to an adjacent level. EL_STR FID 2268 and neighboring FID 2697 retain different heights on the two actual approaches, with about 3–4 m of disagreement between the castle-road axis and DTM over part of the climbing road. Treat each level separately when assigning controls. The original source epochs, DTM vertical datum and current crossfall accuracy remain open.

## Design

Professional driving simulators keep plan geometry, longitudinal elevation and lateral profiles distinct, and explicitly link roads through junctions. CARLA’s standalone OpenDRIVE can generate surface and collision from a common description. Its documented OSM converter synthesizes road widths and junction lanes and its reader omits some lateral profile types. The Bergamo sources supply measured surface footprints, surveyed level evidence and a compatible Godot/Jolt runtime. Reuse the C04 approach of noded footprint linework and GEOS constrained Delaunay triangulation, with the established sparse C04 road lattice and a terrain transition collar that respects mapped barriers. The earlier City4CFD 0.8.2 comparison showed that the stand-alone CFD path did not preserve the synthetic abrupt kerb constraints required here. OpenDRIVE and CARLA serve as references. No new upstream code or assets are imported. [ASAM OpenDRIVE](https://www.asam.net/standards/detail/opendrive/) · [CARLA authoring workflow](https://github.com/carla-simulator/carla/blob/ue58-dev/Docs/content_authoring_maps_openstreetmap.md) · [City4CFD methods](https://www.frontiersin.org/journals/built-environment/articles/10.3389/fbuil.2022.899332/full)

One global metric arrangement determines road, pavement and land boundaries. Solve heights in the same frame before splitting bounded parts for Jolt and rendering. At Colle Aperto conform outside geometry to the exact accepted border and match its XYZ edge sequence. Keep those accepted triangles, walls, visuals and standalone session. Ground and explicit above-ground faces use one canonical set of vertex positions per part. Preserve source evidence and log control selection, local high grades, rejected rings, seams and any simulation boundaries. Mesh/physics coverage, source alignment and vertical accuracy are distinct gates.

## Building

Use complete route sources and section context before fitting. Carry the original source hashes and named graph receipt into the batch. Keep raw source files and runtime payloads in the ignored staging tree, with compact source and qualification receipts in Git. For D2, retain the accepted landmark shell and allow simple landmark context along the new corridor where supported by source evidence.

## Testing and reporting

Check geographic profiles per named section, each section boundary, and complete topology. Inspect steep sectors by station and actual original elevation evidence. Verify reopened geometry coverage, vertex seams and native support. The route milestone requires one continuous powered ride from the real departure to the castle approach on the integrated package.

### Saved checkpoint

The corridor source audit and 86-tile AGEA reference are complete. The aerial comparison uses the pre-refinement axis at the funicular, with the final audit trimming the departure to the supported uphill carriageway. The native runner and Godot extension compiled. The ground build reached 129,358 outside floor triangles, applied the terrain heights and survey walls, and began packaging. Its GLB writer failed on a material argument. The writer fix is saved and has not been run. There is no finished route manifest or route-level Godot or powered qualification yet. The accepted standalone Colle Aperto package is intact.

Source inputs, reference imagery and prior build output remain under `output/c04-primary-20261212`. Compact receipts are tracked under `data/receipts/c04-primary`. To resume processing into a fresh output directory from the existing checkout:

```bash
cd ~/BergamoRide/repo
batch=output/c04-primary-20261212
geo_python="$(realpath ../toolchain/geo-venv/bin)/python"
PYTHONPATH="$PWD/output/c04-terrain-20261212/deps" "$geo_python" -B -m tools.c04.corridor_ground \
  --audit "$batch/audit-03" --dbgt "$batch/dbgt.gpkg" \
  --dtm cache/dtm-probe/source-mosaic.tif \
  --accepted output/c04-terrain-20261212/final-ride \
  --output "$batch/build-05"
```

[Keyboard riding and cornering qualification](C04-riding-controls.md)

[Castle Review 04 and complete priority-route qualification](C04-castle-reconstruction.md)
