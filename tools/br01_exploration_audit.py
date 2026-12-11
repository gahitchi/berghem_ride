#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Capture actual BR-01 exploration geometry and quantify source boundary gaps.

Run from the existing checkout using the pinned geo Python environment:
    python -m tools.br01_exploration_audit output/<session>

No data acquisition, source modification, native rebuild or launch.
The report describes expected collision footprints, not measured wheel contacts.
"""
import argparse
import json
import math
from pathlib import Path
import tempfile
import zipfile

import shapely
from shapely.geometry import Point, Polygon, box
from shapely.ops import nearest_points
from shapely.strtree import STRtree

from geo.br01_inspect import collect, checked_mesh
from geo.world_mesh import sha256, MAX_PAYLOAD
from geo.world_collection import read_bounded, DBGT

ROOT=Path(__file__).resolve().parents[1]
MAX_REPORT=16*1024*1024
MAX_BUNDLE=64*1024*1024
MAX_TRIANGLES=500000

def surface(parts):
    polygons=[]
    planes=[]
    tile_shapes=[]
    for _,q in parts:
        tile=[]
        for t in q.triangles:
            vs=[q.vertices[i][:3] for i in t[:3]]
            p=Polygon([(v[0],v[2]) for v in vs])
            if not p.is_valid or p.area<=0:
                raise ValueError("non-surface triangle")
            polygons.append(p);planes.append(vs);tile.append(p)
            if len(polygons)>MAX_TRIANGLES:
                raise ValueError("surface audit triangle budget")
        tile_shapes.append(shapely.union_all(tile))
    if not polygons:
        raise ValueError("empty surface")
    return shapely.union_all(tile_shapes),STRtree(polygons),polygons,planes

def nearest_surface(index,point):
    _,tree,polygons,planes=index
    i=int(tree.nearest(point))
    q=nearest_points(point,polygons[i])[1]
    a,b,c=planes[i]
    ux,uz=b[0]-a[0],b[2]-a[2]
    vx,vz=c[0]-a[0],c[2]-a[2]
    dx,dz=q.x-a[0],q.y-a[2]
    det=ux*vz-uz*vx
    u=(dx*vz-dz*vx)/det
    v=(ux*dz-uz*dx)/det
    y=a[1]+u*(b[1]-a[1])+v*(c[1]-a[1])
    return float(point.distance(q)),float(y)

def statistics(values):
    if not values:return None
    v=sorted(values)
    return {"count":len(v),"min":v[0],"median":v[len(v)//2],
            "p95":v[math.ceil(.95*len(v))-1],"max":v[-1]}

def sample_boundary(shape,core,spacing=.5):
    # Intersect the actual boundary with the registered core. Do not sample
    # artificial cut lines along the edges of the rectangular core.
    lines=shape.boundary.intersection(core)
    stack=[lines]
    points=[]
    while stack:
        line=stack.pop()
        if line.geom_type in ("MultiLineString","GeometryCollection"):
            stack.extend(line.geoms)
        elif line.geom_type in ("LineString","LinearRing") and line.length>0:
            n=max(1,math.ceil(line.length/spacing))
            if len(points)+n>20000:raise ValueError("boundary sample budget")
            points.extend(line.interpolate((i+.5)*line.length/n) for i in range(n))
    return points

def seam_report(road_index,other_index,core):
    samples=[]
    for p in sample_boundary(road_index[0],core):
        road_gap,yr=nearest_surface(road_index,p)
        gap,yt=nearest_surface(other_index,p)
        if road_gap>1e-5:raise ValueError("road boundary projection mismatch")
        if gap<=1.:
            samples.append({"xz":[p.x,p.y],"horizontal_gap_m":gap,"other_minus_road_m":yt-yr})
    ranked=sorted(samples,key=lambda v:abs(v["other_minus_road_m"]),reverse=True)
    return {"sample_spacing_max_m":.5,"matching_radius_m":1.,
            "nearby_boundary_samples":len(samples),
            "horizontal_gap_m":statistics([r["horizontal_gap_m"] for r in samples]),
            "absolute_height_difference_m":statistics([abs(r["other_minus_road_m"]) for r in samples]),
            "height_difference_over_0_10_m":sum(abs(r["other_minus_road_m"])>.10 for r in samples),
            "height_difference_over_0_30_m":sum(abs(r["other_minus_road_m"])>.30 for r in samples),
            "worst_samples":ranked[:50],
            "method":"nearest projected triangle at sampled actual road boundary; not seam continuity qualification"}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session",type=Path)
    parser.add_argument("--launch",help="exact graphical launch receipt basename")
    a=parser.parse_args()
    session=a.session.resolve()
    if not session.is_relative_to((ROOT/"output").resolve()) or session==ROOT/"output":
        raise ValueError("session must be below repo/output")
    road=session/"ride"
    session_raw=read_bounded(session/"session.json",4*1024*1024)
    sm=json.loads(session_raw)
    m,groups,_,_,hashes,omissions=collect(road)
    if m.get("detailed_zone",{}).get("id")!="colle-aperto-01" or sm.get("road_sha256")!=m["payload_sha256"]:
        raise ValueError("unexpected registered ride identity")
    if not all(groups.get(k) for k in ("road","pedestrian","terrain","buildings")):
        raise ValueError("missing required audit geometry: "+str(omissions))
    e,n,h=m["origin_east_north_height"]
    e0,n0,e1,n1=m["selection_bounds"]
    core=box(e0-e,n-n1,e1-e,n-n0)
    launch_path=None
    launch=None
    if a.launch:
        if Path(a.launch).name!=a.launch or not a.launch.startswith("launch-") or not a.launch.endswith(".json"):
            raise ValueError("invalid launch receipt basename")
        launch_path=session/"logs"/a.launch
        launch=json.loads(read_bounded(launch_path,MAX_REPORT))
        if launch.get("road_sha256")!=m["payload_sha256"] or launch.get("headless_smoke") is not False:
            raise ValueError("not a matching graphical launch receipt")
    else:
        for path in sorted((session/"logs").glob("launch-*.json"),reverse=True):
            candidate=json.loads(read_bounded(path,MAX_REPORT))
            if candidate.get("road_sha256")==m["payload_sha256"] and candidate.get("headless_smoke") is False:
                launch_path,launch=path,candidate
                break
    if launch is None:raise ValueError("graphical launch receipt required")
    argv=launch["argv"]
    terrain_enabled="--terrain-support="+hashes["terrain"] in argv
    pedestrian_enabled="--pedestrian-support" in argv
    if "--terrain-preview" not in argv:raise ValueError("launch did not request visual terrain")
    print("AUDIT constructing actual projected triangle indexes",flush=True)
    ri=surface(groups["road"]);ti=surface(groups["terrain"]);pi=surface(groups["pedestrian"])
    support=None
    if pedestrian_enabled:
        raw=read_bounded(road/"support"/"manifest.json",4*1024*1024)
        s=json.loads(raw)
        if (s.get("kind")!="br01_experimental_pedestrian_support"
                or s.get("road_payload_sha256")!=m["payload_sha256"]
                or s.get("source_member_sha256")!=DBGT
                or s.get("pedestrian_manifest_sha256")!=hashes["pedestrian"]
                or s.get("collision_candidate") is not True
                or s.get("production_admitted") is not False):
            raise ValueError("support identity")
        q,_=checked_mesh(road/"support"/"mesh.brmesh",s,(e,n,h),2)
        support=surface([("support",q)])
    expected=[ri[0]]
    if terrain_enabled:expected.append(ti[0])
    if support is not None:expected.append(support[0])
    combined=shapely.union_all(expected)
    # Building footprint exclusions are intentionally not interpreted as
    # terrain holes: the total uncovered core includes building interiors.
    x,z,dx,dz=m["spawn"]
    from osgeo import osr
    src=osr.SpatialReference();dst=osr.SpatialReference()
    src.ImportFromEPSG(7791);dst.ImportFromEPSG(4326)
    for s in (src,dst):s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    op=osr.CoordinateTransformation(src,dst)
    lon,lat,*_=op.TransformPoint(e+x,n-z)
    print("AUDIT sampling road-to-terrain and road-to-pavement boundaries",flush=True)
    report={
        "scope":"br01_actual_exploration_geometry_audit",
        "road_sha256":m["payload_sha256"],"origin_east_north_height":[e,n,h],
        "launch_receipt":launch_path.name,"launch_code_commit":launch.get("source_commit"),
        "launch_terrain_support_requested_and_bound":terrain_enabled,
        "launch_pedestrian_support_requested":pedestrian_enabled,
        "spawn_local_xz_heading":[x,z,dx,dz],"spawn_east_north":[e+x,n-z],
        "spawn_wgs84_lon_lat":[lon,lat],"source_selected_road_parts":m["selected_parts"],
        "source_unselected_road_parts":m["unselected_parts"],
        "source_conflicting_road_parts":m["conflicting_parts_excluded"],
        "expected_collision_projection_area_in_core_m2":combined.intersection(core).area,
        "uncovered_core_area_including_building_interiors_m2":core.difference(combined).area,
        "visual_terrain_outside_expected_collision_area_m2":ti[0].intersection(core).difference(combined).area,
        "visual_pedestrian_outside_expected_collision_area_m2":pi[0].intersection(core).difference(combined).area,
        "road_terrain_seam":seam_report(ri,ti,core),
        "road_pedestrian_seam":seam_report(ri,pi,core),
        "overlay_manifest_sha256":hashes,"omissions":omissions,
        "native_contact_continuity_verified":False,"geographic_accuracy_verified":False,
        "production_admitted":False}
    # Keep a bounded, explicit payload subset for offline reproduction.
    # No entire source archive, private home data, or imagery is collected.
    import datetime
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output=session/("exploration-audit-"+stamp+".zip")
    files=[session/"session.json",road/"manifest.json",road/"mesh.brmesh",launch_path]
    log=launch_path.with_suffix(".log")
    if log.is_file():files.append(log)
    if support is not None:files.extend([road/"support"/"manifest.json",road/"support"/"mesh.brmesh"])
    for layer in ("terrain","pedestrian","buildings","walls","retaining"):
        if layer not in groups:continue
        files.append(road/layer/(layer+".json"))
        files.extend(road/layer/name/"mesh.brmesh" for name,_ in groups[layer])
    raw=json.dumps(report,indent=2,sort_keys=True,allow_nan=False).encode()+b"\n"
    if len(raw)>MAX_REPORT or len(files)>400:raise ValueError("audit report budget")
    with tempfile.TemporaryDirectory(dir=session) as tmp:
        staged=Path(tmp)/"receipt.zip"
        total=len(raw)
        with zipfile.ZipFile(staged,"x",compression=zipfile.ZIP_DEFLATED,compresslevel=5) as zf:
            zf.writestr("exploration-audit.json",raw)
            for path in files:
                if not path.resolve().is_relative_to(session) or path.is_symlink():raise ValueError("unsafe capture path")
                data=read_bounded(path,MAX_PAYLOAD if path.suffix==".brmesh" else MAX_REPORT)
                total+=len(data)
                if total>MAX_BUNDLE:raise ValueError("capture budget")
                zf.writestr(path.relative_to(session).as_posix(),data)
        import os
        os.link(staged,output)
    print(json.dumps({k:v for k,v in report.items() if k not in ("road_terrain_seam","road_pedestrian_seam")},sort_keys=True,allow_nan=False))
    for k in ("road_terrain_seam","road_pedestrian_seam"):
        print(k,json.dumps({x:v for x,v in report[k].items() if x!="worst_samples"},sort_keys=True))
    print("EXPLORATION_AUDIT",output)

if __name__=="__main__":
    main()
