# SPDX-License-Identifier: GPL-3.0-only
"""Compare overlapping elevation samples without modifying the source grids."""
import argparse
import json
from pathlib import Path
import tempfile
import numpy as np
from osgeo import gdal
from geo.archive import digest, extract

def overlap(a,b):
    x1,y1,x2,y2=a["bounds"]
    u1,v1,u2,v2=b["bounds"]
    rect=(max(x1,u1),max(y1,v1),min(x2,u2),min(y2,v2))
    return rect if rect[2]>rect[0] and rect[3]>rect[1] else None

def window(row,rect):
    left,bottom,right,top=rect
    gt=row["geotransform"]
    raw=(left-gt[0],gt[3]-top,right-left,top-bottom)
    if any(abs(x-round(x))>1e-7 for x in raw):
        raise ValueError("nonaligned overlap")
    x,y,w,h=map(round,raw)
    if min(x,y)<0 or min(w,h)<1 or x+w>row["width"] or y+h>row["height"]:
        raise ValueError("overlap outside tile")
    return x,y,w,h

def compare(a,b):
    av,am=a
    bv,bm=b
    if av.shape!=bv.shape or am.shape!=av.shape or bm.shape!=bv.shape:
        raise ValueError("incompatible seam shapes")
    both=am & bm
    d=np.abs(av[both]-bv[both])
    return dict(shared_cells=int(av.size),both_valid=int(both.sum()),
                both_nodata=int((~am & ~bm).sum()),
                only_a_valid=int((am & ~bm).sum()),
                only_b_valid=int((~am & bm).sum()),
                differing_valid_samples=int((d!=0).sum()),
                max_abs_difference_source_units=float(d.max()) if d.size else None)

def audit_seams(archive,receipt,max_overlap_cells=1_000_000):
    if digest(archive)!=receipt["archive_sha256"] or not receipt["grid_aligned"]:
        raise ValueError("source receipt mismatch")
    rows=receipt["tiles"]
    if not rows or len(rows)>64 or len({r["member"] for r in rows})!=len(rows):
        raise ValueError("invalid tile inventory")
    tasks=[]
    for i,a in enumerate(rows):
        for j in range(i+1,len(rows)):
            rect=overlap(a,rows[j])
            if rect is not None:
                tasks.append((i,j,window(a,rect),window(rows[j],rect)))
    if sum(t[2][2]*t[2][3] for t in tasks)>max_overlap_cells:
        raise ValueError("overlap sample budget exceeded")
    pending={}
    results=[]
    old=gdal.GetConfigOption("AAIGRID_DATATYPE")
    try:
        gdal.SetConfigOption("AAIGRID_DATATYPE","Float64")
        with tempfile.TemporaryDirectory() as d:
            for i,row in enumerate(rows):
                path=Path(d)/f"{i}.asc"
                r=extract(archive,row["member"],path,max_bytes=64*1024*1024)
                if r["archive_sha256"]!=receipt["archive_sha256"] or r["sha256"]!=row["sha256"]:
                    raise ValueError("tile differs from inspected source")
                ds=gdal.OpenEx(str(path),gdal.OF_RASTER|gdal.OF_READONLY,allowed_drivers=["AAIGrid"])
                if ds is None or list(ds.GetGeoTransform())!=row["geotransform"] or (ds.RasterXSize,ds.RasterYSize)!=(row["width"],row["height"]):
                    raise ValueError("tile layout differs from receipt")
                band=ds.GetRasterBand(1)
                mask=band.GetMaskBand()
                for k,(a,b,aw,bw) in enumerate(tasks):
                    if i not in (a,b):
                        continue
                    w=aw if i==a else bw
                    values=band.ReadAsArray(*w)
                    valid=mask.ReadAsArray(*w)!=0
                    if values is None or not np.isfinite(values).all():
                        raise ValueError("invalid overlap samples")
                    nodata=band.GetNoDataValue()
                    if nodata is not None:
                        valid &= values!=nodata
                    if i==a:
                        pending[k]=(values,valid)
                    else:
                        comparison=compare(pending.pop(k),(values,valid))
                        results.append(dict(a=rows[a]["member"],b=rows[b]["member"],**comparison))
                mask=None
                band=None
                ds=None
                path.unlink()
    finally:
        gdal.SetConfigOption("AAIGRID_DATATYPE",old)
    if pending or len(results)!=len(tasks):
        raise ValueError("incomplete seam audit")
    count_fields=("shared_cells","both_valid","both_nodata","only_a_valid","only_b_valid","differing_valid_samples")
    totals={key:sum(r[key] for r in results) for key in count_fields}
    maxima=[r["max_abs_difference_source_units"] for r in results if r["max_abs_difference_source_units"] is not None]
    return dict(archive_sha256=receipt["archive_sha256"],pair_count=len(results),
                **totals,max_abs_difference_source_units=max(maxima) if maxima else None,
                shared_valid_samples_match_exactly=totals["both_valid"]>0 and totals["differing_valid_samples"]==0,
                no_overlap_conflicts=totals["differing_valid_samples"]==0,
                mask_disagreements=totals["only_a_valid"]+totals["only_b_valid"],
                pairs=results,source_modified=False,geometry_validated=False,
                world_compiler_admitted=False)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=Path)
    p.add_argument("receipt",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    r=audit_seams(a.archive,json.loads(a.receipt.read_text()))
    a.output.write_text(json.dumps(r,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in r.items() if k!="pairs"},sort_keys=True,allow_nan=False))
if __name__=="__main__":
    main()
