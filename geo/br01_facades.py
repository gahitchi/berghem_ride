# SPDX-License-Identifier: GPL-3.0-only
"""Candidate chassis-only collision using exact visible UN_VOL facade faces.

No roofs, inferred geometry, collision with unresolved overlaps, or production
admission. Require verified source-bundle identity and unchanged local frame.
"""
import argparse
import json
import math
from pathlib import Path
import re
import shapely
from shapely.geometry import Polygon
from shapely.strtree import STRtree
from geo.br01_pedestrian_overlay import road_identity,read_pedestrian,footprint
from geo.world_collection import read_bounded,DBGT
from geo.world_mesh import Mesh,encode,decode,sha256,publish,MAX_PAYLOAD,MAX_VERTICES,MAX_TRIANGLES

MAX_FEATURES=4096
MAX_PAIRS=200000
MAX_BYTES=32*1024*1024

def extract_faces(q,row,index):
    v,n,t,m=(row[k] for k in ("vertex_start","vertex_count","triangle_start","triangle_count"))
    if any(type(x) is not int for x in (v,n,t,m)) or min(v,t)<0 or min(n,m)<1 or v+n>len(q.vertices) or t+m>len(q.triangles):
        raise ValueError("invalid building ranges")
    elevated=row.get("source_type")=="04" and row.get("underpass_intrados_visual_only") is True
    if (row.get("source_type")!="01" and not elevated) or row.get("extrusion_type") not in ("01","02"):
        raise ValueError("unsupported building source class")
    if row.get("source_type")=="01" and row.get("underpass_intrados_visual_only",False) is not False:
        raise ValueError("ground-supported shell incorrectly marked elevated")
    roof=[];walls=[];underside=[]
    for face in q.triangles[t:t+m]:
        if any(i<v or i>=v+n for i in face[:3]) or face[3]!=0 or face[4]!=index:
            raise ValueError("building source range/key mismatch")
        a,b,c=(q.vertices[i] for i in face[:3])
        u=[b[i]-a[i] for i in range(3)];w=[c[i]-a[i] for i in range(3)]
        normal=(u[1]*w[2]-u[2]*w[1],u[2]*w[0]-u[0]*w[2],u[0]*w[1]-u[1]*w[0])
        if normal[1]>0:
            roof.append(Polygon([(p[0],p[2]) for p in (a,b,c)]))
        elif normal[1]==0 and math.hypot(normal[0],normal[2])>0:
            walls.append(face)
        elif normal[1]<0 and elevated:
            underside.append(Polygon([(p[0],p[2]) for p in (a,b,c)]))
        else:
            raise ValueError("unexpected shell face orientation")
    if not roof or not walls or (elevated and not underside):raise ValueError("incomplete extrusion shell")
    shape=shapely.union_all(roof)
    if not shape.is_valid or shape.is_empty or abs(math.fsum(p.area for p in roof)-shape.area)>max(1e-8,shape.area*1e-10):
        raise ValueError("invalid building footprint")
    if elevated:
        base=shapely.union_all(underside)
        if not base.equals(shape) or abs(math.fsum(p.area for p in underside)-base.area)>max(1e-8,base.area*1e-10):
            raise ValueError("underpass underside footprint mismatch")
    # Require every vertical face to lie on the actual exterior/courtyard
    # boundary. No inferred base or collision surface behind the rendered wall.
    from shapely.geometry import LineString
    for face in walls:
        points=sorted({(q.vertices[i][0],q.vertices[i][2]) for i in face[:3]})
        if len(points)!=2 or not shape.boundary.covers(LineString(points)):
            raise ValueError("facade not on extrusion boundary")
    return shape,walls

def conflict_indices(shapes,occupied):
    tree=STRtree(shapes);bad={};pairs=0
    for i,shape in enumerate(shapes):
        if shape.intersection(occupied).area>0:
            bad.setdefault(i,[]).append("road_or_pedestrian_overlap")
        for j0 in tree.query(shape):
            j=int(j0)
            if j<=i:continue
            pairs+=1
            if pairs>MAX_PAIRS:raise ValueError("building pair budget")
            if shape.intersection(shapes[j]).area>0:
                bad.setdefault(i,[]).append("building_overlap")
                bad.setdefault(j,[]).append("building_overlap")
    return bad

