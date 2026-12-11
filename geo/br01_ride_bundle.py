# SPDX-License-Identifier: GPL-3.0-only
"""Package a successfully assembled BR-01 road-only patch for experimental riding.

No terrain, roads outside the source selection, material calibration, or
production admission. Local use; source redistribution review still pending.
"""
import argparse
import json
import math
from pathlib import Path
import re
import shapely
from shapely.geometry import LineString,Polygon
from shapely.ops import substring
from geo.br01_route_guide import build_guide
from geo.br01_surface_evidence import pavement_evidence
from geo.br01_corridor import read_json,route_paths,projected_paths
from geo.ordered_profile import section_path
from geo.world_collection import read_bounded,read_part,DBGT
from geo.world_mesh import Mesh,encode,decode,sha256,publish,MAX_VERTICES,MAX_TRIANGLES

def build(preview,named,junction,output):
    r=json.loads(read_bounded(preview/"preview-receipt.json",2*1024*1024))
    root=preview/"collection"
    raw=read_bounded(root/"collection.json",2*1024*1024)
    m=json.loads(raw)
    if (r.get("collection_available") is not True or r["collection_manifest_sha256"]!=sha256(raw)
            or m.get("source_family")!=["road",DBGT,"AC_VEI"]
            or m.get("production_admitted") is not False or m.get("terrain_road_fusion") is not False
            or m["checks"]["positive_area_overlaps"]!=0):
        raise ValueError("valid road-only preview required")
    n,nh=read_json(named);j,jh=read_json(junction)
    if nh!=r["named_response_sha256"] or jh!=r["junction_response_sha256"]:
        raise ValueError("named route source changed")
    _,middle=route_paths(n,j)
    section=middle["sections"][0]
    if section["street"]!="viale_delle_mura":
        raise ValueError("unexpected route section")
    _,line=projected_paths([{"source_xy":section_path(section)}])[0]
    origin=tuple(m["origin_east_north_height"])
    e,north,h=origin
    verts=[];tris=[];parts=[];seen=set();footprints=[]
    for row in m["parts"]:
        name=row["id"]
        if not isinstance(name,str) or not re.fullmatch(r"AC_VEI-[0-9]+-[0-9]+",name) or name in seen:
            raise ValueError("invalid part identity")
        seen.add(name)
        obj=read_part(root/name)
        mesh=obj["mesh"]
        if (obj["name"]!=name or obj["family"]!=("road",DBGT,"AC_VEI") or mesh.origin!=origin
                or sha256(obj["payload"])!=row["payload_sha256"]):
            raise ValueError("part identity mismatch")
        if len(verts)+len(mesh.vertices)>MAX_VERTICES or len(tris)+len(mesh.triangles)>MAX_TRIANGLES:
            raise ValueError("single-mesh budget exceeded")
        original_raw=read_bounded(root/name/"original-manifest.json",32*1024*1024)
        if sha256(original_raw)!=row["original_manifest_sha256"]:
            raise ValueError("original road attribute manifest digest mismatch")
        original=json.loads(original_raw)
        if (original.get("tile_id")!=name or original.get("source_layer")!="AC_VEI"
                or original.get("source_member_sha256")!=DBGT
                or original.get("payload_sha256")!=row["original_payload_sha256"]):
            raise ValueError("original road attribute identity mismatch")
        evidence=pavement_evidence(original.get("source_attributes",{}))
        first=len(verts);start=len(tris)
        verts.extend((*v[:3],first+i) for i,v in enumerate(mesh.vertices))
        for t in mesh.triangles:
            tris.append((first+t[0],first+t[1],first+t[2],t[3],len(parts)))
            footprints.append(Polygon([(mesh.vertices[i][0],mesh.vertices[i][2]) for i in t[:3]]))
        parts.append({"id":name,"vertex_start":first,"vertex_count":len(mesh.vertices),
            "triangle_start":start,"triangle_count":len(mesh.triangles),"payload_sha256":row["payload_sha256"],
            "original_manifest_sha256":row["original_manifest_sha256"],"original_payload_sha256":row["original_payload_sha256"],"surface_evidence":evidence})
    if not tris or len(tris)!=m["triangles"] or len(verts)!=m["vertices"]:
        raise ValueError("incomplete preview mesh")
    surface=shapely.union_all(footprints)
    if not surface.is_valid or surface.is_empty or abs(math.fsum(p.area for p in footprints)-surface.area)>max(1e-8,surface.area*1e-10):
        raise ValueError("invalid assembled surface")
    # Start on original named path; reject candidates without an initial
    # supported straight corridor. This is not a lane or safe driving claim.
    spawn=None
    start=float(r["chainage_start_m"]);end=float(r["chainage_end_m"])
    for k in range(250):
        s=start+10+2*k
        if s+10>end:break
        a=line.interpolate(s);b=line.interpolate(s+1.4)
        dx,dz=b.x-a.x,a.y-b.y
        d=math.hypot(dx,dz)
        if d<.5:continue
        dx/=d;dz/=d
        x,z=a.x-e,north-a.y
        corridor=LineString([(x-2*dx,z-2*dz),(x+8*dx,z+8*dz)]).buffer(.35)
        if surface.covers(corridor):
            spawn=[x,z,dx,dz]
            break
    if spawn is None:
        raise ValueError("no supported named-path spawn candidate")
    payload=encode(Mesh(origin,tuple(verts),tuple(tris)))
    q=decode(payload)
    guide=build_guide(substring(line,s,end),origin,s,surface)
    report={"schema_version":1,"kind":"br01_experimental_road_riding","tile_id":"br01-mura-road-only",
            "source_member_sha256":DBGT,"source_crs":"EPSG:7791","source_collection_sha256":sha256(raw),
            "origin_east_north_height":list(origin),"payload_sha256":sha256(payload),"payload_bytes":len(payload),
            "vertex_count":len(q.vertices),"triangle_count":len(q.triangles),"parts":parts,
            "triangle_source_key":"index into parts; local triangle index is global minus triangle_start",
            "spawn":spawn,"spawn_chainage_m":s,"route_guide":guide,"diagnostic_geometry":True,"production_admitted":False,
            "surface_appearance_candidate":True,"road_markings_verified":False,
            "terrain_road_fusion":False,"geographic_accuracy_verified":False,"vertical_datum_verified":False,
            "source_rights_reviewed":False,"zontes_admitted":False,"gameplay_verified":False}
    publish(output,payload,report)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("preview",type=Path)
    p.add_argument("--named",type=Path,required=True)
    p.add_argument("--junction",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    r=build(a.preview,a.named,a.junction,a.output)
    print(json.dumps({k:r[k] for k in ("kind","payload_sha256","vertex_count","triangle_count","production_admitted","gameplay_verified")},sort_keys=True))

if __name__=="__main__":
    main()
