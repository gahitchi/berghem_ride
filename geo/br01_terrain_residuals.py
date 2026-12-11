# SPDX-License-Identifier: GPL-3.0-only
"""Compare the original road survey and the canonical road/DTM surfaces.

Diagnostic only: no CRS assignment, fitted datum, terrain carving or geometry
publication. Every height is in its own unverified source vertical reference.
"""
import argparse
import json
import math
from pathlib import Path
import numpy as np
from geo.cross_reference import transformations
from geo.residuals import summarize
from geo.terrain_mesh import open_mosaic,GRID,MOSAIC_SHA
from geo.world_collection import read_bounded,read_part,road_source_vertices,sha256,DBGT

MAX_SAMPLES=20000
MAX_WINDOW_CELLS=1000000
SAMPLE_BLOCK=128

def surface_heights(a,u,v):
    """Same NE–SW diagonal as terrain_mesh; bilinear is comparison only."""
    if a.shape!=(2,2) or not np.isfinite(a).all():
        return None
    if not (0<=u<=1 and 0<=v<=1):
        raise ValueError("outside sample cell")
    nw,ne,sw,se=map(float,(a[0,0],a[0,1],a[1,0],a[1,1]))
    if u+v<=1:
        tin=nw+(ne-nw)*u+(sw-nw)*v
    else:
        tin=se+(sw-se)*(1-u)+(ne-se)*(1-v)
    bilinear=(1-v)*((1-u)*nw+u*ne)+v*((1-u)*sw+u*se)
    return tin,bilinear

def read_window(ds,points):
    """Bounded pixel-center window covering transformed sample positions."""
    cols=[(x-GRID[0])/GRID[1]-.5 for x,y in points]
    rows=[(y-GRID[3])/GRID[5]-.5 for x,y in points]
    if not cols or not all(math.isfinite(x) for x in cols+rows):
        raise ValueError("invalid transformed sample coordinates")
    w,h=ds.RasterXSize,ds.RasterYSize
    x0=max(0,math.floor(min(cols)));y0=max(0,math.floor(min(rows)))
    x1=min(w,math.floor(max(cols))+2);y1=min(h,math.floor(max(rows))+2)
    if x0>=x1 or y0>=y1:
        return None
    if (x1-x0)*(y1-y0)>MAX_WINDOW_CELLS:
        raise ValueError("terrain comparison window exceeds budget")
    grid=ds.GetRasterBand(1).ReadAsArray(x0,y0,x1-x0,y1-y0)
    if grid is None or grid.shape!=(y1-y0,x1-x0) or grid.dtype!=np.float64 or np.isinf(grid).any():
        raise ValueError("invalid bounded terrain read")
    return grid,x0,y0

def sample(window,x,y):
    if window is None:
        return None
    grid,x0,y0=window
    c=(x-GRID[0])/GRID[1]-.5
    r=(y-GRID[3])/GRID[5]-.5
    i,j=math.floor(c),math.floor(r)
    u,v=c-i,r-j
    i-=x0;j-=y0
    if i<0 or j<0 or i+1>=grid.shape[1] or j+1>=grid.shape[0]:
        return None
    return surface_heights(grid[j:j+2,i:i+2],u,v)

