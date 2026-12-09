# SPDX-License-Identifier: GPL-3.0-only
"""Lossless source-grid mosaic. No CRS assignment, interpolation or height conversion."""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
import zipfile
import numpy as np
from osgeo import gdal
from geo.archive import digest, extract

def layout(receipt,max_cells):
    rows=receipt["tiles"]
    if not receipt["grid_aligned"] or not 1<=len(rows)<=64:
        raise ValueError("invalid tile inventory")
    if len({r["member"] for r in rows})!=len(rows):
        raise ValueError("duplicate tile")
    left,bottom,right,top=receipt["bounds"]
    def integer(x):
        if not math.isfinite(x) or abs(x-round(x))>1e-7:
            raise ValueError("unaligned mosaic")
        return round(x)
    w,h=integer(right-left),integer(top-bottom)
    if w<1 or h<1 or w*h>max_cells:
        raise ValueError("mosaic cell budget exceeded")
    windows=[]
    for r in rows:
        gt=r["geotransform"]
        if (gt[1],gt[2],gt[4],gt[5])!=(1,0,0,-1):
            raise ValueError("unexpected source grid")
        x,y=integer(gt[0]-left),integer(top-gt[3])
        tw,th=r["width"],r["height"]
        if min(x,y)<0 or min(tw,th)<1 or x+tw>w or y+th>h or tw*th>4_100_000:
            raise ValueError("invalid tile window")
        windows.append((x,y,tw,th))
    return rows,windows,(left,1,0,top,0,-1),w,h

def read_tile(archive,sha,row,path):
    rec=extract(archive,row["member"],path,max_bytes=64*1024*1024)
    if rec["sha256"]!=row["sha256"] or rec["archive_sha256"]!=sha:
        raise ValueError("source changed")
    ds=gdal.OpenEx(str(path),gdal.OF_RASTER|gdal.OF_READONLY,allowed_drivers=["AAIGrid"])
    if ds is None or ds.RasterCount!=1 or list(ds.GetGeoTransform())!=row["geotransform"] or (ds.RasterXSize,ds.RasterYSize)!=(row["width"],row["height"]):
        raise ValueError("tile layout mismatch")
    b=ds.GetRasterBand(1)
    if b.GetScale() not in (None,1.0) or b.GetOffset() not in (None,0.0):
        raise ValueError("unexpected source scaling")
    a=b.ReadAsArray()
    valid=b.GetMaskBand().ReadAsArray()!=0
    if a is None or not np.isfinite(a).all():
        raise ValueError("invalid source samples")
    nodata=b.GetNoDataValue()
    if nodata is not None:
        valid &= a!=nodata
    if int(valid.sum())!=row["valid_cells"]:
        raise ValueError("tile mask differs from receipt")
    a=np.where(valid,a,np.nan).astype(np.float64,copy=False)
    b=None
    ds=None
    path.unlink()
    return a,valid

def require_ok(result,message):
    if result not in (None,0):
        raise RuntimeError(message)

