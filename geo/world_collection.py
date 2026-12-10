# SPDX-License-Identifier: GPL-3.0-only
"""Bounded same-source diagnostic collection compiler. Never fuses terrain/roads."""
import argparse
import json
import math
from pathlib import Path
import shutil
import re
import struct
from geo.world_mesh import Mesh,encode,decode,sha256,publish,MAX_PAYLOAD
MAX_MESHES=128
MAX_VERTICES=750000
MAX_TRIANGLES=1500000
MAX_BYTES=64*1024*1024
MAX_MANIFEST=32*1024*1024
MAX_EXTENT=10000.
DTM="77c910b8f3596eeb6dfc0a923eff0e2d4b14274ed6a3f3b1b111de799a373e6b"
DBGT="48f7bf0874ef823738408dc17cbcc8c8d5552a093744ac1e27b5ac6063ba850e"
GRID=(548187.5,1.,0.,5064444.5,0.,-1.)
WIDTH,HEIGHT=7388,8476
LAYERS=("AC_VEI","AR_STR","AC_PED")

def read_bounded(p,limit):
    with p.open("rb") as f:
        data=f.read(limit+1)
    if len(data)>limit:raise ValueError("input byte budget exceeded: "+str(p))
    return data

def classify(m):
    if m.get("diagnostic_geometry") is not True or m.get("production_admitted") is not False or m.get("world_compiler_admitted") is not False:
        raise ValueError("only diagnostic compiler output")
    if m.get("source_identity_verified") is not True or m.get("vertical_datum")!="unresolved":
        raise ValueError("unexpected source identity or datum")
    if m.get("source_mosaic_sha256")==DTM and m.get("source_frame")=="unresolved_DTM_native_grid":
        return ("terrain",DTM,"unresolved_DTM_native_grid")
    if m.get("source_member_sha256")==DBGT and m.get("source_crs")=="EPSG:7791" and m.get("source_layer") in LAYERS:
        return ("road",DBGT,m["source_layer"])
    raise ValueError("unrecognized source family")

def read_part(directory):
    raw=read_bounded(directory/"manifest.json",MAX_MANIFEST)
    m=json.loads(raw)
    family=classify(m)
    name=m["tile_id"]
    if not isinstance(name,str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}",name):
        raise ValueError("invalid tile identity")
    data=read_bounded(directory/"mesh.brmesh",MAX_PAYLOAD)
    if len(data)!=m["payload_bytes"] or sha256(data)!=m["payload_sha256"]:
        raise ValueError("input mesh checksum mismatch")
    mesh=decode(data)
    if mesh.version!=1 or tuple(m["origin_east_north_height"])!=mesh.origin or len(mesh.vertices)!=m["vertex_count"] or len(mesh.triangles)!=m["triangle_count"]:
        raise ValueError("manifest and canonical payload mismatch")
    return dict(name=name,manifest=m,manifest_raw=raw,payload=data,mesh=mesh,family=family)

def xyz(mesh,v):
    e,n,h=mesh.origin
    return (e+v[0],h+v[1],-n+v[2])

def f32(value):
    return struct.unpack("<f",struct.pack("<f",value))[0]

def road_source_vertices(mesh,manifest):
    # Reconstruct from the original f64 survey coordinates, not already
    # quantized per-feature coordinates. Verify every original vertex first.
    rows=manifest["source_vertex_table"]
    table={}
    for row in rows:
        key=row["source_key"];p=row["source_xyz"]
        if type(key) is not int or key in table or len(p)!=3 or not all(math.isfinite(x) for x in p):
            raise ValueError("invalid original road vertex table")
        table[key]=tuple(p)
    seen=set()
    e,n,h=mesh.origin
    for v in mesh.vertices:
        key=v[3]
        if key in seen or key not in table:
            raise ValueError("invalid original road vertex key")
        seen.add(key)
        x,y,z=table[key]
        if tuple(v[:3])!=(f32(x-e),f32(z-h),f32(n-y)):
            raise ValueError("original road vertex encoding mismatch")
    if seen!=set(table):
        raise ValueError("original road vertex table incomplete")
    return table

