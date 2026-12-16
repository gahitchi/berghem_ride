# SPDX-License-Identifier: GPL-3.0-only
"""Ride the western C04 connection using a diagnostic line inside mapped pavement."""

import argparse
import json
from pathlib import Path

import numpy as np
from osgeo import ogr
from scipy.ndimage import gaussian_filter1d
import shapely
from shapely.geometry import LineString, Point, shape
from shapely.ops import substring

from geo.archive import digest
from geo.world_collection import DBGT
from tools.c04.corridor_ground import CELL, FOOTPRINT, local
from tools.c04.corridor_ride import run
from tools.c04.corridor_sources import road_surface


def diagnostic(session, dbgt):
    if digest(dbgt) != DBGT:
        raise ValueError("DBGT identity")
    source = json.loads((session/"route.geojson").read_bytes())["features"]
    incoming, square, beltrami, cavagnis, vigilio = [shape(f["geometry"]) for f in source[1:6]]
    segments = (substring(incoming, incoming.length-31., incoming.length), square, beltrami, cavagnis, vigilio)
    projected = LineString([p for part in segments for p in part.coords])
    ds = ogr.Open(str(dbgt))
    road, _ = road_surface(ds,projected.buffer(24.),"AC_VEI")
    road = local(road)
    line = local(projected)
    s = np.linspace(0.,line.length,1+int(np.ceil(line.length/.66)))
    step = s[1]-s[0]
    xy = shapely.get_coordinates(shapely.line_interpolate_point(line,s))
    interior = road.buffer(-.44)
    # Prefer broad steering transitions. Use narrower smoothing only where
    # needed to stay behind the surveyed edges, such as a walled hairpin.
    result = xy.copy()
    for sigma in (1.4,2.4,3.8,5.2):
        candidate = gaussian_filter1d(xy,sigma/step,axis=0,mode="nearest")
        use = shapely.covers(interior,shapely.points(candidate))
        result[use] = candidate[use]
    result = result[(s>=4.) & (s<=line.length-6.)]
    track = LineString(result)
    if not interior.covers(track):
        gaps = track.difference(interior)
        raise ValueError(f"diagnostic approaches too close to the mapped edge: {gaps.wkt[:900]}")
    heading = result[2]-result[0]
    heading /= np.linalg.norm(heading)
    ix,iz = np.floor(result[0]/CELL).astype(int)
    start = "colle-aperto" if FOOTPRINT.contains(Point(result[0])) else f"ground-{ix:+d}-{iz:+d}"
    return {"start_part": start, "spawn": np.r_[result[0],heading].tolist(),
            "section": "Colle Aperto to San Vigilio", "path_length_m": track.length,
            "minimum_mapped_edge_clearance_m": track.distance(road.boundary), "points": result.tolist()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--dbgt",required=True,type=Path)
    parser.add_argument("--runner",type=Path,default=Path("build-zone/br_jolt_bike_runner"))
    args = parser.parse_args()
    ogr.UseExceptions()
    track = diagnostic(args.session,args.dbgt)
    run(args.session,args.runner,args.output, 490000, diagnostic=track)


if __name__ == "__main__":
    main()