def read_samples(preview):
    raw=read_bounded(preview/"preview-receipt.json",2*1024*1024)
    receipt=json.loads(raw)
    root=preview/"collection"
    data=read_bounded(root/"collection.json",2*1024*1024)
    collection=json.loads(data)
    if (receipt.get("collection_available") is not True or receipt.get("collection_manifest_sha256")!=sha256(data)
            or collection.get("source_family")!=["road",DBGT,"AC_VEI"]
            or collection.get("production_admitted") is not False
            or collection.get("terrain_road_fusion") is not False
            or collection["checks"]["positive_area_overlaps"]!=0):
        raise ValueError("unqualified road preview identity")
    samples=[];seen=set();boundary_keys=set();nv=nt=0
    for row in collection["parts"]:
        name=row["id"]
        import re
        if not isinstance(name,str) or not re.fullmatch(r"AC_VEI-[0-9]+-[0-9]+",name) or name in seen:
            raise ValueError("invalid collection part identity")
        seen.add(name)
        original=read_part(preview/"originals"/name)
        actual=read_part(root/name)
        if (original["name"]!=name or actual["name"]!=name
                or original["family"]!=("road",DBGT,"AC_VEI") or actual["family"]!=original["family"]
                or sha256(original["manifest_raw"])!=row["original_manifest_sha256"]
                or sha256(original["payload"])!=row["original_payload_sha256"]
                or sha256(actual["payload"])!=row["payload_sha256"]
                or list(actual["mesh"].origin)!=collection["origin_east_north_height"]):
            raise ValueError("road part identity or hash mismatch")
        src=road_source_vertices(original["mesh"],original["manifest"])
        mesh=actual["mesh"]
        if mesh.triangles!=original["mesh"].triangles or [v[3] for v in mesh.vertices]!=[v[3] for v in original["mesh"].vertices]:
            raise ValueError("canonical road topology changed")
        nv+=len(mesh.vertices);nt+=len(mesh.triangles)
        # Compare surveyed vertices independently of the derived road surface.
        for key,p in src.items():
            if p not in boundary_keys:
                boundary_keys.add(p)
                samples.append(("survey_boundary",p))
        # Centroid of each actual canonical triangle, with original survey
        # vertical units restored. This is derived planar interpolation only.
        e,n,h=mesh.origin
        for t in mesh.triangles:
            a,b,c=(mesh.vertices[i] for i in t[:3])
            p=tuple(math.fsum(v[i] for v in (a,b,c))/3 for i in range(3))
            samples.append(("canonical_road_interior",(e+p[0],n-p[2],h+p[1])))
        if len(samples)>MAX_SAMPLES:
            raise ValueError("road comparison sample budget")
    if not seen or nv!=collection["vertices"] or nt!=collection["triangles"] or nt!=receipt["triangles"]:
        raise ValueError("incomplete preview sample inventory")
    return samples,sha256(data)

