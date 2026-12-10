#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Reconstruct a constant-thickness planar component from traced evidence.

No automatic contour guesses. Image coordinates must be UNDISTORTED in a
declared image coordinate system. Metric controls and held-out check points
must lie in the same actual part plane. Output is a local mesh candidate, not
a physical-part design or verified OEM replica.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import tempfile
import shutil
import cv2 as cv
import numpy as np
import shapely
from shapely.geometry import Polygon

MAX_JSON=8*1024*1024
MAX_POINTS=16384
MAX_IMAGE_BYTES=64*1024*1024
def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()
def points(value,minimum,maximum):
    a=np.asarray(value,dtype=np.float64)
    if a.ndim!=2 or a.shape[1]!=2 or not minimum<=len(a)<=maximum or not np.isfinite(a).all():
        raise ValueError("invalid point array")
    return a
def transform(a,H):
    h=np.column_stack((a,np.ones(len(a))))@H.T
    if np.any(np.abs(h[:,2])<1e-10):raise ValueError("projective horizon")
    q=h[:,:2]/h[:,2:]
    if not np.isfinite(q).all():raise ValueError("nonfinite projected points")
    return q
def in_image(a,w,h):
    if np.any(a<0) or np.any(a[:,0]>=w) or np.any(a[:,1]>=h):
        raise ValueError("point outside source image")