def compile_mosaic(archive,receipt,output,max_cells=70_000_000):
    output=Path(output)
    if output.exists() or output.is_symlink():
        raise ValueError("output already exists")
    sha=receipt["archive_sha256"]
    if digest(archive)!=sha:
        raise ValueError("archive checksum mismatch")
    rows,windows,gt,w,h=layout(receipt,max_cells)
    with zipfile.ZipFile(archive) as z:
        if sorted(z.namelist())!=sorted(r["member"] for r in rows):
            raise ValueError("archive inventory mismatch")
    output.parent.mkdir(parents=True,exist_ok=True)
    # Worst-case uncompressed raster, temporary coverage, one source tile and overhead.
    if shutil.disk_usage(output.parent).free < 10*w*h+128*1024*1024:
        raise ValueError("insufficient free disk for bounded mosaic")
    old=gdal.GetConfigOption("AAIGRID_DATATYPE")
    try:
        gdal.SetConfigOption("AAIGRID_DATATYPE","Float64")
        with tempfile.TemporaryDirectory(dir=output.parent) as temp:
            root=Path(temp)
            tmp=root/"mosaic.tif"
            coverage=np.memmap(root/"coverage.bin",mode="w+",dtype=np.uint8,shape=(h,w))
            coverage[:]=0
            ds=gdal.GetDriverByName("GTiff").Create(str(tmp),w,h,1,gdal.GDT_Float64,
                options=["TILED=YES","COMPRESS=DEFLATE","PREDICTOR=3","BIGTIFF=IF_SAFER"])
            if ds is None:
                raise RuntimeError("cannot create mosaic")
            require_ok(ds.SetGeoTransform(gt),"geotransform write failed")
            ds.SetMetadataItem("SOURCE_SHA256",sha)
            ds.SetMetadataItem("GEOGRAPHIC_ADMISSION","UNVERIFIED_CRS_AND_VERTICAL_DATUM")
            b=ds.GetRasterBand(1)
            require_ok(b.SetNoDataValue(float("nan")),"NoData declaration failed")
            require_ok(b.Fill(float("nan")),"initialization failed")
            unique_valid=duplicates_valid=duplicates_nodata=0
            for i,(r,(x,y,tw,th)) in enumerate(zip(rows,windows)):
                a,valid=read_tile(archive,sha,r,root/f"{i}.asc")
                seen=coverage[y:y+th,x:x+tw]!=0
                existing=b.ReadAsArray(x,y,tw,th)
                ev=np.isfinite(existing)
                if np.any(seen & (ev!=valid)) or np.any(seen & valid & (existing!=a)):
                    raise ValueError("conflicting overlapping samples; no automatic merge")
                unique_valid+=int((~seen & valid).sum())
                duplicates_valid+=int((seen & valid).sum())
                duplicates_nodata+=int((seen & ~valid).sum())
                require_ok(b.WriteArray(a,x,y),"tile write failed")
                coverage[y:y+th,x:x+tw]=1
            if unique_valid+duplicates_valid!=receipt["valid_cells"]:
                raise ValueError("source sample accounting mismatch")
            coverage.flush()
            # Count coverage in strips to avoid allocating a city-wide Boolean array.
            covered=sum(int(coverage[y:y+256].sum()) for y in range(0,h,256))
            del coverage
            b=None
            ds.FlushCache()
            ds=None
            # Reopen actual encoded output; independently compare every original sample.
            check=gdal.OpenEx(str(tmp),gdal.OF_RASTER|gdal.OF_READONLY,allowed_drivers=["GTiff"])
            if check is None or tuple(check.GetGeoTransform())!=gt or check.GetSpatialRef() is not None:
                raise ValueError("mosaic output frame mismatch")
            cb=check.GetRasterBand(1)
            if cb.DataType!=gdal.GDT_Float64 or not math.isnan(cb.GetNoDataValue()):
                raise ValueError("mosaic representation mismatch")
            for i,(r,(x,y,tw,th)) in enumerate(zip(rows,windows)):
                a,_=read_tile(archive,sha,r,root/f"verify-{i}.asc")
                decoded=cb.ReadAsArray(x,y,tw,th)
                if not np.array_equal(a,decoded,equal_nan=True):
                    raise ValueError("lossless roundtrip failed")
            decoded_valid=0
            for y in range(0,h,256):
                arr=cb.ReadAsArray(0,y,w,min(256,h-y))
                if np.isinf(arr).any():
                    raise ValueError("invalid output samples")
                decoded_valid+=int(np.isfinite(arr).sum())
            if decoded_valid!=unique_valid:
                raise ValueError("unexpected valid output samples")
            cb=None
            check=None
            out_sha=digest(tmp)
            out_bytes=tmp.stat().st_size
            os.link(tmp,output)
    finally:
        gdal.SetConfigOption("AAIGRID_DATATYPE",old)
    return dict(archive_sha256=sha,mosaic_sha256=out_sha,mosaic_bytes=out_bytes,
                width=w,height=h,geotransform=list(gt),unique_valid_cells=unique_valid,
                duplicate_valid_cells_removed=duplicates_valid,duplicate_nodata_cells_removed=duplicates_nodata,
                covered_cells=covered,uncovered_cells=w*h-covered,
                nodata_cells=w*h-unique_valid,roundtrip_all_source_samples_exact=True,
                sample_reference="pixel_center",resampling=False,crs_assigned=False,
                vertical_datum_verified=False,geometry_validated=False,world_compiler_admitted=False)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=Path)
    p.add_argument("receipt",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--report",type=Path,required=True)
    a=p.parse_args()
    r=compile_mosaic(a.archive,json.loads(a.receipt.read_text()),a.output)
    a.report.write_text(json.dumps(r,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print(json.dumps(r,sort_keys=True,allow_nan=False))
if __name__=="__main__":
    main()
