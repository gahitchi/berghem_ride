# SPDX-License-Identifier: GPL-3.0-only
"""Audit exact road boundary coincidences in a single DBGT source frame.

No geometric snapping, terrain fitting, legal-access inference, automatic
level decoding, or production admission. Reports raw survey boundary
agreement and actual canonical float32 agreement independently.
"""
import argparse
from collections import Counter,defaultdict
import json
import math
from pathlib import Path
import struct
import shapely
from shapely.geometry import LineString,Polygon
from shapely.strtree import STRtree
from geo.world_collection import read_bounded,read_part,DBGT,sha256

MAX_PARTS=512
MAX_EDGES=100000
MAX_PAIRS=500000
MAX_INPUT_BYTES=128*1024*1024
MAX_REPORT_ROWS=100000
HEIGHT_EPS=0.001 # computational diagnostic threshold, not survey accuracy
XY_EPS=1e-6 # only for checking computed intersection interpolation

def f32(x):
    return struct.unpack("<f",struct.pack("<f",x))[0]

def local_xyz(mesh,v,origin):
    return ((mesh.origin[0]+v[0])-origin[0],(mesh.origin[2]+v[1])-origin[2],
            origin[1]+(-mesh.origin[1]+v[2]))

def metadata(m):
    # Live service schema is evidence for field families, not a proof of
    # value meanings in the older pinned GeoPackage. Preserve code/label pairs.
    attrs=m.get("source_attributes",{})
    if not isinstance(attrs,dict):raise ValueError("invalid source attributes")
    normalized={}
    for k,v in attrs.items():
        key=k.casefold()
        if key in normalized:raise ValueError("ambiguous case-insensitive field")
        normalized[key]=v
    return {k:dict(code=normalized.get("ac_vei_"+f),
                   label=normalized.get("ac_vei_"+f+"_d"))
            for k,f in (("surface","fon"),("level","liv"),("setting","sed"),("zone","zon"))}

def edges(part,origin):
    mesh=part["mesh"];m=part["manifest"]
    table=m["source_vertex_table"]
    rings=m["ring_source_keys"]
    by_key={}
    for row in table:
        key=row["source_key"];p=row["source_xyz"]
        if type(key) is not int or key in by_key or len(p)!=3 or not all(math.isfinite(x) for x in p):
            raise ValueError("invalid source vertex table")
        by_key[key]=tuple(p)
    canonical={}
    for v in mesh.vertices:
        key=v[3]
        if key not in by_key or key in canonical:raise ValueError("invalid canonical source key")
        p=by_key[key]
        expected=(f32(p[0]-mesh.origin[0]),f32(p[2]-mesh.origin[2]),f32(mesh.origin[1]-p[1]))
        if tuple(v[:3])!=expected:raise ValueError("source vertex differs from canonical encoding")
        canonical[key]=local_xyz(mesh,v,origin)
    if set(canonical)!=set(by_key):raise ValueError("incomplete source vertex table")
    counts=Counter(tuple(sorted((mesh.vertices[t[i]][3],mesh.vertices[t[(i+1)%3]][3]))) for t in mesh.triangles for i in range(3))
    expected=set();result=[]
    for ri,ring in enumerate(rings):
        if len(ring)<3 or len(set(ring))!=len(ring):raise ValueError("invalid source ring")
        for i,k in enumerate(ring):
            l=ring[(i+1)%len(ring)]
            if k not in by_key or l not in by_key:raise ValueError("unknown ring vertex")
            edge=tuple(sorted((k,l)))
            if edge in expected:raise ValueError("duplicate ring edge")
            expected.add(edge)
            a,b=by_key[k],by_key[l]
            # Use local double coordinates for raw source intersection.
            x=(a[0]-origin[0],a[2]-origin[2],origin[1]-a[1])
            y=(b[0]-origin[0],b[2]-origin[2],origin[1]-b[1])
            line=LineString([(x[0],x[2]),(y[0],y[2])])
            if line.length<=0:raise ValueError("zero-length ring edge")
            ca,cb=canonical[k],canonical[l]
            result.append(dict(part=part["name"],ring=ri,segment=i,keys=[k,l],
                a=x,b=y,ca=ca,cb=cb,line=line))
    if {e for e,n in counts.items() if n==1}!=expected or any(n not in (1,2) for n in counts.values()):
        raise ValueError("canonical boundary incidence mismatch")
    return result

def interpolate(a,b,p):
    dx=b[0]-a[0];dz=b[2]-a[2]
    d=dx*dx+dz*dz
    if d<=0:raise ValueError("collapsed boundary")
    t=((p[0]-a[0])*dx+(p[1]-a[2])*dz)/d
    q=(a[0]+t*dx,a[2]+t*dz)
    if math.dist(q,p)>XY_EPS or t< -XY_EPS or t>1+XY_EPS:
        raise ValueError("intersection not on source segment")
    t=min(1.,max(0.,t))
    return t,a[1]+t*(b[1]-a[1])

def candidate_coordinates(edge,t):
    # Matches world_collection.rebase arithmetic followed by float32 encoding.
    a,b=edge["ca"],edge["cb"]
    qa=tuple(f32(v) for v in a);qb=tuple(f32(v) for v in b)
    return tuple(qa[i]+t*(qb[i]-qa[i]) for i in range(3))