def reconstruct(d,image):
    if shapely.__version__!="2.1.2":raise RuntimeError("requires pinned Shapely 2.1.2")
    if d.get("schema_version")!=1 or d.get("kind")!="metric_planar_part_trace":
        raise ValueError("trace schema")
    for k in ("component","source_reference","image_preparation_reference","metric_control_reference","thickness_reference","rights_status"):
        if not isinstance(d.get(k),str) or not d[k].strip():raise ValueError("missing "+k)
    if d.get("pixel_coordinates")!="undistorted":
        raise ValueError("calibrated or explicitly undistorted image required")
    if not image.is_file() or not 0<image.stat().st_size<=MAX_IMAGE_BYTES or digest(image)!=d.get("image_sha256"):
        raise ValueError("image identity mismatch")
    raw=cv.imread(str(image),cv.IMREAD_UNCHANGED)
    if raw is None:raise ValueError("image unavailable")
    h,w=raw.shape[:2]
    if not 1<=w<=12000 or not 1<=h<=12000 or [w,h]!=d.get("image_size_px"):
        raise ValueError("image dimensions rejected")
    controls=d["controls"];checks=d["independent_checks"]
    src=points([r["pixel"] for r in controls],4,128)
    dst=points([r["plane_m"] for r in controls],4,128)
    cs=points([r["pixel"] for r in checks],2,128)
    cd=points([r["plane_m"] for r in checks],2,128)
    for a in (src,cs):in_image(a,w,h)
    if len(set(map(tuple,src)))!=len(src) or len(set(map(tuple,dst)))!=len(dst) or set(map(tuple,cs))&set(map(tuple,src)) or set(map(tuple,cd))&set(map(tuple,dst)):
        raise ValueError("duplicate or non-independent controls")
    if np.max(np.abs(np.vstack((dst,cd))))>2:raise ValueError("metric workspace")
    for a in (src,dst):
        singular=np.linalg.svd(a-a.mean(axis=0),compute_uv=False)
        if singular[-1]<=1e-9 or singular[-1]/singular[0]<.02:raise ValueError("ill-conditioned controls")
    H,_=cv.findHomography(src,dst,method=0)
    if H is None or not np.isfinite(H).all() or np.linalg.matrix_rank(H)!=3:raise ValueError("homography failed")
    control_err=np.linalg.norm(transform(src,H)-dst,axis=1)
    check_err=np.linalg.norm(transform(cs,H)-cd,axis=1)
    if control_err.max()>.001 or check_err.max()>.002:
        raise ValueError("metric control/check residual exceeds engineering budget")
    thickness=d["thickness_m"]
    if isinstance(thickness,bool) or not isinstance(thickness,(int,float)) or not math.isfinite(thickness) or not .0002<=thickness<=.1:
        raise ValueError("invalid measured or documented thickness")
    raw_rings=[d["outer_px"],*d.get("holes_px",[])]
    if not 1<=len(raw_rings)<=256:raise ValueError("ring budget")
    rings=[]
    for r in raw_rings:
        a=points(r,3,MAX_POINTS)
        in_image(a,w,h)
        if np.array_equal(a[0],a[-1]):a=a[:-1]
        q=transform(a,H)
        if len(q)<3 or len(set(map(tuple,q)))!=len(q) or np.max(np.abs(q))>2:raise ValueError("invalid traced ring")
        rings.append(q)
    if sum(map(len,rings))>MAX_POINTS:raise ValueError("point budget")
    poly=Polygon(rings[0],rings[1:])
    if not poly.is_valid or poly.is_empty or poly.area<=0:raise ValueError("invalid outline or touching holes; no repair attempted")
    # Normalize ring winding, preserving every traced boundary vertex.
    poly=shapely.orient_polygons(poly,exterior_cw=False)
    ordered=[list(poly.exterior.coords)[:-1],*[list(r.coords)[:-1] for r in poly.interiors]]
    xy=[tuple(p) for ring in ordered for p in ring]
    lookup={p:i for i,p in enumerate(xy)}
    if len(lookup)!=len(xy):raise ValueError("duplicate boundaries")
    triangles=[];cover=[]
    for t in shapely.constrained_delaunay_triangles(poly).geoms:
        c=list(t.exterior.coords)[:-1]
        if len(c)!=3 or any(tuple(p) not in lookup for p in c) or t.area<=0 or not poly.covers(t):
            raise ValueError("triangulation changed boundary")
        a,b,c=(lookup[tuple(p)] for p in c)
        u,v,z=xy[a],xy[b],xy[c]
        if (v[0]-u[0])*(z[1]-u[1])-(v[1]-u[1])*(z[0]-u[0])<0:b,c=c,b
        triangles.append((a,b,c));cover.append(t)
    if not triangles or not shapely.union_all(cover).equals(poly) or abs(math.fsum(t.area for t in cover)-poly.area)>max(1e-10,poly.area*1e-10):
        raise ValueError("incomplete or overlapping triangulation")
    n=len(xy)
    vertices=[(x,y,z) for z in (-thickness/2,thickness/2) for x,y in xy]
    faces=[(c,b,a) for a,b,c in triangles]+[(a+n,b+n,c+n) for a,b,c in triangles]
    offset=0
    for ring in ordered:
        for i in range(len(ring)):
            a=offset+i;b=offset+(i+1)%len(ring)
            faces.extend(((a,b,b+n),(a,b+n,a+n)))
        offset+=len(ring)
    # Check closed, consistently oriented triangle topology.
    edges={}
    for face in faces:
        for i in range(3):
            a,b=face[i],face[(i+1)%3]
            key=tuple(sorted((a,b)))
            nedge,orientation=edges.get(key,(0,0))
            edges[key]=(nedge+1,orientation+(1 if a<b else -1))
    if any(v!=(2,0) for v in edges.values()) or set(i for t in faces for i in t)!=set(range(len(vertices))):
        raise ValueError("nonmanifold component shell")
    report={"schema_version":1,"kind":"zt125u_planar_component_candidate","component":d["component"],
            "source_reference":d["source_reference"],"image_sha256":d["image_sha256"],
            "metric_control_reference":d["metric_control_reference"],"image_preparation_reference":d["image_preparation_reference"],
            "thickness_reference":d["thickness_reference"],"rights_status":d["rights_status"],
            "coordinate_frame":"local part plane XY metres, thickness along Z, centered at Z=0; mounting transform unknown",
            "control_max_error_m":float(control_err.max()),"held_out_max_error_m":float(check_err.max()),
            "thickness_m":thickness,"bounds_xy_m":list(poly.bounds),"area_m2":poly.area,
            "volume_m3":poly.area*thickness,"holes":len(ordered)-1,"vertices":len(vertices),"triangles":len(faces),
            "outline_model":"piecewise linear trace, constant thickness, no bevels or hidden features inferred",
            "exact_replica_verified":False,"geometry_verified":False,"physics_admitted":False,"redistribution_admitted":False}
    return vertices,faces,report
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("trace",type=Path);p.add_argument("image",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    with a.trace.open("rb") as f:raw=f.read(MAX_JSON+1)
    if len(raw)>MAX_JSON:raise ValueError("trace budget")
    v,t,r=reconstruct(json.loads(raw),a.image)
    if a.output.exists():raise ValueError("destination exists")
    a.output.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".planar-part-",dir=a.output.parent))
    try:
        obj=stage/"part.obj"
        with obj.open("w") as f:
            f.write("# Candidate component in metres, not verified OEM geometry\n")
            for x,y,z in v:f.write(f"v {x:.12g} {y:.12g} {z:.12g}\n")
            for i,j,k in t:f.write(f"f {i+1} {j+1} {k+1}\n")
        r.update(trace_sha256=hashlib.sha256(raw).hexdigest(),payload_sha256=digest(obj))
        (stage/"manifest.json").write_text(json.dumps(r,indent=2,sort_keys=True,allow_nan=False)+"\n")
        if a.output.exists():raise ValueError("destination appeared")
        stage.rename(a.output)
        print(json.dumps(r,sort_keys=True,allow_nan=False))
    except BaseException:
        shutil.rmtree(stage,ignore_errors=True)
        raise
if __name__=="__main__":main()
