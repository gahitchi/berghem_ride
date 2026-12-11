#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""C04 measured paved TIN: shared geometry, preserved triangulation edges.

This diagnostic merges source-compatible road/pedestrian surfaces only.
The source-derived triangulation is an interpolation hypothesis, not a
survey of the polygon interior. No DTM fusion, curb invention or admission.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path

import shapely
from shapely.geometry import Point, Polygon, box
from shapely.ops import nearest_points, polygonize
from shapely.strtree import STRtree
from geo.world_mesh import Mesh, encode, decode, publish, sha256
from tools.c04.ground_plan import DBGT, polygon_parts

BOUNDS=(551120.,5061520.,551340.,5061740.)
GRID=.0001  # source-resolution sensitivity choice, not survey accuracy
XY_LIMIT=.00012
Z_LIMIT=.001
AREA_LIMIT=.02
MAX_FEATURES=512
MAX_FACES=50000
MAX_INPUT=32*1024*1024

def plane(xy,xyz):
    a,b,c=xyz
    ux,uy=b[0]-a[0],b[1]-a[1]
    vx,vy=c[0]-a[0],c[1]-a[1]
    dx,dy=xy[0]-a[0],xy[1]-a[1]
    det=ux*vy-uy*vx
    if not det:raise ValueError("degenerate height plane")
    return a[2]+(dx*vy-dy*vx)/det*(b[2]-a[2])+(ux*dy-uy*dx)/det*(c[2]-a[2])

def source_surfaces(inventory,bounds):
    e,n,E,N=bounds
    core=box(0,0,E-e,N-n)
    result={};count=0
    for r in inventory["features"]:
        layer=r["layer"]
        if layer not in ("AC_VEI","AC_PED"):continue
        key=f'{layer}:{r["fid"]}'
        if key in result:raise ValueError("duplicate source ID")
        shapes=[];tris=[];points={}
        for poly in r["original_polygon_rings_east_north_z"]:
            rings=[]
            for ring in poly:
                xy=[]
                for x,y,z in ring:
                    x-=e;y-=n
                    if not all(math.isfinite(v) for v in (x,y,z)):raise ValueError("nonfinite survey vertex")
                    if (x,y) in points and points[x,y]!=z:raise ValueError("multilevel source polygon "+key)
                    points[x,y]=z;xy.append((x,y))
                rings.append(xy)
            if not rings:raise ValueError("missing survey ring "+key)
            p=Polygon(rings[0],rings[1:])
            if not p.is_valid or p.area<=0:raise ValueError("invalid source polygon "+key)
            shapes.append(p)
            for t in polygon_parts(shapely.constrained_delaunay_triangles(p)):
                xyz=[(x,y,points[x,y]) for x,y in list(t.exterior.coords)[:3]]
                if not p.covers(t):raise ValueError("source CDT escaped polygon")
                tris.append((t,xyz))
                count+=1
                if count>MAX_FACES:raise ValueError("source triangle budget")
        if not shapes:raise ValueError("missing source geometry "+key)
        shape=shapely.union_all(shapes)
        clipped=shape.intersection(core)
        if clipped.area<=0:continue
        if abs(math.fsum(t.area for t,_ in tris)-shape.area)>1e-6:
            raise ValueError("source CDT coverage/overlap "+key)
        result[key]={"shape":shape,"clipped":clipped,"points":points,
                     "triangles":tris,"tree":STRtree([t for t,_ in tris])}
        if len(result)>MAX_FEATURES:raise ValueError("source feature budget")
    if not result:raise ValueError("no paved source")
    return core,result

def height(source,p):
    i=int(source["tree"].nearest(p))
    t,xyz=source["triangles"][i]
    q=nearest_points(p,t)[1]
    return p.distance(q),plane((q.x,q.y),xyz)

