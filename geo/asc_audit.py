# SPDX-License-Identifier: GPL-3.0-only
"""Inspect source ASC samples without assigning an unverified datum or filling holes."""
import argparse
import json
import math
from pathlib import Path
import tempfile
import zipfile
import numpy as np
from osgeo import gdal
from geo.archive import digest, extract, validate_member

def inspect_tile(path, max_cells=4_100_000, expected_step=1.0):
    # Preserve decimal values from the ASCII source in double precision.
    previous = gdal.GetConfigOption("AAIGRID_DATATYPE")
    ds = None
    try:
        gdal.SetConfigOption("AAIGRID_DATATYPE", "Float64")
        ds = gdal.OpenEx(str(path), gdal.OF_RASTER | gdal.OF_READONLY,
                         allowed_drivers=["AAIGrid"])
        if ds is None or ds.RasterCount != 1:
            raise ValueError("one AAIGrid elevation band required")
        w, h = ds.RasterXSize, ds.RasterYSize
        if w < 1 or h < 1 or w*h > max_cells:
            raise ValueError("tile cell budget exceeded")
        gt = ds.GetGeoTransform(can_return_null=True)
        if (gt is None or not all(math.isfinite(x) for x in gt)
                or gt[2] != 0 or gt[4] != 0
                or abs(gt[1]-expected_step)>1e-9 or abs(gt[5]+expected_step)>1e-9):
            raise ValueError("unexpected grid spacing or orientation")
        band = ds.GetRasterBand(1)
        if band.GetScale() not in (None,1.0) or band.GetOffset() not in (None,0.0):
            raise ValueError("unexpected scaling")
        nodata = band.GetNoDataValue()
        if nodata is not None and not math.isfinite(nodata):
            raise ValueError("nonfinite NoData marker")
        values = band.ReadAsArray()
        if values is None or values.shape != (h,w):
            raise ValueError("incomplete tile")
        if not np.isfinite(values).all():
            raise ValueError("nonfinite sample")
        valid = band.GetMaskBand().ReadAsArray() != 0
        if nodata is not None:
            valid &= values != nodata
        n = int(valid.sum())
        srs = ds.GetSpatialRef()
        return dict(width=w,height=h,geotransform=list(gt),
                    bounds=[gt[0],gt[3]+h*gt[5],gt[0]+w*gt[1],gt[3]],
                    cells=w*h,valid_cells=n,nodata_cells=w*h-n,
                    nodata_value=nodata,source_min=float(values[valid].min()) if n else None,
                    source_max=float(values[valid].max()) if n else None,
                    embedded_crs=srs.ExportToWkt() if srs else None,
                    embedded_unit=band.GetUnitType() or None,
                    sample_reference="pixel_center")
    finally:
        ds=None
        gdal.SetConfigOption("AAIGRID_DATATYPE",previous)

def audit(archive, expected_sha, max_total_bytes=768*1024*1024,
          max_tiles=64, expected_tiles=None):
    actual=digest(archive)
    if actual!=expected_sha:
        raise ValueError("archive differs from pinned acquisition receipt")
    with zipfile.ZipFile(archive) as z:
        infos=z.infolist()
        if not infos or len(infos)>max_tiles:
            raise ValueError("archive tile count out of bounds")
        if expected_tiles is not None and len(infos)!=expected_tiles:
            raise ValueError("unexpected tile count")
        names=[i.filename for i in infos]
        if len(set(names))!=len(names):
            raise ValueError("duplicate archive member")
        if sum(i.file_size for i in infos)>max_total_bytes:
            raise ValueError("archive exceeds total extraction budget")
        for i in infos:
            validate_member(i)
            if Path(i.filename).suffix.lower()!=".asc":
                raise ValueError("unexpected member type")
    rows=[]
    # Only one extracted tile at a time; CRC is checked by zipfile during extraction.
    with tempfile.TemporaryDirectory() as d:
        for i,name in enumerate(sorted(names)):
            path=Path(d)/f"{i}.asc"
            rec=extract(archive,name,path,max_bytes=min(max_total_bytes,64*1024*1024))
            if rec["archive_sha256"]!=actual:
                raise ValueError("archive changed during inspection")
            row=inspect_tile(path)
            row.update(member=name,sha256=rec["sha256"],bytes=rec["bytes"])
            rows.append(row)
            path.unlink()
    x0,y0=rows[0]["geotransform"][0],rows[0]["geotransform"][3]
    for r in rows:
        gt=r["geotransform"]
        for offset in (gt[0]-x0,gt[3]-y0):
            if abs(offset-round(offset))>1e-7:
                raise ValueError("tiles not aligned to common one-unit grid")
    overlaps=[]
    for i,a in enumerate(rows):
        for b in rows[i+1:]:
            x1,y1,x2,y2=a["bounds"]
            u1,v1,u2,v2=b["bounds"]
            area=max(0,min(x2,u2)-max(x1,u1))*max(0,min(y2,v2)-max(y1,v1))
            if area>0:
                overlaps.append(dict(a=a["member"],b=b["member"],area_grid_units_squared=area))
    ranges=[r for r in rows if r["valid_cells"]]
    if not ranges:
        raise ValueError("archive contains no valid samples")
    return dict(archive_sha256=actual,tiles=rows,tile_count=len(rows),
                grid_spacing_source_units=1.0,grid_aligned=True,
                bounds=[min(r["bounds"][0] for r in rows),min(r["bounds"][1] for r in rows),
                        max(r["bounds"][2] for r in rows),max(r["bounds"][3] for r in rows)],
                valid_cells=sum(r["valid_cells"] for r in rows),
                nodata_cells=sum(r["nodata_cells"] for r in rows),
                source_min=min(r["source_min"] for r in ranges),
                source_max=max(r["source_max"] for r in ranges),
                overlapping_tile_extents=overlaps,
                archive_members_read_and_hashed=True,
                source_samples_inspected=True,
                crs_independently_verified=False,vertical_datum_independently_verified=False,
                geometry_validated=False,world_compiler_admitted=False)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=Path)
    p.add_argument("--sha256",required=True)
    p.add_argument("--expected-tiles",type=int)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    r=audit(a.archive,a.sha256,expected_tiles=a.expected_tiles)
    a.output.write_text(json.dumps(r,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in r.items() if k!="tiles"},sort_keys=True,allow_nan=False))

if __name__=="__main__":
    main()
