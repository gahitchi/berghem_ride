# SPDX-License-Identifier: GPL-3.0-only
"""Read a bounded original DTM window, with explicit numeric alignment only.

Reuse the audited source lattice and canonical terrain triangulator. Neither
source is shifted or resampled. This independent visual layer is not fused
with the road, and is never admitted to collision.
"""
import base64
import math
from pathlib import Path
import tempfile
import numpy as np
from osgeo import gdal
from geo.archive import digest
from geo.asc_audit import audit
from geo.mosaic import layout,read_tile
from geo.terrain_mesh import ARCHIVE_SHA,GRID,SHAPE,TILE,compile_window
from geo.world_mesh import decode,sha256,encode
from geo.world_collection import rebase
from geo.br01_terrain_residuals import surface_heights
from geo.residuals import summarize

MAX_SAMPLES=800000
MAX_ROAD_SAMPLES=200000
MAX_TRIANGLES=1600000

def sample_window(bounds):
    # Include the pixel-centre samples enclosing the requested rectangle.
    e0,n0,e1,n1=bounds
    if not all(math.isfinite(v) for v in bounds) or not (e0<e1 and n0<n1):
        raise ValueError("invalid terrain selection")
    c0=max(0,math.floor(e0-GRID[0]-.5))
    c1=min(SHAPE[0],math.ceil(e1-GRID[0]-.5)+1)
    r0=max(0,math.floor(GRID[3]-.5-n1))
    r1=min(SHAPE[1],math.ceil(GRID[3]-.5-n0)+1)
    if min(c1-c0,r1-r0)<2 or (c1-c0)*(r1-r0)>MAX_SAMPLES:
        raise ValueError("terrain sample window budget or outside source")
    return c0,r0,c1,r1

def merge_window(grid,seen,values,valid,dx,dy):
    h,w=values.shape
    if valid.shape!=(h,w) or min(dx,dy)<0 or dx+w>grid.shape[1] or dy+h>grid.shape[0]:
        raise ValueError("invalid intersected terrain window")
    dst=grid[dy:dy+h,dx:dx+w]
    mask=seen[dy:dy+h,dx:dx+w]
    if np.any(mask & (np.isfinite(dst)!=valid)) or np.any(mask & valid & (dst!=values)):
        raise ValueError("conflicting source elevation or mask at duplicate samples")
    dst[:]=np.where(valid,values,np.nan)
    mask[:]=True

def read_window(archive,bounds,temp_parent):
    if digest(archive)!=ARCHIVE_SHA:
        raise ValueError("terrain archive differs from pinned acquisition")
    receipt=audit(archive,ARCHIVE_SHA,expected_tiles=19)
    rows,windows,gt,w,h=layout(receipt,70_000_000)
    if tuple(gt)!=GRID or (w,h)!=SHAPE:
        raise ValueError("terrain source lattice differs from pinned geometry")
    c0,r0,c1,r1=sample_window(bounds)
    grid=np.full((r1-r0,c1-c0),np.nan,dtype=np.float64)
    seen=np.zeros(grid.shape,dtype=bool)
    previous=gdal.GetConfigOption("AAIGRID_DATATYPE")
    used=[]
    try:
        gdal.SetConfigOption("AAIGRID_DATATYPE","Float64")
        with tempfile.TemporaryDirectory(dir=temp_parent,prefix=".dtm-window-") as tmp:
            for i,(row,(x,y,tw,th)) in enumerate(zip(rows,windows)):
                a,b=max(c0,x),max(r0,y)
                c,d=min(c1,x+tw),min(r1,y+th)
                if a>=c or b>=d:
                    continue
                values,valid=read_tile(archive,ARCHIVE_SHA,row,Path(tmp)/f"{i}.asc")
                merge_window(grid,seen,values[b-y:d-y,a-x:c-x],
                             valid[b-y:d-y,a-x:c-x],a-c0,b-r0)
                used.append({"member":row["member"],"sha256":row["sha256"],
                             "intersected_sample_window":[a,b,c-a,d-b]})
    finally:
        gdal.SetConfigOption("AAIGRID_DATATYPE",previous)
    if not np.isfinite(grid).any():
        raise ValueError("no valid DTM samples in inspection window")
    return grid,c0,r0,{"source_archive_sha256":ARCHIVE_SHA,"source_members":used,
        "sample_window":[c0,r0,c1-c0,r1-r0],"source_geotransform":list(GRID),
        "covered_samples":int(seen.sum()),"valid_samples":int(np.isfinite(grid).sum()),
        "uncovered_samples":int((~seen).sum()),"nodata_samples":int((seen & ~np.isfinite(grid)).sum()),
        "overlap_policy":"exact duplicate sample/mask equality",
        "horizontal_hypothesis":"numeric_identity_only","crs_assigned":False,
        "vertical_datum_verified":False,"vertical_offset_fitted":False,"resampling":False}

