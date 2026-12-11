# SPDX-License-Identifier: GPL-3.0-only
"""A municipal named-path guide, never a certified riding alignment."""
import math
from shapely.geometry import LineString

def build_guide(path,origin,start,surface):
    if path.geom_type!="LineString" or path.is_empty or not math.isfinite(start):
        raise ValueError("invalid route guide source")
    east,north,_=origin
    points=[]
    for x,y in path.coords:
        p=(float(x-east),float(north-y))
        if not all(math.isfinite(v) and abs(v)<=10000 for v in p):
            raise ValueError("route guide extent")
        if not points or p!=points[-1]:
            points.append(p)
    if not 2<=len(points)<=4096:
        raise ValueError("route guide point budget")
    segments=[]
    length=0.
    covered=0.
    for a,b in zip(points,points[1:]):
        line=LineString([a,b])
        d=line.length
        c=line.intersection(surface).length
        if not math.isfinite(d) or d<=0 or not math.isfinite(c) or c<0 or c>d+1.e-6:
            raise ValueError("invalid route guide segment coverage")
        c=min(c,d)
        segments.append({"covered":bool(surface.covers(line)),"covered_m":c})
        length+=d
        covered+=c
    if not 0<length<=500.00001:
        raise ValueError("route guide length budget")
    return {"schema_version":1,"street":"Viale delle Mura","points_xz_m":points,
            "segments":segments,"length_m":length,"xy_covered_m":covered,
            "start_chainage_m":float(start),"projection_only":True,
            "continuous_ride_verified":False}
