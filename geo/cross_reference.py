# SPDX-License-Identifier: GPL-3.0-only
"""Compare independent source heights under named horizontal CRS hypotheses.

A residual is not a datum identification, accuracy certification, or permission to
reproject the source. Never fit a vertical offset or assign a CRS automatically.
"""
import argparse
import json
import math
from pathlib import Path
import re
import tempfile
import numpy as np
from osgeo import gdal, ogr, osr
from geo.archive import digest, extract
from geo.residuals import inspect as inspect_residuals
from geo.district_probe import pinned_projected_district

CANDIDATES=(7791,32632,25832)
PIN_DBGT="48f7bf0874ef823738408dc17cbcc8c8d5552a093744ac1e27b5ac6063ba850e"
PIN_DTM="6ff0d37eb80582a32f3fe0b51ec404f114cdcd76e6d94a5b2868332a0b72f291"

def spot_layer(name):
    key=re.sub(r"[^a-z0-9]","",name.lower())
    return key in {"ptquo","p050102","050102","puntoquotato","puntiquotati"} or bool(
        re.fullmatch(r"(?:[a-z]{0,3})050102(?:ptquo)?",key))

def sample(grid,gt,x,y):
    # Bilinear interpolation for diagnostics only, never for output terrain.
    col=(x-gt[0])/gt[1]-.5
    row=(y-gt[3])/gt[5]-.5
    if not math.isfinite(col) or not math.isfinite(row):
        return None
    i,j=math.floor(col),math.floor(row)
    if i<0 or j<0 or i+1>=grid.shape[1] or j+1>=grid.shape[0]:
        return None
    a=grid[j:j+2,i:i+2]
    if not np.isfinite(a).all():
        return None
    u,v=col-i,row-j
    return float((1-v)*((1-u)*a[0,0]+u*a[0,1])+v*((1-u)*a[1,0]+u*a[1,1]))

def stats(values):
    if not values:
        return {"matched":0,"median_signed":None,"median_absolute":None,"p95_absolute":None,"rmse":None}
    a=np.asarray(values,dtype=np.float64)
    return dict(matched=int(a.size),median_signed=float(np.median(a)),
                median_absolute=float(np.median(np.abs(a))),
                p95_absolute=float(np.percentile(np.abs(a),95)),
                rmse=float(np.sqrt(np.mean(a*a))))

def srs(epsg):
    r=osr.SpatialReference()
    if r.ImportFromEPSG(epsg)!=0:
        raise ValueError(f"unavailable EPSG:{epsg}")
    r.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return r

def transformations():
    source=srs(7791)
    result={}
    for epsg in CANDIDATES:
        opts=osr.CoordinateTransformationOptions()
        opts.SetBallparkAllowed(False)
        opts.SetAreaOfInterest(9.5,45.5,10.0,45.9)
        try:
            result[epsg]=osr.CreateCoordinateTransformation(source,srs(epsg),opts)
        except RuntimeError:
            result[epsg]=None
    return result

def inspect_points(ds,max_points=100_000):
    points=[]
    layers=[]
    source=srs(7791)
    for i in range(ds.GetLayerCount()):
        layer=ds.GetLayerByIndex(i)
        name=layer.GetName()
        if not spot_layer(name):
            continue
        row=dict(name=name,scanned=0,usable=0,missing_geometry=0,missing_z=0,invalid=0)
        layers.append(row)
        actual=layer.GetSpatialRef()
        if actual is None:
            raise ValueError("spot-height layer has no CRS")
        actual=actual.Clone()
        actual.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        if not actual.IsSame(source):
            raise ValueError("spot-height CRS differs from inspected DBGT CRS")
        for f in layer:
            row["scanned"]+=1
            if sum(r["scanned"] for r in layers)>max_points:
                raise ValueError("spot-height budget exceeded")
            g=f.GetGeometryRef()
            if g is None or g.IsEmpty():
                row["missing_geometry"]+=1
                continue
            if ogr.GT_Flatten(g.GetGeometryType())!=ogr.wkbPoint:
                row["invalid"]+=1
                continue
            if not ogr.GT_HasZ(g.GetGeometryType()):
                row["missing_z"]+=1
                continue
            xyz=tuple(g.GetPoint(0)[:3])
            if len(xyz)!=3 or not all(math.isfinite(v) for v in xyz):
                row["invalid"]+=1
                continue
            points.append(xyz)
            row["usable"]+=1
    return points,layers