def compile_tiles(grid,c0,r0,origin):
    groups=[];records=[];total=0
    h,w=grid.shape
    if grid.ndim!=2 or h*w>MAX_SAMPLES or min(h,w)<2:
        raise ValueError("invalid terrain sample array")
    for y in range(0,h-1,TILE):
        for x in range(0,w-1,TILE):
            a=grid[y:min(h,y+TILE+1),x:min(w,x+TILE+1)]
            data,report=compile_window(a,np.isfinite(a),c0+x,r0+y,GRID,*SHAPE)
            q=decode(data)
            if q.triangles:
                # The canonical source compiler already checked sub-mm float
                # conversion. Rebase without changing the original heights.
                rebased,local,error=rebase(q,origin)
                if any(v[1]!=p[1] for v,p in zip(local.vertices,q.vertices)):
                    raise ValueError("terrain height changed during rebase")
                total+=len(local.triangles)
                if total>MAX_TRIANGLES:
                    raise ValueError("terrain triangle budget")
                ident=f"dtm-{c0+x}-{r0+y}"
                groups.append((ident,local))
                records.append({"id":ident,"sample_window":report["source_sample_window"],
                                "triangles":len(local.triangles),"vertices":len(local.vertices),
                                "source_payload_sha256":sha256(data),"rebased_payload_sha256":sha256(rebased),
                                "max_source_height_float_error":report["max_height_float_error_source_units"],
                                "rebase_error":error,"unavailable_cells":report["unavailable_cells"]})
            else:
                records.append({"id":f"dtm-{c0+x}-{r0+y}","sample_window":report["source_sample_window"],
                                "triangles":0,"vertices":0,"unavailable_cells":report["unavailable_cells"]})
    if not groups:
        raise ValueError("no complete DTM cells")
    if sum(r["triangles"]//2+r["unavailable_cells"] for r in records)!=(w-1)*(h-1):
        raise ValueError("terrain cell accounting mismatch")
    return groups,records

def height_disagreement(grid,c0,r0,groups,origin):
    e,n,h=origin
    results={}
    for layer in ("road","pedestrian"):
        # Unique original-derived quantized boundary samples; no vertical fit.
        points={tuple(v[:3]) for _,q in groups.get(layer,[]) for v in q.vertices}
        if len(points)>MAX_ROAD_SAMPLES:
            raise ValueError("source comparison sample budget")
        residual=[];outside=0
        for x,y,z in sorted(points):
            col=e+x-GRID[0]-.5-c0
            row=GRID[3]-.5-(n-z)-r0
            i,j=math.floor(col),math.floor(row)
            if i<0 or j<0 or i+1>=grid.shape[1] or j+1>=grid.shape[0]:
                outside+=1
                continue
            heights=surface_heights(grid[j:j+2,i:i+2],col-i,row-j)
            if heights is None:
                outside+=1
                continue
            residual.append(y+h-heights[0])
        if len(points)!=len(residual)+outside:
            raise ValueError("height comparison accounting")
        results[layer]={"requested":len(points),"nodata_or_outside":outside,
                        "source_minus_dtm":summarize(residual)}
    return results

def hillshade(grid,c0,r0,origin):
    # Derived visualization, not a resampled elevation raster. Only cells with
    # their full four-neighbour stencil get directional shading.
    valid=np.isfinite(grid)
    shade=np.full(grid.shape,.64,dtype=np.float64)
    a=grid[1:-1,1:-1]
    dx=(grid[1:-1,2:]-grid[1:-1,:-2])*.5
    dz=(grid[2:,1:-1]-grid[:-2,1:-1])*.5
    good=np.isfinite(a)&np.isfinite(dx)&np.isfinite(dz)
    norm=np.sqrt(1+dx[good]**2+dz[good]**2)
    light=np.clip((.46*dx[good]+.76+.46*dz[good])/norm,0,1)
    shade[1:-1,1:-1][good]=.32+.68*light
    rgba=np.zeros((*grid.shape,4),dtype=np.uint8)
    for i,channel in enumerate((119,146,101)):
        rgba[:,:,i]=(shade*channel).astype(np.uint8)
    rgba[:,:,3]=np.where(valid,255,0).astype(np.uint8)
    return {"width":grid.shape[1],"height":grid.shape[0],
            "x":GRID[0]+c0-origin[0],"z":origin[1]-GRID[3]+r0,
            "rgba_base64":base64.b64encode(rgba.tobytes()).decode("ascii"),
            "visualization":"derived_hillshade_native_pixel_grid"}

def build(archive,bounds,origin,groups,temp_parent):
    grid,c0,r0,report=read_window(archive,bounds,temp_parent)
    meshes,tiles=compile_tiles(grid,c0,r0,origin)
    report.update(tiles=tiles,triangle_count=sum(len(q.triangles) for _,q in meshes),
                  vertex_count=sum(len(q.vertices) for _,q in meshes),
                  height_range=[float(np.nanmin(grid)),float(np.nanmax(grid))],
                  comparison=height_disagreement(grid,c0,r0,groups,origin),
                  terrain_road_fusion=False,collision_enabled=False,source_heights_modified=False,
                  geographic_accuracy_verified=False,production_admitted=False)
    return meshes,hillshade(grid,c0,r0,origin),report
