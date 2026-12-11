# Regional-only map inspection

When the municipal named-street service is unavailable, inspect the pinned DBGT directly. No municipal network call, Godot or Jolt needed. Use the existing geo environment. Default engineering window is 600 x 620 m near Colle Aperto (EPSG:7791; not a district boundary or route claim).

```sh
cd ~/BergamoRide/repo
PY="$HOME/BergamoRide/toolchain/geo-venv/bin/python"
"$PY" -m geo.dbgt_inspect --dbgt-archive cache/dbgt-probe/bergamo-dbgt.zip --output output/dbgt-inspection-01
xdg-open output/dbgt-inspection-01/map.html
```

Whole polygons intersecting the window are selected. Existing constrained TIN and building shell compilers are reused; valid planar footprints with unsupported 3D evidence appear as outlines in HTML only. Actual source overlaps retained for inspection, not resolved or qualified for collision. GLB only contains successful 3D geometry and may be absent if none qualifies. Point locations in HTML only. Original IDs and rejection reasons recorded in receipt. No new dependencies, source downloads, inferred route or altered riding admission. Default selection chosen for visual inspection, not full city. Real archive extraction and browser/Blender review not yet executed at authoring.