def distributed_indices(count,budget):
    """Deterministic evenly spaced sample indices, without replacement."""
    if type(count) is not int or type(budget) is not int or min(count,budget)<0:
        raise ValueError("invalid sample budget")
    n=min(count,budget)
    return [i*count//n for i in range(n)] if n else []


def read_regional_samples(road):
    from geo.br01_pedestrian_overlay import road_identity
    m,mesh=road_identity(road)
    if m.get("selection_method")!="regional_source_seam_component":
        raise ValueError("regional road bundle required")
    parts=m["parts"]
    if not isinstance(parts,list) or not 1<=len(parts)<=512:
        raise ValueError("regional terrain sample part budget")
    source=[];interior=[];nv=nt=0;seen=set()
    e,n,h=mesh.origin
    for i,row in enumerate(parts):
        ident=row["id"]
        import re
        if not isinstance(ident,str) or not re.fullmatch(r"AC_VEI-[0-9]+-[0-9]+",ident) or ident in seen:
            raise ValueError("invalid regional terrain part identity")
        seen.add(ident)
        original=read_part(road/"originals"/ident)
        if (original["name"]!=ident or original["family"]!=("road",DBGT,"AC_VEI")
                or sha256(original["manifest_raw"])!=row["original_manifest_sha256"]
                or sha256(original["payload"])!=row["original_payload_sha256"]):
            raise ValueError("regional terrain original identity mismatch")
        if row["vertex_start"]!=nv or row["triangle_start"]!=nt or row["vertex_count"]!=len(original["mesh"].vertices) or row["triangle_count"]!=len(original["mesh"].triangles):
            raise ValueError("regional terrain source range mismatch")
        src=road_source_vertices(original["mesh"],original["manifest"])
        source.extend(tuple(p) for _,p in sorted(src.items()))
        end=nt+row["triangle_count"]
        if end>len(mesh.triangles):raise ValueError("regional terrain triangle span")
        for t in mesh.triangles[nt:end]:
            if t[4]!=i or any(not nv<=j<nv+row["vertex_count"] for j in t[:3]):
                raise ValueError("regional terrain triangle identity mismatch")
            vertices=[mesh.vertices[j] for j in t[:3]]
            p=tuple(math.fsum(v[k] for v in vertices)/3 for k in range(3))
            interior.append((e+p[0],n-p[2],h+p[1]))
        nv+=row["vertex_count"];nt=end
    if nv!=len(mesh.vertices) or nt!=len(mesh.triangles):
        raise ValueError("regional terrain incomplete source inventory")
    # Shared surveyed vertices occur in more than one source part. Count
    # each distinct XYZ exactly once; retain deterministic source order.
    source=list(dict.fromkeys(source))
    ns=distributed_indices(len(source),MAX_SAMPLES//2)
    ni=distributed_indices(len(interior),MAX_SAMPLES-len(ns))
    samples=[("survey_boundary",source[i]) for i in ns]+[("canonical_road_interior",interior[i]) for i in ni]
    return samples,{"road_payload_sha256":m["payload_sha256"],
                    "survey_boundary_available":len(source),"canonical_road_interior_available":len(interior),
                    "survey_boundary_sampled":len(ns),"canonical_road_interior_sampled":len(ni),
                    "sample_selection":"deterministic_even_index_stratified_by_sample_kind"}


def compare(ds,samples,transforms):
    results=[]
    for epsg,tr in sorted(transforms.items()):
        if tr is None:
            results.append({"candidate_epsg":epsg,"operation_available":False})
            continue
        transformed=[]
        groups={k:{"requested":0,"transform_failed":0,"nodata_or_outside":0,
                   "tin":[],"bilinear":[],"interpolation_difference":[]} for k in ("survey_boundary","canonical_road_interior")}
        for kind,(x,y,z) in samples:
            g=groups[kind];g["requested"]+=1
            try:
                tx,ty,_=tr.TransformPoint(x,y)
                if not all(math.isfinite(v) for v in (tx,ty,z)):
                    raise ValueError("nonfinite coordinate")
            except (RuntimeError,ValueError,OverflowError):
                g["transform_failed"]+=1
                continue
            transformed.append((kind,tx,ty,z))
        # Spatially group sample cells instead of reading one large bounding
        # rectangle. Each block retains the neighboring pixel needed for
        # the same exact TIN/bilinear interpolation.
        blocks={}
        for kind,x,y,z in transformed:
            col=math.floor((x-GRID[0])/GRID[1]-.5)
            row=math.floor((y-GRID[3])/GRID[5]-.5)
            if not (0<=col<ds.RasterXSize-1 and 0<=row<ds.RasterYSize-1):
                groups[kind]["nodata_or_outside"]+=1
                continue
            blocks.setdefault((col//SAMPLE_BLOCK,row//SAMPLE_BLOCK),[]).append((kind,x,y,z))
        for _,block in sorted(blocks.items()):
            window=read_window(ds,[(x,y) for _,x,y,_ in block])
            for kind,x,y,z in block:
                g=groups[kind]
                heights=sample(window,x,y)
                if heights is None:
                    g["nodata_or_outside"]+=1
                    continue
                tin,bilinear=heights
                g["tin"].append(z-tin)
                g["bilinear"].append(z-bilinear)
                g["interpolation_difference"].append(tin-bilinear)
        report={}
        for k,g in groups.items():
            if g["requested"]!=g["transform_failed"]+g["nodata_or_outside"]+len(g["tin"]):
                raise ValueError("sample accounting mismatch")
            report[k]={**{name:g[name] for name in ("requested","transform_failed","nodata_or_outside")},
                       "road_minus_canonical_terrain":summarize(g["tin"]),
                       "road_minus_bilinear_source":summarize(g["bilinear"]),
                       "terrain_tin_minus_bilinear":summarize(g["interpolation_difference"])}
        results.append({"candidate_epsg":epsg,"operation_available":True,"read_blocks":len(blocks),"groups":report})
    return results

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("preview",type=Path)
    p.add_argument("mosaic",type=Path)
    p.add_argument("mosaic_receipt",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--regional",action="store_true",help="compare authenticated regional ride bundle instead of named preview")
    a=p.parse_args()
    if a.regional:
        samples,identity=read_regional_samples(a.preview)
    else:
        samples,digest=read_samples(a.preview)
        identity={"collection_manifest_sha256":digest}
    ds=open_mosaic(a.mosaic,json.loads(read_bounded(a.mosaic_receipt,2*1024*1024)))
    result={"scope":"br01_local_road_terrain_residuals",**identity,
            "dtm_mosaic_sha256":MOSAIC_SHA,"sample_count":len(samples),
            "candidate_results":compare(ds,samples,transformations()),
            "crs_assigned":False,"vertical_datum_verified":False,"offset_fitted":False,
            "geographic_accuracy_verified":False,"terrain_road_fusion":False,
            "production_admitted":False}
    with a.output.open("x") as f:
        json.dump(result,f,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")
    print(json.dumps(result,sort_keys=True,allow_nan=False))

if __name__=="__main__":
    main()
