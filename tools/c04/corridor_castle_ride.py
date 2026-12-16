# SPDX-License-Identifier: GPL-3.0-only
"""Qualify the continuous C04 motorcycle journey to the castle forecourt."""
import argparse
import json
from pathlib import Path

import numpy as np
from osgeo import ogr
from scipy.ndimage import gaussian_filter1d
import shapely
from shapely.geometry import LineString, Point, shape

from geo.archive import digest
from geo.world_collection import DBGT
from tools.c04.corridor_ground import local
from tools.c04.corridor_heights import smooth
from tools.c04.corridor_ride import run
from tools.c04.corridor_sources import road_surface


def diagnostic(session, dbgt, with_stops=True):
    if digest(dbgt) != DBGT:
        raise ValueError("DBGT identity")
    manifest = json.loads((session/"manifest.json").read_bytes())
    features = json.loads((session/"route.geojson").read_bytes())["features"]
    sections = [shape(f["geometry"]) for f in features if f["properties"]["role"] == "primary"]
    projected = LineString([p for part in sections for p in part.coords])
    source_road, _ = road_surface(ogr.Open(str(dbgt)), projected.buffer(26.), "AC_VEI")
    road = local(source_road)
    line = local(projected)
    origin = line.project(Point(manifest["spawn"][:2]))
    junctions = np.cumsum([part.length for part in sections])
    end = junctions[-2] + manifest.get("castle_arrival_chainage_m", 184.)
    s = np.linspace(origin, end, 1 + int(np.ceil((end-origin)/1.24)))
    step = s[1] - s[0]
    xy = shapely.get_coordinates(shapely.line_interpolate_point(line, s))
    fit = xy.copy()
    interior = road.buffer(-.44)
    for sigma in (1.4, 2.4, 3.8, 5.2):
        candidate = gaussian_filter1d(xy, sigma/step, axis=0, mode="nearest")
        use = shapely.covers(interior, shapely.points(candidate))
        fit[use] = candidate[use]
    # Carry the proven steering line through the acute Sant'Agostino bend.
    corner = s - junctions[0]
    strong = gaussian_filter1d(xy, 10.5/step, axis=0, mode="nearest")
    normal = gaussian_filter1d(xy, 2.4/step, axis=0, mode="nearest")
    t = smooth((corner+26)/13) * smooth((37-corner)/20)
    fit[t>0] = (normal + t[:, None]*(strong-normal))[t>0]
    fit[0] = manifest["spawn"][:2]
    track = LineString(fit)
    excursion = track.difference(interior)
    if not excursion.is_empty:
        raise ValueError(f"diagnostic edge clearance {excursion.length:.2f} m: {excursion.wkt[:2000]}")
    names = (("Viale", 355.), ("Mura", junctions[0]+380.),
             ("Beltrami", junctions[2]+58.), ("Cavagnis", junctions[3]+663.),
             ("Castle approach", junctions[-2]+102.))
    stops = [{"name": name, "station_m": track.project(line.interpolate(distance))}
             for name, distance in names] if with_stops else []
    return {"start_part": manifest["start_part"], "spawn": manifest["spawn"],
            "section": "Funicolare Bassa to Via al Castello forecourt", "path_length_m": track.length,
            "minimum_mapped_edge_clearance_m": track.distance(road.boundary),
            "points": fit.tolist(), "scheduled_stops": stops}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--dbgt", required=True, type=Path)
    parser.add_argument("--runner", type=Path, default=Path("build-zone/br_jolt_bike_runner"))
    parser.add_argument("--rolling-only", action="store_true")
    parser.add_argument("--rider-steering", action="store_true")
    args = parser.parse_args()
    ogr.UseExceptions()
    track = diagnostic(args.session, args.dbgt, not args.rolling_only)
    run(args.session.resolve(), args.runner, args.output.resolve(), 1300000, diagnostic=track,
        rider_steering=args.rider_steering)


if __name__ == "__main__":
    main()