def build(road):
    m,ground=road_identity(road)
    root=road/"buildings"
    raw=read_bounded(root/"buildings.json",4*1024*1024)
    visual=json.loads(raw)
    if (visual.get("kind")!="br01_volumetric_building_overlay" or visual.get("source_layer")!="UN_VOL"
            or visual.get("source_member_sha256")!=DBGT or visual.get("road_payload_sha256")!=m["payload_sha256"]
            or visual.get("origin_east_north_height")!=list(ground.origin)
            or visual.get("visual_only") is not True or visual.get("collision_enabled") is not False
            or visual.get("production_admitted") is not False or visual.get("surface_model")!="source_extrusion_envelope"):
        raise ValueError("building overlay identity mismatch")
    ped=read_pedestrian(road,m["payload_sha256"],ground.origin)
    occupied=footprint(ground)
    if ped is not None:occupied=shapely.union_all([occupied,ped[0]])
    candidates=[];shapes=[];rejected=[];seen=set();total=0
    rows=visual["parts"]
    if not isinstance(rows,list) or not 1<=len(rows)<=64:raise ValueError("building batch budget")
    for row in rows:
        ident=row["id"]
        if not isinstance(ident,str) or not re.fullmatch(r"buildings-[0-9]{3}",ident) or ident in seen:
            raise ValueError("building batch identity")
        seen.add(ident)
        data=read_bounded(root/ident/"mesh.brmesh",MAX_PAYLOAD)
        total+=len(data);q=decode(data)
        if (total>MAX_BYTES or len(data)!=row["payload_bytes"] or sha256(data)!=row["payload_sha256"]
                or q.version!=2 or q.origin!=ground.origin or len(q.vertices)!=row["vertex_count"] or len(q.triangles)!=row["triangle_count"]):
            raise ValueError("building payload identity")
        nv=nt=0
        for index,f in enumerate(row["features"]):
            if f["vertex_start"]!=nv or f["triangle_start"]!=nt:raise ValueError("noncontiguous shell inventory")
            key={"source_batch":ident,"feature_id":f["feature_id"],"source_part":f["source_part"]}
            # An invalid shell aborts the collision bundle: its unknown
            # footprint must not silently disappear from overlap analysis.
            shape,faces=extract_faces(q,f,index)
            nv+=f["vertex_count"];nt+=f["triangle_count"]
            if f.get("underpass_intrados_visual_only") is True:
                rejected.append({**key,"reasons":["elevated_underpass_visual_only"]})
                continue
            candidates.append((key,q,faces));shapes.append(shape)
            if len(candidates)>MAX_FEATURES:raise ValueError("building feature budget")
        if nv!=len(q.vertices) or nt!=len(q.triangles):raise ValueError("incomplete shell inventory")
    if total!=visual["payload_bytes"]:raise ValueError("building aggregate size mismatch")
    bad=conflict_indices(shapes,occupied)
    vertices=[];triangles=[];selected=[]
    for i,(key,q,faces) in enumerate(candidates):
        if i in bad:
            rejected.append({**key,"reasons":sorted(set(bad[i]))});continue
        start=len(vertices);first=len(triangles);lookup={}
        for face in faces:
            for j in face[:3]:
                if j not in lookup:
                    lookup[j]=len(vertices)
                    vertices.append((*q.vertices[j][:3],len(vertices)))
            triangles.append((*(lookup[j] for j in face[:3]),0,len(selected)))
        selected.append({**key,"vertex_start":start,"vertex_count":len(vertices)-start,
                         "triangle_start":first,"triangle_count":len(triangles)-first})
        if len(vertices)>MAX_VERTICES or len(triangles)>MAX_TRIANGLES:raise ValueError("facade collision budget")
    if not triangles:raise ValueError("no nonconflicting facade candidates")
    payload=encode(Mesh(ground.origin,tuple(vertices),tuple(triangles),2))
    report={"schema_version":1,"kind":"br01_experimental_facade_collision",
            "source_member_sha256":DBGT,"road_payload_sha256":m["payload_sha256"],
            "buildings_manifest_sha256":sha256(raw),"pedestrian_manifest_sha256":None if ped is None else ped[1],
            "origin_east_north_height":list(ground.origin),"payload_sha256":sha256(payload),"payload_bytes":len(payload),
            "vertex_count":len(vertices),"triangle_count":len(triangles),"selected_parts":selected,"rejected_parts":rejected,
            "surface_overlap_checked":True,"collision_candidate":True,"chassis_only":True,
            "production_admitted":False,"gameplay_verified":False,"terrain_road_fusion":False,"material_calibrated":False}
    publish(road/"facades",payload,report)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("road",type=Path)
    a=p.parse_args()
    r=build(a.road)
    print(json.dumps({k:r[k] for k in ("kind","vertex_count","triangle_count","payload_sha256","production_admitted")},sort_keys=True))
if __name__=="__main__":
    main()
