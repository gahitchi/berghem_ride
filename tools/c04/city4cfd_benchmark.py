#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Independent synthetic feasibility gate for external City4CFD 0.8.2.

No Bergamo imagery or data is consumed; no game world is generated. Input is
a known sloping analytic surface in projected metres, plus an intentional
12 cm curb in the second case. Check emitted OBJ without repairing it.
"""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import sys
import tempfile

import shapely
from shapely.geometry import Polygon, Point, box, mapping
from shapely.strtree import STRtree

ORIGIN=(551200.,5061600.)
DOMAIN=box(-32.,-22.,32.,22.)
CORE=box(-25.,-18.,25.,18.)
ROAD=box(-28.,-4.,28.,4.)
PAVEMENT=shapely.union_all([box(-28.,-6.,28.,-4.),box(-28.,4.,28.,6.)])
BUILDING=box(-18.,10.,-10.,15.)
LAYERS={"Road":ROAD,"Pavement":PAVEMENT}
AREA_TOL=.02
EDGE_TOL=.001
HEIGHT_TOL=.01
CURB=.12
MAX_OBJ_BYTES=32*1024*1024
MAX_FACES=150000
UPSTREAM="b0763985b03b90d3e58665a9632ae543f725e17d"

def write_json(path,value):
    with path.open("x",encoding="utf-8") as f:
        json.dump(value,f,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")

def height(x,y,case):
    return 360.+.04*x+.02*y+(CURB if case=="curb" and PAVEMENT.covers(Point(x,y)) else 0.)

def features(path,shapes,props=None):
    from shapely.affinity import translate
    fs=[]
    for i,g in enumerate(shapes):
        fs.append({"type":"Feature","properties":{"id":str(i),**(props or {})},
                   "geometry":mapping(translate(g,*ORIGIN))})
    write_json(path,{"type":"FeatureCollection","crs":{"type":"name","properties":{"name":"EPSG:7791"}},"features":fs})

def prepare(root,case):
    root.mkdir(parents=True,exist_ok=False)
    (root/"result").mkdir()
    features(root/"road.geojson",[ROAD])
    features(root/"pavement.geojson",list(PAVEMENT.geoms))
    features(root/"building.geojson",[BUILDING],{"height":6.})
    # 1 m lattice, deliberately include samples on both sides of curb edges
    # without duplicate XY values at two heights (unsupported 2.5D input).
    coordinates={(float(x),float(y)) for x in range(-33,34) for y in range(-23,24)}
    if case=="curb":
        coordinates.update((float(x),y+offset) for x in range(-27,28)
                           for y in (-6.,-4.,4.,6.) for offset in (-.05,.05))
    with (root/"ground.xyz").open("x") as out:
        for x,y in sorted(coordinates):
            out.write(f"{ORIGIN[0]+x:.3f} {ORIGIN[1]+y:.3f} {height(x,y,case):.6f}\n")
    domain=[[x+ORIGIN[0],y+ORIGIN[1]] for x,y in list(DOMAIN.exterior.coords)[:-1]]
    influence=box(-30.,-20.,30.,20.)
    assert DOMAIN.contains(influence) and influence.covers(BUILDING)
    influence_coords=[[x+ORIGIN[0],y+ORIGIN[1]] for x,y in list(influence.exterior.coords)[:-1]]
    config={"point_clouds":{"ground":"ground.xyz"},
            "polygons":[{"type":"Building","path":"building.geojson","unique_id":"id",
                         "height_attribute":"height","height_attribute_advantage":True},
                        {"type":"SurfaceLayer","path":"road.geojson","layer_name":"Road"},
                        {"type":"SurfaceLayer","path":"pavement.geojson","layer_name":"Pavement"}],
            "reconstruction_regions":[{"influence_region":influence_coords,"lod":"1.2"}],
            "point_of_interest":list(ORIGIN),"domain_bnd":domain,"top_height":100.,
            "buffer_region":5,"reconstruct_boundaries":False,"terrain_thinning":0,
            "building_percentile":90,"edge_max_len":1,
            "output_file_name":"Mesh","output_format":"obj","output_separately":True,
            "output_log":True,"log_name":"reconstruction.log"}
    write_json(root/"config.json",config)
    write_json(root/"fixture.json",{"scope":"synthetic_only","case":case,"origin":ORIGIN,
              "plane":"z=360+0.04*x+0.02*y","curb_m":CURB if case=="curb" else 0.,
              "upstream_commit":UPSTREAM,"core_bounds":CORE.bounds,
              "ground_samples":len(coordinates),"config_sha256":hashlib.sha256((root/"config.json").read_bytes()).hexdigest()})

def parse_obj(path):
    if not path.is_file() or path.stat().st_size>MAX_OBJ_BYTES:
        raise ValueError("missing or oversized OBJ: "+path.name)
    vertices=[];faces=[]
    with path.open() as f:
        for line in f:
            s=line.split()
            if not s or s[0].startswith("#") or s[0] in ("g","o"):continue
            if s[0]=="v" and len(s)==4:
                p=tuple(map(float,s[1:]))
                if not all(math.isfinite(x) and abs(x)<10000 for x in p):
                    raise ValueError("unexpected OBJ coordinate frame")
                vertices.append(p)
                if len(vertices)>MAX_FACES*3:raise ValueError("vertex budget")
            elif s[0]=="f" and len(s)==4:
                ids=[int(x) for x in s[1:]]
                if len(set(ids))!=3 or min(ids)<1 or max(ids)>len(vertices):
                    raise ValueError("invalid indexed face")
                faces.append(tuple(vertices[i-1] for i in ids))
                if len(faces)>MAX_FACES:raise ValueError("face budget")
            else:raise ValueError("unexpected OBJ record "+s[0])
    if not faces:raise ValueError("empty OBJ: "+path.name)
    return faces

def audit_faces(layers,case):
    # OBJ output from the pinned implementation is ENZ relative to POI.
    # No snapping, welding, clipping repair or re-triangulation. Exact 3D
    # coordinate keys compare boundary edges even across separate OBJ files.
    expected=CORE.difference(BUILDING)
    boundary=expected.boundary
    shapes={};edges=Counter();directions=Counter();faces=[];planes=[];vertical=0
    degenerate=0;downward=0;terrain_height_errors=[]
    seen_faces=set();duplicate_faces=0
    for layer,triangles in layers.items():
        polys=[]
        for t in triangles:
            key=tuple(sorted(t))
            if key in seen_faces:duplicate_faces+=1
            seen_faces.add(key)
            a,b,c=t
            u=[b[i]-a[i] for i in range(3)];v=[c[i]-a[i] for i in range(3)]
            cross=(u[1]*v[2]-u[2]*v[1],u[2]*v[0]-u[0]*v[2],u[0]*v[1]-u[1]*v[0])
            if math.hypot(*cross)<1e-10:
                degenerate+=1;continue
            for p,q in zip(t,(b,c,a)):
                key=tuple(sorted((p,q)))
                edges[key]+=1;directions[key]+=1 if p<q else -1
            if abs(cross[2])<1e-10:
                vertical+=1;continue
            if cross[2]<0:downward+=1
            p=Polygon([v[:2] for v in t])
            if not p.is_valid or p.area<=0:raise ValueError("invalid face")
            polys.append(p);faces.append(p);planes.append(t)
            if len(faces)>MAX_FACES:raise ValueError("aggregate face budget")
            if case=="smooth":
                for x,y,z in t:
                    if CORE.covers(Point(x,y)):
                        terrain_height_errors.append(abs(z-height(x,y,case)))
        if not polys:raise ValueError("no projected layer faces: "+layer)
        shapes[layer]=shapely.union_all(polys)
    union=shapely.union_all(list(shapes.values()))
    # Count projected multiplicity within the traversable reference area.
    covered=union.intersection(expected)
    overlap=max(0.,math.fsum(p.intersection(expected).area for p in faces)-covered.area)
    missing=expected.difference(union).area
    # Building interior coverage is recorded but not required; both closed
    # exterior ground and continuous substrate are admissible here.
    unpaired=nonmanifold=orientation=0
    for (a,b),count in edges.items():
        mid=Point((a[0]+b[0])/2,(a[1]+b[1])/2)
        if not expected.contains(mid) or boundary.distance(mid)<=EDGE_TOL:continue
        if count==1:unpaired+=1
        elif count!=2:nonmanifold+=1
        elif directions[(a,b)]!=0:orientation+=1
    layer_errors={}
    for layer,g in LAYERS.items():
        layer_errors[layer]=shapes[layer].intersection(expected).symmetric_difference(g.intersection(expected)).area
    # Query actual output triangles; the curb test deliberately checks
    # surface height on either side of the discontinuity rather than merely
    # relying on labels or vertex presence.
    tree=STRtree(faces)
    def sample(x,y):
        point=Point(x,y);values=[]
        for index in tree.query(point):
            i=int(index)
            if not faces[i].covers(point):continue
            a,b,c=planes[i]
            ux,uy=b[0]-a[0],b[1]-a[1]
            vx,vy=c[0]-a[0],c[1]-a[1]
            det=ux*vy-uy*vx
            s,t=x-a[0],y-a[1]
            r=(s*vy-t*vx)/det;w=(ux*t-uy*s)/det
            values.append(a[2]+r*(b[2]-a[2])+w*(c[2]-a[2]))
        if not values or max(values)-min(values)>EDGE_TOL:return None
        return min(values)
    checks=[]
    for x in (-20.,-10.,0.,10.,20.):
        for y in (-10.,-6.05,-5.95,-4.05,-3.95,0.,3.95,4.05,5.95,6.05,9.):
            actual=sample(x,y)
            checks.append({"xy":[x,y],"expected_z":height(x,y,case),"actual_z":actual,
                           "error_m":None if actual is None else abs(actual-height(x,y,case))})
    errors=[r["error_m"] for r in checks if r["error_m"] is not None]
    max_error=max(errors,default=None)
    all_samples=all(r["error_m"] is not None and r["error_m"]<=HEIGHT_TOL for r in checks)
    topo=(missing<=AREA_TOL and overlap<=AREA_TOL and unpaired==nonmanifold==orientation==degenerate==downward==duplicate_faces==0
          and all(v<=AREA_TOL for v in layer_errors.values()))
    plane_ok=case!="smooth" or (bool(terrain_height_errors) and max(terrain_height_errors)<=HEIGHT_TOL)
    # A sampled step alone is not a proper kerb: require actual vertical
    # triangles as well. Curbs remain a separate capability test.
    curb_ok=case!="curb" or vertical>0
    return {"scope":"synthetic_city4cfd_feasibility_only","case":case,
            "projected_faces":len(faces),"vertical_faces":vertical,
            "missing_accessible_m2":missing,"overlap_accessible_m2":overlap,
            "layer_symmetric_difference_m2":layer_errors,"unpaired_interior_edges":unpaired,
            "nonmanifold_interior_edges":nonmanifold,"inconsistent_interior_edges":orientation,
            "degenerate_faces":degenerate,"downward_faces":downward,"duplicate_faces":duplicate_faces,
            "max_sample_height_error_m":max_error,
            "max_smooth_vertex_height_error_m":max(terrain_height_errors,default=None),
            "samples":checks,"topology_passed":topo,"height_samples_passed":all_samples,
            "smooth_plane_passed":plane_ok,"curb_vertical_faces_present":curb_ok,
            "passed":topo and all_samples and plane_ok and curb_ok,
            "limits":{"area_m2":AREA_TOL,"boundary_m":EDGE_TOL,"height_m":HEIGHT_TOL},
            "real_geography_verified":False,"native_collision_verified":False,"production_admitted":False}

def audit(root,case):
    layers={}
    for name in ("Terrain","Road","Pavement"):
        layers[name]=parse_obj(root/"result"/("Mesh_"+name+".obj"))
    # Presence of the independently reconstructed test building is a separate
    # check, not certification of its architecture or full shell validity.
    buildings=parse_obj(root/"result"/"Mesh_Buildings.obj")
    r=audit_faces(layers,case)
    r["building_faces"]=len(buildings)
    r["source_commit"]=UPSTREAM
    r["output_sha256"]={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in sorted((root/"result").glob("Mesh_*.obj"))
                       if p.stat().st_size<=MAX_OBJ_BYTES}
    write_json(root/"qualification.json",r)
    print(json.dumps({k:v for k,v in r.items() if k!="samples"},sort_keys=True,allow_nan=False))
    return 0 if r["passed"] else 1

def self_test():
    # Build a small independent analytic fixture with shared rectangular
    # lattice vertices. Include all exact material boundaries and building
    # footprint; do not rely on the candidate mesher for expected results.
    xs=(-32.,-28.,-25.,-18.,-10.,25.,28.,32.)
    ys=(-22.,-18.,-6.,-4.,4.,6.,10.,15.,18.,22.)
    layers={k:[] for k in ("Terrain","Road","Pavement")}
    for x,u in zip(xs,xs[1:]):
        for y,v in zip(ys,ys[1:]):
            mid=Point((x+u)/2,(y+v)/2)
            if BUILDING.contains(mid):continue
            layer=next((k for k,g in LAYERS.items() if g.covers(mid)),"Terrain")
            corners=[(a,b,height(a,b,"smooth")) for a,b in ((x,y),(u,y),(u,v),(x,v))]
            a,b,c,d=corners;layers[layer].extend([(a,b,c),(a,c,d)])
    good=audit_faces(layers,"smooth")
    assert good["passed"],good
    bad={k:list(v) for k,v in layers.items()}
    bad["Road"].pop(len(bad["Road"])//2)
    assert not audit_faces(bad,"smooth")["passed"],"missing triangle accepted"
    bad={k:list(v) for k,v in layers.items()}
    interior=next(t for t in bad["Road"] if CORE.contains(Polygon([v[:2] for v in t])))
    bad["Road"].append(interior)
    duplicate=audit_faces(bad,"smooth")
    assert not duplicate["passed"] and duplicate["duplicate_faces"]==1 and duplicate["overlap_accessible_m2"]>AREA_TOL,duplicate
    # An out-of-core duplicate is also invalid even if the core projection
    # has no additional overlap.
    bad={k:list(v) for k,v in layers.items()}
    bad["Road"]+=bad["Road"][:1]
    duplicate=audit_faces(bad,"smooth")
    assert not duplicate["passed"] and duplicate["duplicate_faces"]==1,duplicate
    bad={k:list(v) for k,v in layers.items()}
    bad["Road"]=[tuple((x,y,z+.2) for x,y,z in t) for t in bad["Road"]]
    assert not audit_faces(bad,"smooth")["passed"],"broken height/seam accepted"
    assert not audit_faces(layers,"curb")["passed"],"flattened curb accepted"
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)/"fixture"
        prepare(root,"smooth")
        assert (root/"config.json").is_file() and (root/"ground.xyz").stat().st_size>0
    print("C04 BENCHMARK SELF-TEST PASS (auditor and fixture only; not City4CFD)")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("prepare","audit","self-test"))
    p.add_argument("directory",type=Path,nargs="?")
    p.add_argument("--case",choices=("smooth","curb"),default="smooth")
    a=p.parse_args()
    if a.action=="self-test":self_test();return 0
    if a.directory is None:p.error("directory required")
    if a.action=="prepare":prepare(a.directory,a.case);return 0
    return audit(a.directory,a.case)

if __name__=="__main__":
    sys.exit(main())
