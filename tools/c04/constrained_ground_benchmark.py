#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""GEOS constrained triangulation feasibility, same synthetic C04 oracle.

This is not a real-world compiler. For known analytic inputs, partition an
entire domain by polygonized/noded linework, triangulate each cell using
GEOS, share exact edges, and extrude only authored elevation discontinuities.
No City4CFD dependency or copied code. Explicit discontinuities cannot be
inferred from a bare-earth height raster.
"""
import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import sys

import shapely
from shapely.geometry import Point, Polygon
from shapely.ops import polygonize
try:
    from . import city4cfd_benchmark as oracle
except ImportError:
    import city4cfd_benchmark as oracle

def area_parts(g):
    if g.geom_type=="Polygon":return [g]
    if g.geom_type in ("MultiPolygon","GeometryCollection"):
        return [p for q in g.geoms for p in area_parts(q)]
    return []

def make(case):
    if tuple(shapely.geos_version)<(3,10,0):raise RuntimeError("GEOS >= 3.10 needed")
    # Use one noded arrangement, including building footprint holes. Each
    # cell inherits its class once, then its authored surface height.
    outlines=[oracle.DOMAIN.boundary,oracle.ROAD.boundary,
              oracle.PAVEMENT.boundary,oracle.BUILDING.boundary]
    linework=shapely.union_all(outlines)
    cells=list(polygonize(linework))
    layers={k:[] for k in ("Terrain","Road","Pavement")}
    used=[]
    def z(x,y,layer):
        return 360.+.04*x+.02*y+(oracle.CURB if case=="curb" and layer=="Pavement" else 0.)
    edge_uses=defaultdict(list)
    for cell in cells:
        p=cell.representative_point()
        if not oracle.DOMAIN.covers(p) or oracle.BUILDING.covers(p):continue
        layer=next((k for k,g in oracle.LAYERS.items() if g.covers(p)),"Terrain")
        used.append(cell)
        result=shapely.constrained_delaunay_triangles(cell)
        for tri in area_parts(result):
            if not cell.covers(tri):raise ValueError("triangle escapes authored cell")
            a,b,c=list(tri.exterior.coords)[:3]
            if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])<0:b,c=c,b
            xy=[a,b,c]
            points=tuple((x,y,z(x,y,layer)) for x,y in xy)
            layers[layer].append(points)
            for i,j in ((0,1),(1,2),(2,0)):
                k=tuple(sorted((xy[i],xy[j])))
                edge_uses[k].append((layer,xy[i],xy[j],points[i],points[j]))
    expected=oracle.DOMAIN.difference(oracle.BUILDING)
    if not shapely.union_all(used).equals(expected):raise ValueError("incomplete subdivision")
    step_edges=0
    for edge,uses in edge_uses.items():
        if len(uses)==1:
            from shapely.geometry import LineString
            if not expected.boundary.covers(LineString(edge)):
                raise ValueError("nonconforming subdivision boundary")
            continue
        if len(uses)!=2:raise ValueError("nonmanifold subdivision")
        la,a,b,p,q=uses[0]
        lb,c,d,r,s=uses[1]
        if (a,b)!=(d,c):raise ValueError("inconsistent edge orientation")
        if p==s and q==r:continue
        if case!="curb" or {la,lb}.isdisjoint({"Pavement"}):
            raise ValueError("unapproved height discontinuity")
        # Close the two surface half-edges with oppositely directed faces.
        # This is a true vertical wall, not a flattened ramp or overlapping
        # collider. Preserve the edge endpoints from the surface triangles.
        layers["Pavement"].extend([(q,p,s),(q,s,r)])
        step_edges+=1
    return layers,{"cell_count":len(used),"intentional_vertical_step_edges":step_edges}

def write_obj(path,faces):
    ids={}
    with path.open("x",encoding="utf-8") as f:
        for t in faces:
            for p in t:
                if p in ids:continue
                ids[p]=len(ids)+1
                f.write("v "+" ".join(format(x,".15g") for x in p)+"\n")
        for t in faces:
            f.write("f "+" ".join(str(ids[p]) for p in t)+"\n")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--case",choices=("smooth","curb"),required=True)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    layers,info=make(a.case)
    for name,faces in layers.items():
        write_obj(a.output/("Mesh_"+name+".obj"),faces)
    # Audit the serialized representation, not in-memory geometry.
    actual={name:oracle.parse_obj(a.output/("Mesh_"+name+".obj")) for name in layers}
    report=oracle.audit_faces(actual,a.case)
    report.update(info)
    report.update({"scope":"synthetic_geos_constrained_ground_feasibility_only",
                   "geos_version":shapely.geos_version_string,"shapely_version":shapely.__version__,
                   "building_reconstruction_evaluated":False,
                   "output_sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in a.output.glob("Mesh_*.obj")}})
    oracle.write_json(a.output/"qualification.json",report)
    print(json.dumps({k:v for k,v in report.items() if k!="samples"},sort_keys=True,allow_nan=False))
    return 0 if report["passed"] else 1

if __name__=="__main__":
    sys.exit(main())