def compare(a,b,g):
    ps=[tuple(g.coords[0]),tuple(g.coords[-1])]
    raw=[];quantized=[]
    for p in ps:
        ta,ha=interpolate(a["a"],a["b"],p)
        tb,hb=interpolate(b["a"],b["b"],p)
        raw.append(ha-hb)
        x=candidate_coordinates(a,ta);y=candidate_coordinates(b,tb)
        quantized.append(math.dist(x,y))
    max_z=max(abs(x) for x in raw)
    max_gap=max(quantized)
    return dict(a=a["part"],b=b["part"],a_ring=a["ring"],b_ring=b["ring"],
        a_segment=a["segment"],b_segment=b["segment"],a_source_keys=a["keys"],b_source_keys=b["keys"],
        local_xz=[list(p) for p in ps],shared_length_m=g.length,
        raw_endpoint_height_delta_m=raw,max_raw_height_delta_m=max_z,
        max_rebased_boundary_gap_m=max_gap,
        status=("exact_candidate" if max_z==0 and max_gap==0 else
            "within_numerical_budget" if max_z<=HEIGHT_EPS and max_gap<=HEIGHT_EPS else
            "discontinuous_candidate"),
        physical_connectivity_verified=False)

def audit(parts):
    if shapely.__version__!="2.1.2":raise RuntimeError("requires pinned Shapely candidate")
    if not 1<=len(parts)<=MAX_PARTS or len({p["name"] for p in parts})!=len(parts):
        raise ValueError("invalid part selection")
    if any(p["family"]!=("road",DBGT,"AC_VEI") for p in parts):
        raise ValueError("only one pinned AC_VEI source layer")
    origin=(math.floor(parts[0]["mesh"].origin[0]),math.floor(parts[0]["mesh"].origin[1]),0.)
    segs=[];semantics=[];footprints=[]
    for p in parts:
        segs.extend(edges(p,origin))
        if len(segs)>MAX_EDGES:raise ValueError("boundary segment budget")
        m=p["manifest"]
        semantics.append(dict(part=p["name"],feature_id=m["source_feature_id"],
            raw_fields=metadata(m),level_admitted=False,material_admitted=False))
        by_key={r["source_key"]:r["source_xyz"] for r in m["source_vertex_table"]}
        rings=[[(by_key[k][0]-origin[0],origin[1]-by_key[k][1]) for k in ring] for ring in m["ring_source_keys"]]
        shape=Polygon(rings[0],rings[1:])
        if not shape.is_valid or shape.area<=0:raise ValueError("invalid source polygon")
        footprints.append(shape)
    # Road parts with positive XY overlap cannot be considered at one level.
    ft=STRtree(footprints);overlaps=[];overlap_pairs=set();checks=0
    for i,g in enumerate(footprints):
        for j0 in ft.query(g):
            j=int(j0)
            if j<=i:continue
            checks+=1
            if checks>MAX_PAIRS:raise ValueError("part overlap budget")
            area=g.intersection(footprints[j]).area
            if area>0:
                a,b=sorted((parts[i]["name"],parts[j]["name"]))
                overlap_pairs.add((a,b));overlaps.append(dict(a=a,b=b,area_m2=area,level="unresolved"))
    tree=STRtree([s["line"] for s in segs]);rows=[];point_only=0;checks=0
    totals=defaultdict(float);connections=defaultdict(lambda:defaultdict(float))
    for i,a in enumerate(segs):
        for j0 in tree.query(a["line"]):
            j=int(j0)
            if j<=i:continue
            b=segs[j]
            if a["part"]==b["part"]:continue
            checks+=1
            if checks>MAX_PAIRS:raise ValueError("boundary pair budget")
            g=a["line"].intersection(b["line"])
            if g.is_empty:continue
            if g.geom_type=="Point":point_only+=1;continue
            if g.geom_type!="LineString" or g.length<=0:raise ValueError("unexpected segment intersection")
            row=compare(a,b,g)
            pair=tuple(sorted((a["part"],b["part"])))
            if pair in overlap_pairs:row["status"]="overlapping_parts_unresolved"
            rows.append(row)
            if len(rows)>MAX_REPORT_ROWS:raise ValueError("seam report budget")
            totals[row["status"]]+=g.length
            connections[pair][row["status"]]+=g.length
    graph=[dict(a=a,b=b,length_by_status_m=dict(sorted(status.items())),
        candidate_only=True) for (a,b),status in sorted(connections.items())]
    return dict(schema_version=1,source_member_sha256=DBGT,source_crs="EPSG:7791",
        origin_east_north_height=list(origin),parts=len(parts),boundary_segments=len(segs),
        semantics=semantics,positive_area_overlaps=overlaps,point_only_intersections=point_only,
        seam_segments=rows,shared_length_by_status_m=dict(sorted(totals.items())),
        candidate_adjacency=graph,vertical_datum_verified=False,
        road_seams_admitted=False,terrain_road_fusion=False,production_admitted=False,
        physical_connectivity_verified=False,
        interpretation="Lengths count source boundary segment pairs, not route length. Exact shared boundary is candidate evidence, not road-level or physical admission.")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--part",type=Path,action="append",required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if not 1<=len(a.part)<=MAX_PARTS:raise ValueError("part budget")
    parts=[];total=0
    for folder in a.part:
        part=read_part(folder)
        total+=len(part["payload"])+len(part["manifest_raw"])
        if total>MAX_INPUT_BYTES:raise ValueError("input byte budget")
        parts.append(part)
    parts.sort(key=lambda p:p["name"])
    result=audit(parts)
    result["input_digests"]=[dict(id=p["name"],payload_sha256=sha256(p["payload"]),
        manifest_sha256=sha256(p["manifest_raw"])) for p in parts]
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open("x") as f:json.dump(result,f,sort_keys=True,indent=2,allow_nan=False);f.write("\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("seam_segments","semantics","input_digests","candidate_adjacency","positive_area_overlaps")},sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