def stats(values):
    if not values:return None
    v=sorted(values)
    return {"count":len(v),"min":v[0],"median":v[len(v)//2],
            "p95":v[math.ceil(.95*len(v))-1],"max":v[-1]}

def build(inventory,bounds=BOUNDS):
    e,n,E,N=bounds
    if tuple(bounds)!=BOUNDS:raise ValueError("diagnostic domain is not a final reconstruction extent")
    core,sources=source_surfaces(inventory,bounds)
    keys=sorted(sources)
    footprints=[shapely.set_precision(sources[k]["clipped"],GRID) for k in keys]
    tree=STRtree(footprints)
    lines=[core.boundary];collapsed=[]
    # Crucial difference from an outline-only reconstruction: retain every
    # edge of the source-derived triangulation, including internal diagonals.
    for key in keys:
        for t,_ in sources[key]["triangles"]:
            clip=t.intersection(core)
            if clip.area<=0:continue
            q=shapely.set_precision(clip,GRID)
            if q.is_empty:
                collapsed.append({"source":key,"area_m2":clip.area});continue
            lines.append(q.boundary)
    noded=shapely.union_all(lines,grid_size=GRID)
    if shapely.get_num_coordinates(noded)>MAX_FACES*8:raise ValueError("arrangement coordinate budget")
    uses=defaultdict(set);faces=[];rows=[];cells=[]
    for cell in polygonize(noded):
        p=cell.representative_point()
        hits=sorted(keys[int(i)] for i in tree.query(p) if footprints[int(i)].covers(p))
        if not hits:continue
        if not core.covers(cell) or not cell.is_valid or cell.area<=0:raise ValueError("invalid paved cell")
        row={"source_ids":hits,"triangle_start":len(faces),"area_m2":cell.area,
             "classification":"conflict" if len(hits)>1 else "road" if hits[0].startswith("AC_VEI:") else "pedestrian"}
        for t in polygon_parts(shapely.constrained_delaunay_triangles(cell)):
            if not cell.covers(t):raise ValueError("cell CDT escaped polygon")
            a,b,c=list(t.exterior.coords)[:3]
            if (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])<0:b,c=c,b
            for v in (a,b,c):uses[v].update(hits)
            faces.append((a,b,c,len(rows)))
            if len(faces)>MAX_FACES:raise ValueError("candidate face budget")
        row["triangle_count"]=len(faces)-row["triangle_start"]
        if not row["triangle_count"]:raise ValueError("empty covered cell")
        cells.append(cell);rows.append(row)
    if not faces:raise ValueError("empty candidate")
    coords=sorted(uses);ids={xy:i for i,xy in enumerate(coords)}
    gaps=[];spans=[];zs=[]
    for xy in coords:
        vals=[height(sources[k],Point(xy)) for k in sorted(uses[xy])]
        z=[v[1] for v in vals]
        gap=max(v[0] for v in vals);span=max(z)-min(z)
        if gap>XY_LIMIT or span>Z_LIMIT:raise ValueError("incompatible source height at "+str(xy))
        gaps.append(gap);spans.append(span)
        zs.append(math.fsum(z)/len(z))
    h=10*math.floor(min(zs)/10)
    origin=(e,N,h)
    # ENZ -> local east/up/south (proper rotation), one shared indexed mesh.
    mesh=Mesh(origin,tuple((x,z-h,N-n-y,i) for i,((x,y),z) in enumerate(zip(coords,zs))),
              tuple((ids[a],ids[b],ids[c],0,cell) for a,b,c,cell in faces),2)
    raw=encode(mesh);q=decode(raw)
    actual=[(v[0],N-n-v[2],v[1]+h) for v in q.vertices]
    if len({v[:2] for v in actual})!=len(actual):raise ValueError("quantized XY collision")
    projected=[];edge_uses=Counter();directions=Counter();slopes=[];by_source=defaultdict(list)
    for t in q.triangles:
        a,b,c=[actual[i] for i in t[:3]]
        ux,uy,uz=[b[i]-a[i] for i in range(3)]
        vx,vy,vz=[c[i]-a[i] for i in range(3)]
        cross=(uy*vz-uz*vy,uz*vx-ux*vz,ux*vy-uy*vx)
        if cross[2]<=0:raise ValueError("quantized winding or degenerate face")
        slopes.append(math.hypot(*cross[:2])/cross[2])
        p=Polygon([a[:2],b[:2],c[:2]])
        if not p.is_valid or p.area<=0:raise ValueError("invalid quantized face")
        projected.append(p)
        for key in rows[t[4]]["source_ids"]:by_source[key].append(p)
        for i,j in zip(t[:3],(t[1],t[2],t[0])):
            k=tuple(sorted((i,j)));edge_uses[k]+=1;directions[k]+=1 if i<j else -1
    union=shapely.union_all(projected)
    source_union=shapely.union_all([s["clipped"] for s in sources.values()])
    area_error=source_union.symmetric_difference(union).area
    overlap=max(0.,math.fsum(t.area for t in projected)-union.area)
    if not union.is_valid or area_error>AREA_LIMIT or overlap>1e-8:
        raise ValueError("quantized paved coverage budget")
    boundary=[];unpaired=0
    for (a,b),c in edge_uses.items():
        if c==1:
            xy=((actual[a][0]+actual[b][0])/2,(actual[a][1]+actual[b][1])/2)
            if union.boundary.distance(Point(xy))>1e-8:unpaired+=1
            boundary.append((a,b))
        elif c!=2 or directions[a,b]!=0:raise ValueError("nonmanifold/inconsistent edge")
    if unpaired:raise ValueError("unmatched interior edge")
    per_source={k:s["clipped"].symmetric_difference(shapely.union_all(by_source[k])).area for k,s in sources.items()}
    if max(per_source.values())>AREA_LIMIT:raise ValueError("source coverage budget")
    # Verify original survey vertices and independently sample original
    # TIN interiors against the actual quantized candidate.
    vertex_tree=STRtree([Point(*v[:2]) for v in actual]);face_tree=STRtree(projected)
    vertex_xy=[];vertex_z=[];interior_z=[];interior_outside=0
    shared=defaultdict(list)
    for k,s in sources.items():
        for xy,z in s["points"].items():
            p=Point(xy)
            if not core.covers(p):continue
            shared[xy].append((k,z))
            i=int(vertex_tree.nearest(p))
            a=actual[i]
            vertex_xy.append(math.hypot(a[0]-xy[0],a[1]-xy[1]))
            vertex_z.append(abs(a[2]-z))
        for t,xyz in s["triangles"]:
            p=t.representative_point()
            if not core.covers(p):continue
            idx=face_tree.query(p,predicate="covered_by")
            if not len(idx):
                interior_outside+=1
                # A sample very near a quantized domain edge may be outside;
                # count and reject it rather than silently omit.
                continue
            z=plane((p.x,p.y),xyz)
            for i0 in idx:
                tri=q.triangles[int(i0)]
                interior_z.append(abs(plane((p.x,p.y),[actual[j] for j in tri[:3]])-z))
    if (not vertex_xy or not interior_z or interior_outside or max(vertex_xy)>XY_LIMIT
            or max(vertex_z)>Z_LIMIT or max(interior_z)>Z_LIMIT):
        raise ValueError("survey vertex or sampled TIN interpolation fidelity budget")
    shared_spans=[max(z for _,z in v)-min(z for _,z in v) for v in shared.values() if len({k for k,_ in v})>1]
    # Source vertex keys are deterministic indices; triangle key maps to the
    # cell metadata retaining all covering source identities.
    report={"scope":"c04_measured_paved_tin_diagnostic","kind":"c04_paved_ground_candidate",
            "source_member_sha256":DBGT,"bounds_epsg7791":list(bounds),
            "origin_east_north_height":list(origin),"grid_m":GRID,
            "source_features":len(sources),"cell_count":len(rows),"cells":rows,
            "vertex_count":len(q.vertices),"triangle_count":len(q.triangles),
            "payload_bytes":len(raw),"payload_sha256":sha256(raw),
            "source_paved_area_m2":source_union.area,"candidate_paved_area_m2":union.area,
            "projected_symmetric_difference_m2":area_error,"projected_overlap_m2":overlap,
            "per_source_area_difference_m2":per_source,"collapsed_source_triangles":collapsed,
            "shared_original_vertex_height_span_m":stats(shared_spans),
            "height_lookup_horizontal_gap_m":stats(gaps),"height_lookup_agreement_span_m":stats(spans),
            "survey_vertex_xy_error_m":stats(vertex_xy),"survey_vertex_z_error_m":stats(vertex_z),
            "sampled_original_tin_height_error_m":stats(interior_z),
            "original_tin_samples_outside_candidate":interior_outside,
            "unpaired_interior_edges":unpaired,"exposed_boundary_edges":len(boundary),
            "projected_components":len(polygon_parts(union)),
            "slope_rise_run":stats(slopes),"faces_over_100_percent_grade":sum(v>1 for v in slopes),
            "conflicting_class_cells":sum(r["classification"]=="conflict" for r in rows),
            "source_tin_interpolation_assumed":True,"grade_semantics_verified":False,
            "vertical_datum_verified":False,"terrain_fusion":False,
            "continuous_accessible_ground_verified":False,"native_collision_verified":False,
            "geographic_accuracy_verified":False,"production_admitted":False}
    return raw,report

