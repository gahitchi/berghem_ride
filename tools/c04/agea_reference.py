# SPDX-License-Identifier: GPL-3.0-only
"""Acquire a bounded official 2024 orthophoto as a reference, never a game asset.

AGEA metadata agea:OI:ORTOIMMAGINI:m006, published 2026-09-25:
CC BY 4.0, Lombardia 2024 flight, nominal 0.20 m pixels, RDN2008-TM32EN.
No authentication, bulk crawling or private service endpoints. Validate
actual image georeferencing; never assign an assumed coordinate system.
"""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import urllib.parse
import xml.etree.ElementTree as ET
import numpy as np
from osgeo import gdal,osr

SERVICE="https://geoportale.agea.gov.it/image/rest/services/AgEA/Ortofoto_AgEA_2024/ImageServer"
METADATA="https://geodati.gov.it/geoportal-catalog/rest/metadata/item/agea%3AOI%3AORTOIMMAGINI%3Am005%2B-%2B%2B-%2B2026-09-25%2B13%3A30%3A51/html"
ATTRIBUTION="Orthophoto: © AGEA – Agenzia per le Erogazioni in Agricoltura, 2024 flight, CC BY 4.0; cropped reference."
BOUNDS=(551100.,5061500.,551400.,5061770.)
PIXEL=.2
WIDTH,HEIGHT=1500,1350
MAX_BYTES=24*1024*1024

def dump(path,obj):
    with path.open("x",encoding="utf-8") as f:
        json.dump(obj,f,sort_keys=True,indent=2,allow_nan=False);f.write("\n")

def digest(path):
    with path.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def fetch(url,path,limit=MAX_BYTES):
    if path.exists():raise ValueError("refusing overwrite")
    subprocess.run(["curl","--fail","--silent","--show-error","--proto","=https",
                    "--connect-timeout","15","--max-time","120","--max-filesize",str(limit),
                    "--user-agent","BergamoRide-C04-reference/1.0",
                    "--output",str(path),url],check=True)
    if not 0<path.stat().st_size<=limit:raise ValueError("response size budget")

def request_url():
    return SERVICE+"/exportImage?"+urllib.parse.urlencode({
        "bbox":",".join(map(str,BOUNDS)),"bboxSR":"7791","imageSR":"7791",
        "size":f"{WIDTH},{HEIGHT}","format":"tiff","pixelType":"U8",
        "interpolation":"RSP_BilinearInterpolation","f":"image"})

def validate(path):
    # Limit supported formats and dimensions before reading any image array.
    ds=gdal.OpenEx(str(path),gdal.OF_RASTER|gdal.OF_READONLY,allowed_drivers=["GTiff"])
    if ds is None:raise ValueError("not a GeoTIFF")
    if (ds.RasterXSize,ds.RasterYSize)!=(WIDTH,HEIGHT) or ds.RasterCount not in (3,4):
        raise ValueError("unexpected raster dimensions or bands")
    s=ds.GetSpatialRef()
    target=osr.SpatialReference();target.ImportFromEPSG(7791)
    target.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    if s is None:raise ValueError("missing image CRS")
    s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    if not s.IsSame(target):raise ValueError("unexpected image CRS")
    gt=ds.GetGeoTransform()
    expected=(BOUNDS[0],PIXEL,0.,BOUNDS[3],0.,-PIXEL)
    if max(abs(x-y) for x,y in zip(gt,expected))>1e-6:raise ValueError("unexpected geotransform "+str(gt))
    rgb=[];valid=np.ones((HEIGHT,WIDTH),dtype=bool)
    for i,interpretation in enumerate((gdal.GCI_RedBand,gdal.GCI_GreenBand,gdal.GCI_BlueBand),1):
        b=ds.GetRasterBand(i)
        if b.DataType!=gdal.GDT_Byte or b.GetColorInterpretation()!=interpretation:
            raise ValueError("unexpected RGB encoding")
        a=b.ReadAsArray()
        if a is None or a.shape!=(HEIGHT,WIDTH):raise ValueError("image read failed")
        valid &= b.GetMaskBand().ReadAsArray()!=0
        rgb.append(a)
    if ds.RasterCount==4:
        b=ds.GetRasterBand(4)
        if b.GetColorInterpretation()!=gdal.GCI_AlphaBand:raise ValueError("unexpected fourth band")
        valid &= b.ReadAsArray()>0
    a=np.stack(rgb,axis=-1)
    valid &= ~((a==0).all(axis=-1)|(a==255).all(axis=-1))
    fraction=float(valid.mean())
    if fraction<.95 or float(a[valid].std(axis=0).min())<8:raise ValueError("insufficient usable imagery")
    ds=None
    return {"size_px":[WIDTH,HEIGHT],"bounds_epsg7791":BOUNDS,
            "geotransform":gt,"output_pixel_m":PIXEL,"nonblank_valid_fraction":fraction,
            "channel_stddev":list(map(float,a[valid].std(axis=0)))}

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("output",type=Path);a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    r={"scope":"c04_independent_aerial_reference","metadata_url":METADATA,
       "metadata_identifier":"agea:OI:ORTOIMMAGINI:m006","metadata_publication_date":"2026-09-25",
       "source_service":SERVICE,"source_flight_year":2024,"license":"CC-BY-4.0",
       "attribution":ATTRIBUTION,"request_url":request_url(),
       "retrieved_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
       "source_metadata_license_documented":True,"image_acquired":False,
       "independent_control_verified":False,"geographic_accuracy_verified":False,"production_admitted":False}
    try:
        # Keep capability and metadata evidence even if direct export is
        # unsupported. Do not silently use a lower-resolution substitute.
        for url,name in ((SERVICE+"?f=pjson","service.json"),
                         (SERVICE+"/WMTS/1.0.0/WMTSCapabilities.xml","wmts.xml")):
            try:fetch(url,a.output/name,2*1024*1024)
            except (subprocess.CalledProcessError,ValueError) as e:
                r.setdefault("metadata_fetch_errors",[]).append({"name":name,"error":str(e)})
        path=a.output/"ortho-2024.tif"
        fetch(request_url(),path)
        r.update(validate(path))
        r["image_acquired"]=True;r["sha256"]=digest(path);r["bytes"]=path.stat().st_size
    except Exception as e:
        r["error"]=type(e).__name__+": "+str(e)
    finally:
        dump(a.output/"receipt.json",r);print(json.dumps(r,sort_keys=True))
    return 0 if r["image_acquired"] else 1
if __name__=="__main__":raise SystemExit(main())
