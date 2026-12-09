# SPDX-License-Identifier: GPL-3.0-only
"""Inspect source layer schemas without assigning missing reference systems."""
import argparse
import json
import math
from pathlib import Path
import tempfile
from osgeo import gdal, ogr
from geo.archive import digest, extract, inventory

def audit(archive,receipt,max_bytes=768*1024*1024,max_layers=512):
    sha=receipt["archive_sha256"]
    if not receipt["archive_acquired"] or digest(archive)!=sha:
        raise ValueError("unverified archive")
    members=inventory(archive)["members"]
    names=[m["name"] for m in members if m["name"].rsplit("/",1)[-1].casefold()=="dbgt.gpkg"]
    if len(names)!=1:
        raise ValueError("expected exactly one primary GeoPackage")
    with tempfile.TemporaryDirectory() as d:
        path=Path(d)/"dbgt.gpkg"
        source=extract(archive,names[0],path,max_bytes=max_bytes)
        if source["archive_sha256"]!=sha:
            raise ValueError("archive changed")
        ds=gdal.OpenEx(str(path),gdal.OF_VECTOR|gdal.OF_READONLY,allowed_drivers=["GPKG"])
        if ds is None or not 1<=ds.GetLayerCount()<=max_layers:
            raise ValueError("invalid or oversized GeoPackage")
        rows=[]
        for i in range(ds.GetLayerCount()):
            layer=ds.GetLayerByIndex(i)
            definition=layer.GetLayerDefn()
            if definition.GetFieldCount()>512 or definition.GetGeomFieldCount()>16:
                raise ValueError("layer schema budget exceeded")
            fields=[]
            for j in range(definition.GetFieldCount()):
                f=definition.GetFieldDefn(j)
                fields.append({"name":f.GetName(),"type":f.GetTypeName()})
            spatial=layer.GetGeomType()!=ogr.wkbNone
            srs=layer.GetSpatialRef() if spatial else None
            extent=layer.GetExtent(force=0,can_return_null=True) if spatial else None
            if extent is not None and not all(math.isfinite(x) for x in extent):
                raise ValueError("nonfinite extent")
            count=layer.GetFeatureCount(0)
            rows.append(dict(name=layer.GetName(),geometry_type=ogr.GeometryTypeToName(layer.GetGeomType()),
                spatial=spatial,feature_count=count if count>=0 else None,
                has_z=bool(ogr.GT_HasZ(layer.GetGeomType())) if spatial else False,
                extent_minx_maxx_miny_maxy=list(extent) if extent else None,
                crs_name=srs.GetName() if srs else None,
                authority_name=srs.GetAuthorityName(None) if srs else None,
                authority_code=srs.GetAuthorityCode(None) if srs else None,
                crs_wkt=srs.ExportToWkt() if srs else None,
                projected=bool(srs.IsProjected()) if srs else None,
                linear_units=srs.GetLinearUnitsName() if srs and srs.IsProjected() else None,
                fields=fields))
            layer=None
        ds=None
    return dict(archive_sha256=sha,member=names[0],member_sha256=source["sha256"],
                layers=rows,layer_count=len(rows),spatial_layer_count=sum(r["spatial"] for r in rows),
                layer_feature_counts_known=sum(r["feature_count"] is not None for r in rows),
                feature_count_sum=sum(r["feature_count"] or 0 for r in rows),
                crs_authorities=sorted({str(r["authority_name"])+":"+str(r["authority_code"]) for r in rows if r["authority_code"]}),
                source_geometry_inspected=False,schema_inspected=True,
                vertical_datum_verified=False,geometry_validated=False,world_compiler_admitted=False)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("archive",type=Path)
    p.add_argument("receipt",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    r=audit(a.archive,json.loads(a.receipt.read_text()))
    a.output.write_text(json.dumps(r,indent=2,sort_keys=True,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in r.items() if k!="layers"},sort_keys=True,allow_nan=False))
if __name__=="__main__":
    main()
