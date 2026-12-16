# SPDX-License-Identifier: GPL-3.0-only
"""Exercise a geometry-checked diagnostic riding line through the Mura."""
import argparse
import json
from pathlib import Path

import numpy as np
from osgeo import ogr
from scipy.ndimage import gaussian_filter1d
import shapely
from shapely.geometry import LineString, shape
from shapely.ops import substring

from geo.archive import digest
from geo.world_collection import DBGT
from tools.c04.corridor_ground import CELL, local
from tools.c04.corridor_heights import smooth
from tools.c04.corridor_ride import run
from tools.c04.corridor_sources import road_surface


def diagnostic(session, dbgt, short):
    if digest(dbgt) != DBGT:
        raise ValueError("DBGT identity")
    features = json.loads((session / "route.geojson").read_bytes())["features"]
    inbound, mura, outbound = [shape(f["geometry"]) for f in features[:3]]
    approach = substring(inbound, inbound.length-36, inbound.length)
    main = substring(mura, 0, 100.) if short else mura
    projected = [approach, main] if short else [approach, main, substring(outbound, 0, 24.)]
    line = local(LineString([p for part in projected for p in part.coords]))
    s = np.linspace(0, line.length, 1 + int(np.ceil(line.length/.55)))
    step = s[1] - s[0]
    xy = shapely.get_coordinates(shapely.line_interpolate_point(line,s))
    street_turns = gaussian_filter1d(xy, 2.4/step, axis=0, mode="nearest")
    first_turn = gaussian_filter1d(xy, 10.5/step, axis=0, mode="nearest")
    weight = smooth((s-10)/13)*smooth((73-s)/20)
    path = street_turns + weight[:,None]*(first_turn-street_turns)
    path = path[(s>=4) & (s<=line.length-3)]
    ds = ogr.Open(str(dbgt))
    road, _ = road_surface(ds, LineString([p for part in projected for p in part.coords]).buffer(32), "AC_VEI")
    road = local(road)
    track = LineString(path)
    if not road.covers(track.buffer(.45)):
        raise ValueError("diagnostic line leaves mapped pavement")
    fwd = path[2]-path[0]
    fwd /= np.linalg.norm(fwd)
    ix,iz = np.floor(path[0]/CELL).astype(int)
    return {"start_part": f"ground-{ix:+d}-{iz:+d}", "spawn": np.r_[path[0],fwd].tolist(),
            "minimum_mapped_edge_clearance_m": track.distance(road.boundary),
            "path_length_m": track.length, "section": "junction" if short else "junction to Colle Aperto",
            "points": path.tolist()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--dbgt",required=True,type=Path)
    parser.add_argument("--runner",type=Path,default=Path("build-zone/br_jolt_bike_runner"))
    parser.add_argument("--junction-only",action="store_true")
    args = parser.parse_args()
    ogr.UseExceptions()
    track = diagnostic(args.session,args.dbgt,args.junction_only)
    run(args.session,args.runner,args.output, 45000 if args.junction_only else 440000, diagnostic=track)


if __name__ == "__main__":
    main()