def rebase(mesh,origin,road_manifest=None):
    e,n,h=origin
    if road_manifest is None:
        vertices=tuple((p[0]-e,p[1]-h,p[2]+n,v[3]) for v in mesh.vertices for p in (xyz(mesh,v),))
    else:
        source=road_source_vertices(mesh,road_manifest)
        vertices=tuple((x-e,z-h,n-y,v[3]) for v in mesh.vertices for x,y,z in (source[v[3]],))
    if any(abs(x)>MAX_EXTENT for v in vertices for x in v[:3]):
        raise ValueError("collection extent budget exceeded")
    data=encode(Mesh(origin,vertices,mesh.triangles,mesh.version))
    q=decode(data)
    error=max((abs(a[i]-b[i]) for a,b in zip(vertices,q.vertices) for i in range(3)),default=0.)
    return data,q,error

def terrain_check(parts):
    samples={};cells=set();tiles={}
    for part in parts:
        m=part["manifest"];mesh=part["mesh"]
        if tuple(m["source_size"])!=(WIDTH,HEIGHT) or tuple(m["source_geotransform"])!=GRID:
            raise ValueError("unexpected terrain grid")
        x,y,w,h=m["source_sample_window"]
        if any(type(a) is not int for a in (x,y,w,h)) or not (0<=x<WIDTH-1 and 0<=y<HEIGHT-1 and 2<=w<=129 and 2<=h<=129 and x+w<=WIDTH and y+h<=HEIGHT):
            raise ValueError("invalid source window")
        if x%128 or y%128 or w!=min(129,WIDTH-x) or h!=min(129,HEIGHT-y):
            raise ValueError("unexpected tile ownership")
        if m["tile_grid"]!=[x//128,y//128] or tuple(m["cell_window"])!=(x,y,w-1,h-1):
            raise ValueError("tile address mismatch")
        if (x,y) in tiles:raise ValueError("duplicate terrain tile")
        if mesh.origin!=(GRID[0]+x+.5,GRID[3]-y-.5,0.):
            raise ValueError("unexpected terrain origin")
        tiles[x,y]=m
        keys=set()
        for v in mesh.vertices:
            key=v[3];r,c=divmod(key,WIDTH)
            if not (x<=c<x+w and y<=r<y+h) or v[0]!=c-x or v[2]!=r-y or key in keys:
                raise ValueError("terrain lattice mismatch")
            keys.add(key)
            p=xyz(mesh,v)
            if key in samples and samples[key]!=p:raise ValueError("shared terrain sample differs")
            samples[key]=p
        per_cell={}
        for t in mesh.triangles:
            per_cell.setdefault(t[4],[]).append(tuple(mesh.vertices[i][3] for i in t[:3]))
        for key,ts in per_cell.items():
            r,c=divmod(key,WIDTH)
            expected={(key,key+WIDTH,key+1),(key+1,key+WIDTH,key+WIDTH+1)}
            if key in cells or not (x<=c<x+w-1 and y<=r<y+h-1) or len(ts)!=2 or set(ts)!=expected:
                raise ValueError("invalid or duplicate terrain cell")
            cells.add(key)
        holes=m["unavailable_cell_keys"]
        if any(type(k) is not int for k in holes) or len(set(holes))!=len(holes):
            raise ValueError("invalid unavailable-cell keys")
        owned={r*WIDTH+c for r in range(y,y+h-1) for c in range(x,x+w-1)}
        if set(holes)&per_cell.keys() or (set(holes)|set(per_cell))!=owned:
            raise ValueError("incomplete cell accounting")
    adjacent=0
    for (x,y),m in tiles.items():
        for other,side,opposite in (((x+128,y),"east","west"),((x,y+128),"south","north")):
            if other in tiles:
                adjacent+=1
                if m["edge_sample_sha256"][side]!=tiles[other]["edge_sample_sha256"][opposite]:
                    raise ValueError("terrain edge sample hash mismatch")
    return dict(unique_meshed_cells=len(cells),unique_referenced_samples=len(samples),adjacent_tile_pairs=adjacent,
        shared_source_sample_check=True,all_missing_regions_preserved=True)

def road_check(parts):
    import shapely
    from shapely.geometry import Polygon
    from shapely.strtree import STRtree
    if shapely.__version__!="2.1.2":raise RuntimeError("requires pinned road triangulator candidate")
    footprints=[];identities=set()
    for part in parts:
        m=part["manifest"];mesh=part["rebased"]
        identity=(m["source_layer"],m["source_feature_id"],m["part"])
        if identity in identities:raise ValueError("duplicate road part")
        identities.add(identity)
        if not mesh.triangles:raise ValueError("empty road part")
        # Use actual quantized, shared-origin payload footprint, not just manifest.
        triangles=[Polygon([(mesh.vertices[i][0],-mesh.vertices[i][2]) for i in t[:3]]) for t in mesh.triangles]
        footprint=shapely.union_all(triangles)
        if footprint.is_empty or not footprint.is_valid or abs(math.fsum(t.area for t in triangles)-footprint.area)>max(1e-8,footprint.area*1e-10):
            raise ValueError("invalid/overlapping road part triangles")
        footprints.append(footprint)
    tree=STRtree(footprints);touching=0
    for i,g in enumerate(footprints):
        for j0 in tree.query(g):
            j=int(j0)
            if j<=i:continue
            intersection=g.intersection(footprints[j])
            if intersection.area>0:raise ValueError("unresolved quantized road overlap: "+parts[i]["name"]+" / "+parts[j]["name"]+f" ({intersection.area:.12g} m2)")
            if not intersection.is_empty:touching+=1
    return dict(positive_area_overlaps=0,touching_part_pairs=touching,road_seams_verified=False,
        vertical_relationship_verified=False)

def assemble(directories,output):
    if not 1<=len(directories)<=MAX_MESHES:raise ValueError("collection mesh budget")
    parts=[];nv=nt=total=manifest_bytes=0
    for directory in directories:
        part=read_part(Path(directory));mesh=part["mesh"]
        nv+=len(mesh.vertices);nt+=len(mesh.triangles);total+=len(part["payload"]);manifest_bytes+=len(part["manifest_raw"])
        if nv>MAX_VERTICES or nt>MAX_TRIANGLES or total>MAX_BYTES or manifest_bytes>MAX_BYTES:
            raise ValueError("collection aggregate budget exceeded")
        parts.append(part)
    parts.sort(key=lambda p:p["name"])
    family=parts[0]["family"]
    if any(p["family"]!=family for p in parts) or len({p["name"] for p in parts})!=len(parts):
        raise ValueError("mixed source frames/layers or duplicate names")
    if not nt:raise ValueError("empty collection")
    # Integer local origin, one quantization shared by both consumers.
    origin=(math.floor(parts[0]["mesh"].origin[0]),math.floor(parts[0]["mesh"].origin[1]),0.)
    for p in parts:
        p["rebased_payload"],p["rebased"],p["error"]=rebase(p["mesh"],origin,p["manifest"] if family[0]=="road" else None)
    checks=terrain_check(parts) if family[0]=="terrain" else road_check(parts)
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);output.mkdir()
    rows=[]
    try:
        for p in parts:
            m=p["manifest"];q=p["rebased"];data=p["rebased_payload"]
            # Empty terrain tiles remain explicit unavailable entries, not bodies.
            item=dict(id=p["name"],empty=not bool(q.triangles),payload_sha256=sha256(data),
                payload_bytes=len(data),original_payload_sha256=m["payload_sha256"],
                original_manifest_sha256=sha256(p["manifest_raw"]),vertex_count=len(q.vertices),
                triangle_count=len(q.triangles),max_rebase_quantization_error=p["error"])
            report=dict(m,origin_east_north_height=list(origin),payload_sha256=sha256(data),
                payload_bytes=len(data),original_origin_east_north_height=list(p["mesh"].origin),
                collection_rebased=True,original_payload_sha256=m["payload_sha256"],
                original_manifest_sha256=item["original_manifest_sha256"])
            publish(output/p["name"],data,report)
            (output/p["name"]/"original-manifest.json").write_bytes(p["manifest_raw"])
            rows.append(item)
        receipt=dict(schema_version=1,kind="same_source_diagnostic_collection",source_family=list(family),
            origin_east_north_height=list(origin),parts=rows,vertices=nv,triangles=nt,
            payload_bytes=total,checks=checks,diagnostic_geometry=True,production_admitted=False,
            terrain_road_fusion=False,geographic_accuracy_verified=False,vertical_datum_verified=False,
            source_rights_reviewed=False,rideable_world=False)
        (output/"collection.json").write_text(json.dumps(receipt,sort_keys=True,indent=2,allow_nan=False)+"\n")
        return receipt
    except BaseException:
        shutil.rmtree(output);raise

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--part",type=Path,action="append",required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    print(json.dumps(assemble(a.part,a.output),sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
