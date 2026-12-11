# SPDX-License-Identifier: GPL-3.0-only
"""Explicit experimental pedestrian support from accepted visual source surfaces.

No terrain, buildings, kerbs, stairs, or inferred connectivity. Keep original
geometry unchanged and use the same static mesh solver as the road.
"""
import argparse
import json
import math
from pathlib import Path
import shapely
from geo.br01_pedestrian_overlay import road_identity,read_pedestrian,footprint
from geo.world_collection import read_bounded,DBGT
from geo.world_mesh import Mesh,encode,decode,sha256,publish,MAX_PAYLOAD,MAX_VERTICES,MAX_TRIANGLES

MAX_GRADE=.50

def grade_ok(vertices,t):
    a,b,c=(vertices[i] for i in t[:3])
    u=[b[i]-a[i] for i in range(3)]
    v=[c[i]-a[i] for i in range(3)]
    x=u[1]*v[2]-u[2]*v[1]
    y=u[2]*v[0]-u[0]*v[2]
    z=u[0]*v[1]-u[1]*v[0]
    return y>0 and math.hypot(x,z)<=MAX_GRADE*y

def select_support(q,rows):
    """Validate feature spans before choosing complete source parts."""
    verts=[];tris=[];selected=[];rejected=[];nv=nt=0
    for row in rows:
        v0,n,t0,m=(row[k] for k in ("vertex_start","vertex_count","triangle_start","triangle_count"))
        if any(type(x) is not int for x in (v0,n,t0,m)) or v0!=nv or t0!=nt or n<1 or m<1 or v0+n>len(q.vertices) or t0+m>len(q.triangles):
            raise ValueError("invalid pedestrian feature ranges")
        tt=q.triangles[t0:t0+m]
        if any(i<v0 or i>=v0+n for t in tt for i in t[:3]):
            raise ValueError("triangle outside pedestrian feature")
        if any(t[3]!=0 or t[4]!=len(selected)+len(rejected) for t in tt):
            raise ValueError("unexpected pedestrian source keys")
        nv+=n;nt+=m
        ident={"feature_id":row["feature_id"],"source_part":row["source_part"]}
        if row.get("bounded_road_clip",False) is True:
            rejected.append({**ident,"reason":"bounded_road_clip_visual_only_pending_seam_qualification"})
            continue
        if not all(grade_ok(q.vertices,t) for t in tt):
            rejected.append({**ident,"reason":"nonupward_or_grade_above_candidate_limit"})
            continue
        selected.append({**ident,"vertex_start":len(verts),"vertex_count":n,
                         "triangle_start":len(tris),"triangle_count":m})
        start=len(verts)
        verts.extend((*v[:3],start+i) for i,v in enumerate(q.vertices[v0:v0+n]))
        tris.extend((start+t[0]-v0,start+t[1]-v0,start+t[2]-v0,0,len(selected)-1) for t in tt)
    if nv!=len(q.vertices) or nt!=len(q.triangles):
        raise ValueError("incomplete pedestrian feature inventory")
    return verts,tris,selected,rejected

def build(road):
    m,road_mesh=road_identity(road)
    root=road/"pedestrian"
    evidence=read_pedestrian(road,m["payload_sha256"],road_mesh.origin)
    if evidence is None:
        raise ValueError("pedestrian overlay required")
    _,manifest_sha=evidence
    raw=read_bounded(root/"pedestrian.json",4*1024*1024)
    if sha256(raw)!=manifest_sha:
        raise ValueError("pedestrian manifest changed")
    source=json.loads(raw)
    vertices=[];triangles=[];selected=[];rejected=[]
    for row in source["parts"]:
        data=read_bounded(root/row["id"]/"mesh.brmesh",MAX_PAYLOAD)
        if sha256(data)!=row["payload_sha256"]:
            raise ValueError("pedestrian payload changed")
        q=decode(data)
        if q.origin!=road_mesh.origin or q.version!=2 or len(q.vertices)!=row["vertex_count"] or len(q.triangles)!=row["triangle_count"]:
            raise ValueError("pedestrian source geometry mismatch")
        vv,tt,ss,rr=select_support(q,row["features"])
        if len(vertices)+len(vv)>MAX_VERTICES or len(triangles)+len(tt)>MAX_TRIANGLES:
            raise ValueError("single support body budget")
        v0,t0,s0=len(vertices),len(triangles),len(selected)
        vertices.extend((*v[:3],v0+i) for i,v in enumerate(vv))
        triangles.extend((v0+t[0],v0+t[1],v0+t[2],0,s0+t[4]) for t in tt)
        selected.extend({**r,"vertex_start":r["vertex_start"]+v0,"triangle_start":r["triangle_start"]+t0,
                         "source_batch":row["id"],"source_payload_sha256":sha256(data)} for r in ss)
        rejected.extend(rr)
    if not triangles:
        raise ValueError("no pedestrian support candidates")
    payload=encode(Mesh(road_mesh.origin,tuple(vertices),tuple(triangles),2))
    q=decode(payload)
    shape=footprint(q)
    if shape.intersection(footprint(road_mesh)).area>0:
        raise ValueError("support overlaps road")
    report={"schema_version":1,"kind":"br01_experimental_pedestrian_support",
            "source_member_sha256":DBGT,"road_payload_sha256":m["payload_sha256"],
            "pedestrian_manifest_sha256":manifest_sha,"origin_east_north_height":list(q.origin),
            "payload_bytes":len(payload),"payload_sha256":sha256(payload),
            "vertex_count":len(q.vertices),"triangle_count":len(q.triangles),
            "selected_parts":selected,"rejected_parts":rejected,"max_grade":MAX_GRADE,
            "surface_overlap_checked":True,"production_admitted":False,
            "collision_candidate":True,"gameplay_verified":False,"physical_connectivity_verified":False,
            "terrain_road_fusion":False,"legal_access_verified":False,"material_calibrated":False}
    publish(road/"support",payload,report)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("road",type=Path)
    a=p.parse_args()
    r=build(a.road)
    print(json.dumps({k:r[k] for k in ("kind","vertex_count","triangle_count","payload_sha256","production_admitted")},sort_keys=True))
if __name__=="__main__":
    main()