def terrain_controls(root,mosaic,receipt,output):
    # Reuse the previously qualified exact DTM and sampling implementation.
    # Record the full bounded raw grid and the real paved boundary constraints;
    # neither source is adjusted and no CRS is assigned to the raster.
    import numpy as np
    from geo.terrain_mesh import open_mosaic,GRID as DTM_GRID,MOSAIC_SHA
    from geo.br01_terrain_residuals import read_window,sample
    meta=json.loads((root/"manifest.json").read_bytes())
    raw=(root/"mesh.brmesh").read_bytes()
    if meta.get("kind")!="c04_paved_ground_candidate" or sha256(raw)!=meta.get("payload_sha256"):
        raise ValueError("paved payload identity")
    q=decode(raw);e,n,h=q.origin
    edges=Counter(tuple(sorted((a,b))) for t in q.triangles for a,b in zip(t[:3],(t[1],t[2],t[0])))
    vertices=sorted({i for (a,b),c in edges.items() if c==1 for i in (a,b)})
    e0,n0,e1,n1=meta["bounds_epsg7791"]
    ds=open_mosaic(mosaic,json.loads(receipt.read_bytes()))
    window=read_window(ds,[(e0-2,n0-2),(e1+2,n1+2)])
    if window is None:raise ValueError("no DTM coverage")
    a,col,row=window
    constraints=[];res=[]
    for i in vertices:
        x,y,z,_=q.vertices[i]
        east,north,alt=e+x,n-z,h+y
        v=sample(window,east,north)
        delta=None if v is None else alt-v[0]
        if delta is not None:res.append(abs(delta))
        constraints.append({"vertex":i,"east_north_z":[east,north,alt],
                            "source_dtm_tin_z":None if v is None else v[0],
                            "paved_minus_dtm_m":delta})
    output.mkdir(parents=True,exist_ok=False)
    grid=output/"dtm-window.npz"
    np.savez_compressed(grid,elevation=a,source_col=col,source_row=row,geotransform=np.asarray(DTM_GRID))
    report={"scope":"c04_terrain_boundary_controls","paved_payload_sha256":sha256(raw),
            "source_mosaic_sha256":MOSAIC_SHA,"dtm_window_sha256":sha256(grid.read_bytes()),
            "source_window_col_row_width_height":[col,row,a.shape[1],a.shape[0]],
            "valid_samples":int(np.isfinite(a).sum()),"nodata_samples":int(np.isnan(a).sum()),
            "paved_boundary_vertices":len(vertices),"sampled":len(res),"unavailable":len(vertices)-len(res),
            "absolute_paved_minus_dtm_m":stats(res),"constraints":constraints,
            "alignment_hypothesis":"numeric_identity_only","vertical_datum_verified":False,
            "source_heights_modified":False,"production_admitted":False}
    with (output/"controls.json").open("x") as f:json.dump(report,f,indent=2,sort_keys=True,allow_nan=False)
    print(json.dumps({k:v for k,v in report.items() if k!="constraints"},sort_keys=True))
    ds=None

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    b=sub.add_parser("build");b.add_argument("inventory",type=Path);b.add_argument("output",type=Path)
    c=sub.add_parser("terrain-controls");c.add_argument("paved",type=Path);c.add_argument("mosaic",type=Path)
    c.add_argument("receipt",type=Path);c.add_argument("output",type=Path)
    a=p.parse_args()
    if a.action=="terrain-controls":terrain_controls(a.paved,a.mosaic,a.receipt,a.output);return
    if a.inventory.stat().st_size>MAX_INPUT:raise ValueError("inventory size")
    data=a.inventory.read_bytes();m=json.loads(data)
    if (m.get("source_member_sha256")!=DBGT or m.get("zone_id")!="colle-aperto-01"
            or m.get("feature_inventory_scope")!="all_valid_selected_polygons" or m.get("production_admitted") is not False):
        raise ValueError("unexpected archived survey inventory identity")
    payload,r=build(m)
    r["source_inventory_sha256"]=sha256(data)
    publish(a.output,payload,r)
    print(json.dumps({k:v for k,v in r.items() if k not in ("cells","per_source_area_difference_m2")},sort_keys=True))
if __name__=="__main__":main()