def evaluate(points,grid,gt,transforms):
    results=[]
    for epsg,transform in transforms.items():
        residuals=[]
        rejected=0
        if transform is None:
            results.append(dict(candidate_epsg=epsg,operation_available=False,**stats([])))
            continue
        for x,y,z in points:
            try:
                # Supply horizontal coordinates only; do not transform or assume height datum.
                tx,ty,_=transform.TransformPoint(x,y)
                height=sample(grid,gt,tx,ty)
            except (RuntimeError,ValueError,OverflowError):
                height=None
            if height is None:
                rejected+=1
                continue
            residuals.append(z-height)
        results.append(dict(candidate_epsg=epsg,operation_available=True,
                            no_valid_sample_or_transform=rejected,**stats(residuals)))
    return results

def audit(archive,dbgt_receipt,mosaic,mosaic_receipt,max_cells=70_000_000,district=None):
    if digest(archive)!=dbgt_receipt["archive_sha256"] or dbgt_receipt["member_sha256"]!=PIN_DBGT:
        raise ValueError("DBGT source does not match qualified primary member")
    if mosaic_receipt["archive_sha256"]!=PIN_DTM or digest(mosaic)!=mosaic_receipt["mosaic_sha256"] or not mosaic_receipt["roundtrip_all_source_samples_exact"]:
        raise ValueError("mosaic source receipt mismatch")
    raster=gdal.OpenEx(str(mosaic),gdal.OF_RASTER|gdal.OF_READONLY,allowed_drivers=["GTiff"])
    if raster is None or raster.RasterCount!=1 or raster.RasterXSize*raster.RasterYSize>max_cells:
        raise ValueError("invalid or oversized mosaic")
    gt=raster.GetGeoTransform()
    if tuple(gt)!=tuple(mosaic_receipt["geotransform"]) or raster.GetSpatialRef() is not None or (gt[1],gt[2],gt[4],gt[5])!=(1,0,0,-1):
        raise ValueError("unexpected source frame")
    grid=raster.ReadAsArray()
    if grid is None or grid.dtype!=np.float64 or np.isinf(grid).any():
        raise ValueError("invalid mosaic representation")
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"dbgt.gpkg"
        source=extract(archive,dbgt_receipt["member"],path,max_bytes=768*1024*1024)
        if source["sha256"]!=PIN_DBGT or source["archive_sha256"]!=dbgt_receipt["archive_sha256"]:
            raise ValueError("DBGT source changed")
        ds=gdal.OpenEx(str(path),gdal.OF_VECTOR|gdal.OF_READONLY,allowed_drivers=["GPKG"])
        if ds is None:
            raise ValueError("DBGT could not be opened")
        points,layers=inspect_points(ds)
        layer_inventory=[dict(name=ds.GetLayerByIndex(i).GetName(),
            geometry_type=ogr.GeometryTypeToName(ds.GetLayerByIndex(i).GetGeomType()))
            for i in range(ds.GetLayerCount())]
        residual_analysis=inspect_residuals(ds,grid,gt,district=district)
        ds=None
    return dict(dbgt_member_sha256=PIN_DBGT,dtm_archive_sha256=PIN_DTM,
                spot_layers=layers,spot_points=len(points),layer_inventory=layer_inventory,
                candidate_results=evaluate(points,grid,gt,transformations()),
                residual_analysis=residual_analysis,
                residual_definition="DBGT raw Z minus bilinear DTM raw elevation",
                offset_fitted=False,crs_assigned=False,vertical_datum_verified=False,
                geometry_validated=False,world_compiler_admitted=False,
                interpretation="Source dates differ; residuals are diagnostic, not independent accuracy certification.")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=Path);p.add_argument("dbgt_receipt",type=Path)
    p.add_argument("mosaic",type=Path);p.add_argument("mosaic_receipt",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--district",type=Path)
    a=p.parse_args()
    district=pinned_projected_district(json.loads(a.district.read_text())) if a.district else None
    r=audit(a.archive,json.loads(a.dbgt_receipt.read_text()),a.mosaic,json.loads(a.mosaic_receipt.read_text()),district=district)
    a.output.write_text(json.dumps(r,indent=2,sort_keys=True,allow_nan=False)+"\n")
    # Full detail stays in the receipt; compact aggregate in CI log.
    summary={k:v for k,v in r.items() if k not in ("residual_analysis","layer_inventory")}
    summary["residual_analysis"]={k:v for k,v in r["residual_analysis"].items() if k not in ("grid_cells","largest_residuals")}
    print(json.dumps(summary,sort_keys=True,allow_nan=False))
if __name__=="__main__":
    main()
