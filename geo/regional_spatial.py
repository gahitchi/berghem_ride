# SPDX-License-Identifier: GPL-3.0-only
"""Bounded visual spatial batches, with whole-part ownership and extent index."""
import json
import math
import re
from collections import defaultdict
from geo.world_mesh import Mesh,encode,decode,sha256,MAX_VERTICES,MAX_TRIANGLES
from geo.world_collection import DBGT
from geo.br01_inspect import LAYERS
CELL=128
MAX_BATCHES=512
MAX_BYTES=128*1024*1024
MAX_REFS=32768

def cells(bounds):
    x,z,u,v=bounds
    if not all(math.isfinite(a) and abs(a)<=10000 for a in bounds) or x>u or z>v:
        raise ValueError("invalid spatial extent")
    return [(i,j) for i in range(math.floor(x/CELL),math.floor(u/CELL)+1)
                  for j in range(math.floor(z/CELL),math.floor(v/CELL)+1)]

def extent(q):
    if not q.vertices:raise ValueError("empty mesh")
    return [min(p[0] for p in q.vertices),min(p[2] for p in q.vertices),
            max(p[0] for p in q.vertices),max(p[2] for p in q.vertices)]

def pack(root,groups,origin,archive_sha,terrain_report=None,ride_binding=None):
    root.mkdir()
    buckets=defaultdict(list);names=set()
    for layer in LAYERS:
        for name,q in groups.get(layer,[]):
            if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,120}",name) or name in names or q.origin!=tuple(origin):
                raise ValueError("spatial part identity")
            names.add(name)
            x,z,_,_=extent(q)
            buckets[(layer,math.floor(x/CELL),math.floor(z/CELL))].append((name,q))
    rows=[];grid=defaultdict(list);total=refs=parts=0
    def flush(layer,owner,items):
        nonlocal total,refs,parts
        if not items:return
        verts=[];tris=[];inventory=[]
        for name,q in items:
            v,t=len(verts),len(tris)
            verts.extend((*p[:3],v+i) for i,p in enumerate(q.vertices))
            tris.extend((v+f[0],v+f[1],v+f[2],0,len(inventory)) for f in q.triangles)
            inventory.append({"id":name,"vertex_start":v,"vertex_count":len(q.vertices),
                "triangle_start":t,"triangle_count":len(q.triangles),"original_payload_sha256":sha256(encode(q))})
        data=encode(Mesh(tuple(origin),tuple(verts),tuple(tris),2));q=decode(data)
        if tuple(p[:3] for p in q.vertices)!=tuple(p[:3] for p in verts):
            raise ValueError("spatial batch changed geometry")
        ident=f"batch-{len(rows):04d}"
        total+=len(data);parts+=len(items)
        if total>MAX_BYTES or len(rows)>=MAX_BATCHES:raise ValueError("spatial package budget")
        b=extent(q)
        for x,z in cells(b):
            grid[f"{x},{z}"].append(ident);refs+=1
        if len(grid)>4096 or refs>MAX_REFS:raise ValueError("spatial index budget")
        (root/(ident+".brmesh")).write_bytes(data)
        rows.append({"id":ident,"layer":layer,"owner_cell":list(owner),"bounds_xz":b,
                     "payload_bytes":len(data),"payload_sha256":sha256(data),
                     "vertex_count":len(q.vertices),"triangle_count":len(q.triangles),"parts":inventory})
    for (layer,x,z),items in sorted(buckets.items()):
        batch=[];nv=nt=0
        for name,q in sorted(items,key=lambda p:p[0]):
            if nv+len(q.vertices)>MAX_VERTICES or nt+len(q.triangles)>MAX_TRIANGLES:
                flush(layer,(x,z),batch);batch=[];nv=nt=0
            batch.append((name,q));nv+=len(q.vertices);nt+=len(q.triangles)
        flush(layer,(x,z),batch)
    if not rows or parts!=len(names):raise ValueError("incomplete package")
    bounds=[min(r["bounds_xz"][0] for r in rows),min(r["bounds_xz"][1] for r in rows),
            max(r["bounds_xz"][2] for r in rows),max(r["bounds_xz"][3] for r in rows)]
    reference=groups.get("road") or next(g for g in groups.values() if g)
    q=reference[0][1]
    height=math.fsum(p[1] for p in q.vertices)/len(q.vertices)
    m={"schema_version":1,"kind":"regional_visual_spatial_package","source_member_sha256":DBGT,
       "source_archive_sha256":archive_sha,"source_crs":"EPSG:7791","origin_east_north_height":list(origin),
       "cell_size_m":CELL,"bounds_xz":bounds,"view_height_candidate":height,
       "batches":rows,"cells":dict(sorted(grid.items())),"total_payload_bytes":total,"source_parts":parts,
       "terrain_source_archive_sha256":None if terrain_report is None else terrain_report["source_archive_sha256"],
       "terrain_alignment_verified":False,"terrain_road_fusion":False,"geometry_modified":False,
       "collision_enabled":False,"production_admitted":False,"gameplay_verified":False}
    if ride_binding is not None:
        m["ride_binding"]=ride_binding
    raw=(json.dumps(m,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
    if len(raw)>4*1024*1024:raise ValueError("spatial manifest budget")
    (root/"manifest.json").write_bytes(raw)
    return {"manifest_sha256":sha256(raw),"batches":len(rows),"cells":len(grid),
            "references":refs,"source_parts":parts,"payload_bytes":total}

def select(m,focus,radius):
    x,z=focus
    if not math.isfinite(radius) or not 0<radius<=1000:raise ValueError("query radius")
    ids=set()
    for i,j in cells((x-radius,z-radius,x+radius,z+radius)):
        ids.update(m["cells"].get(f"{i},{j}",[]))
    result=[]
    for b in m["batches"]:
        if b["id"] not in ids:continue
        a,c,d,e=b["bounds_xz"]
        distance=math.hypot(max(a-x,0,x-d),max(c-z,0,z-e))
        if distance<=radius:result.append((distance,b["id"]))
    return [n for _,n in sorted(result)]
