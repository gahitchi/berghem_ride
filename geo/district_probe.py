# SPDX-License-Identifier: GPL-3.0-only
"""Inspect official district geometry for scope planning; no production admission."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlencode
from osgeo import ogr,osr
from geo.source_probe import fetch
from geo.residuals import ANCHOR_LON_LAT

LAYER="https://territorio.comune.bergamo.it/arcgis/rest/services/AtlanteBG/AAA_ConfineQuartieri2018/MapServer/0"
QUERY=LAYER+"/query?"+urlencode({"where":"1=1","outFields":"OBJECTID,A_SCOM_NOM,A_SCOM_FNT,CODICE_BG","returnGeometry":"true","outSR":"4326","f":"geojson"})

def normalize_name(value):
    if not isinstance(value,str):
        return ""
    text=unicodedata.normalize("NFKD",value.casefold())
    text="".join(c for c in text if not unicodedata.combining(c))
    return " ".join(re.sub(r"[^a-z0-9]+"," ",text).split())

def srs(epsg):
    obj=osr.SpatialReference()
    if obj.ImportFromEPSG(epsg)!=0:
        raise ValueError("unavailable CRS")
    obj.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return obj

def audit(data):
    if data.get("type")!="FeatureCollection" or data.get("error") or data.get("exceededTransferLimit"):
        raise ValueError("invalid or truncated district response")
    features=data.get("features")
    if not isinstance(features,list) or not 1<=len(features)<1000:
        raise ValueError("district feature count out of bounds")
    if data.get("crs") is not None:
        name=data["crs"].get("properties",{}).get("name","")
        if name not in ("urn:ogc:def:crs:OGC:1.3:CRS84","EPSG:4326","urn:ogc:def:crs:EPSG::4326","urn:ogc:def:crs:EPSG:6.6:4326"):
            raise ValueError("unexpected GeoJSON CRS")
    names=[];matches=[]
    for f in features:
        props=f.get("properties") or {}
        name=props.get("A_SCOM_NOM")
        if not isinstance(name,str) or not name.strip():
            raise ValueError("unnamed district")
        names.append(name)
        if normalize_name(name)=="citta alta":
            matches.append(f)
    if len(matches)!=1:
        raise ValueError("expected exactly one named Citta Alta district")
    feature=matches[0]
    raw=feature.get("geometry")
    if not isinstance(raw,dict) or raw.get("type") not in ("Polygon","MultiPolygon"):
        raise ValueError("district geometry must be polygonal")
    geom=ogr.CreateGeometryFromJson(json.dumps(raw))
    if geom is None or geom.IsEmpty() or not geom.IsValid():
        raise ValueError("invalid district geometry")
    xmin,xmax,ymin,ymax=geom.GetEnvelope()
    if not all(math.isfinite(x) for x in (xmin,xmax,ymin,ymax)) or not (9.5<xmin<xmax<10 and 45.5<ymin<ymax<45.9):
        raise ValueError("district geometry outside Bergamo")
    anchor=ogr.Geometry(ogr.wkbPoint);anchor.AddPoint_2D(*ANCHOR_LON_LAT)
    if not geom.Intersects(anchor):
        raise ValueError("district does not contain Piazza Vecchia anchor")
    src=srs(4326);dst=srs(32632)
    opts=osr.CoordinateTransformationOptions()
    opts.SetBallparkAllowed(False)
    tr=osr.CreateCoordinateTransformation(src,dst,opts)
    projected=geom.Clone()
    if tr is None or projected.Transform(tr)!=0 or not projected.IsValid():
        raise ValueError("district projection failed")
    area=projected.GetArea()
    if not math.isfinite(area) or not 0<area<20_000_000:
        raise ValueError("invalid projected area")
    props=feature["properties"]
    return dict(feature_count=len(features),district_names=sorted(set(names)),
        selected_name=props["A_SCOM_NOM"],district_code=props.get("CODICE_BG"),
        objectid=props.get("OBJECTID"),source_attribute=props.get("A_SCOM_FNT"),
        boundary_lon_lat=[xmin,ymin,xmax,ymax],projected_crs="EPSG:32632",
        projected_area_m2=area,projected_bounds=list(projected.GetEnvelope()),
        geometry_wkb_sha256=hashlib.sha256(bytes(geom.ExportToWkb())).hexdigest(),
        piazza_vecchia_inside=True,geometry_validated=True,
        administrative_boundary_only=True,game_scope_approved=False,
        redistribution_rights_verified=False,world_compiler_admitted=False)

def pinned_projected_district(data):
    receipt=audit(data)
    if receipt["district_code"]!=109 or receipt["geometry_wkb_sha256"]!="3bfd1d75ae3195667b44728eaad537969a819fb5bfd731a30f6c5ac27ab8cc83":
        raise ValueError("district differs from verified boundary")
    f=next(f for f in data["features"] if normalize_name(f["properties"]["A_SCOM_NOM"])=="citta alta")
    geom=ogr.CreateGeometryFromJson(json.dumps(f["geometry"]))
    src=srs(4326);dst=srs(7791)
    opts=osr.CoordinateTransformationOptions()
    opts.SetBallparkAllowed(False)
    opts.SetAreaOfInterest(9.5,45.5,10.0,45.9)
    tr=osr.CreateCoordinateTransformation(src,dst,opts)
    if tr is None or geom.Transform(tr)!=0 or not geom.IsValid():
        raise ValueError("district DBGT projection failed")
    return geom

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    receipt={"query":QUERY,"source_layer":LAYER,"boundary_inspected":False}
    try:
        raw=a.output/"districts.geojson"
        fetch(QUERY,raw,16*1024*1024,60)
        content=raw.read_bytes()
        data=json.loads(content)
        receipt["response_sha256"]=hashlib.sha256(content).hexdigest()
        receipt["response_bytes"]=len(content)
        if isinstance(data.get("features"),list):
            receipt["observed_district_names"]=[f.get("properties",{}).get("A_SCOM_NOM") for f in data["features"][:1000]]
        receipt.update(audit(data))
        receipt["boundary_inspected"]=True
    except Exception as exc:
        receipt["error"]=f"{type(exc).__name__}: {exc}"
    finally:
        (a.output/"receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2,allow_nan=False)+"\n")
        print(json.dumps(receipt,sort_keys=True,allow_nan=False))
    return 0 if receipt["boundary_inspected"] else 1
if __name__=="__main__":
    raise SystemExit(main())
