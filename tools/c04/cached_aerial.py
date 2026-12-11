# SPDX-License-Identifier: GPL-3.0-only
"""Read only local published imagery tiles or a bounded cloud-native subset.

Direct AGEA exportImage returned a monochrome checkerboard. Neither
alternative claims original 20 cm detail; both use the published z18 grid.
Store receipts and actual source pixels, then warp to a metric reference
grid. No game assets or auto-registration.
"""
import argparse
import datetime
import hashlib
import json
import math
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np
from osgeo import gdal,osr
from tools.c04.agea_reference import SERVICE,BOUNDS,fetch,digest

SCALE=.5971642835598167
ORIGIN=(-20037508.342787,20037508.342787)
SIZE=256
SOURCE="https://source.coop/mindearth/italy-aerial"
MAX_PIXELS=2048*2048
NS={"w":"http://www.opengis.net/wmts/1.0","o":"http://www.opengis.net/ows/1.1"}
ATTR="Contains orthophotos © AGEA – Agenzia per le Erogazioni in Agricoltura, voli 2022–2024, CC BY 4.0, modified by MindEarth."
TEMPLATE=SERVICE+"/WMTS/tile/1.0.0/AgEA_Ortofoto_AgEA_2024/{Style}/{TileMatrixSet}/{TileMatrix}/{TileRow}/{TileCol}"

def srs(epsg):
    s=osr.SpatialReference()
    if s.ImportFromEPSG(epsg)!=0:raise ValueError("CRS")
    s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return s

def mercator_bounds():
    op=osr.CoordinateTransformation(srs(7791),srs(3857))
    e,n,E,N=BOUNDS
    p=[op.TransformPoint(x,y) for x in (e,E) for y in (n,N)]
    return min(v[0] for v in p)-2,min(v[1] for v in p)-2,max(v[0] for v in p)+2,max(v[1] for v in p)+2

def quality(a,valid):
    if a.ndim!=3 or a.shape[0]!=3 or a.dtype!=np.uint8 or a.shape[1:]!=valid.shape or valid.size>MAX_PIXELS:
        raise ValueError("unexpected image array")
    good=valid & ~((a==0).all(axis=0)|(a==255).all(axis=0))
    frac=float(good.mean())
    if frac<.95:raise ValueError(f"blank or missing pixels: {1-frac:.3%}")
    # Prevent accepting a monochrome service placeholder with perfect CRS.
    chroma=np.max(a,axis=0).astype(np.int16)-np.min(a,axis=0)
    colorful=float((chroma[good]>=8).mean())
    if colorful<.15 or min(float(c[good].std()) for c in a)<8:
        raise ValueError("monochrome, low-detail or placeholder raster")
    return {"nonblank_fraction":frac,"chromatic_fraction":colorful}

def wmts(output):
    cap=output/"wmts.xml";fetch(SERVICE+"/WMTS/1.0.0/WMTSCapabilities.xml",cap,2*1024*1024)
    raw=cap.read_bytes()
    if b"<!DOCTYPE" in raw.upper() or b"<!ENTITY" in raw.upper():raise ValueError("XML declarations")
    root=ET.fromstring(raw)
    layer=next(l for l in root.findall(".//w:Layer",NS) if l.findtext("o:Identifier",namespaces=NS)=="AgEA_Ortofoto_AgEA_2024")
    if not any(x.get("template")==TEMPLATE for x in layer.findall("w:ResourceURL",NS)):
        raise ValueError("tile template changed")
    m=next(x for x in root.findall(".//w:Contents/w:TileMatrixSet",NS) if x.findtext("o:Identifier",namespaces=NS)=="default028mm")
    t=next(x for x in m.findall("w:TileMatrix",NS) if x.findtext("o:Identifier",namespaces=NS)=="18")
    res=float(t.findtext("w:ScaleDenominator",namespaces=NS))*.00028
    left,top=map(float,t.findtext("w:TopLeftCorner",namespaces=NS).split())
    if abs(res-SCALE)>1e-8 or max(abs(left-ORIGIN[0]),abs(top-ORIGIN[1]))>1e-5 or any(int(t.findtext("w:"+k,namespaces=NS))!=SIZE for k in ("TileWidth","TileHeight")):
        raise ValueError("unexpected WMTS grid")
    x0,y0,x1,y1=mercator_bounds();step=SIZE*res
    c0,c1=math.floor((x0-left)/step),math.floor((x1-left)/step)
    r0,r1=math.floor((top-y1)/step),math.floor((top-y0)/step)
    if not (0<=c0<=c1<int(t.findtext("w:MatrixWidth",namespaces=NS)) and 0<=r0<=r1<int(t.findtext("w:MatrixHeight",namespaces=NS))) or (c1-c0+1)*(r1-r0+1)>25:
        raise ValueError("tile budget")
    a=np.zeros((3,(r1-r0+1)*SIZE,(c1-c0+1)*SIZE),dtype=np.uint8)
    mask=np.zeros(a.shape[1:],dtype=bool);records=[]
    for r in range(r0,r1+1):
        for c in range(c0,c1+1):
            url=TEMPLATE.format(Style="default",TileMatrixSet="default028mm",TileMatrix=18,TileRow=r,TileCol=c)
            p=output/f"tile-{r}-{c}.img";fetch(url,p,1024*1024)
            ds=gdal.OpenEx(str(p),gdal.OF_RASTER|gdal.OF_READONLY,allowed_drivers=["JPEG","PNG"])
            if ds is None or (ds.RasterXSize,ds.RasterYSize)!=(SIZE,SIZE) or ds.RasterCount not in (3,4):
                raise ValueError("unexpected tile image")
            rgb=ds.ReadAsArray()
            if rgb.dtype!=np.uint8:raise ValueError("tile encoding")
            sl=(slice((r-r0)*SIZE,(r-r0+1)*SIZE),slice((c-c0)*SIZE,(c-c0+1)*SIZE))
            a[:,sl[0],sl[1]]=rgb[:3]
            mask[sl]=(rgb[3]>0) if ds.RasterCount==4 else ds.GetRasterBand(1).GetMaskBand().ReadAsArray()>0
            records.append({"url":url,"sha256":digest(p),"bytes":p.stat().st_size})
            ds=None
    return a,mask,(left+c0*step,res,0.,top-r0*step,0.,-res),{"source_tiles":records,"capabilities_sha256":digest(cap),"flight_year_claim":2024}

def mindearth(output):
    import zarr
    from zarr.storage import ObjectStore
    from obstore.store import S3Store
    store=ObjectStore(S3Store("mindearth",prefix="italy-aerial/italy-aerial.zarr",endpoint="https://data.source.coop",region="eu-central-1",skip_signature=True,virtual_hosted_style_request=False),read_only=True)
    root=zarr.open_group(store=store,mode="r")
    g=root["0"];a=g["rgba"]
    if tuple(a.shape)!=(4,2899968,2244608) or np.dtype(a.dtype)!=np.uint8:
        raise ValueError("published array shape or dtype changed")
    attrs=dict(g.attrs);rootattrs=dict(root.attrs)
    transform=attrs.get("transform",rootattrs.get("transform"))
    if not isinstance(transform,(list,tuple)) or len(transform)!=6:raise ValueError("missing documented source affine")
    res,b,left,d,neg,top=map(float,transform)
    if abs(res-SCALE)>1e-5 or b!=0 or d!=0 or abs(neg+res)>1e-8:
        raise ValueError("unexpected published affine")
    x0,y0,x1,y1=mercator_bounds()
    c0,c1=math.floor((x0-left)/res),math.ceil((x1-left)/res)
    r0,r1=math.floor((top-y1)/res),math.ceil((top-y0)/res)
    if not (0<=c0<c1<=a.shape[2] and 0<=r0<r1<=a.shape[1]) or (c1-c0)*(r1-r0)>MAX_PIXELS:
        raise ValueError("bounded subset outside published array")
    x=g["x"];y=g["y"]
    if tuple(x.shape)!=(a.shape[2],) or tuple(y.shape)!=(a.shape[1],):raise ValueError("coordinate array shape")
    for i in (c0,c1-1):
        if abs(float(x[i])-(left+(i+.5)*res))>1e-4:raise ValueError("X coordinate mismatch")
    for i in (r0,r1-1):
        if abs(float(y[i])-(top-(i+.5)*res))>1e-4:raise ValueError("Y coordinate mismatch")
    data=np.asarray(a[:,r0:r1,c0:c1])
    if data.shape!=(4,r1-r0,c1-c0):raise ValueError("unexpected window shape")
    # Keep the exact source crop as well as derived display reference.
    np.save(output/"source-rgba.npy",data,allow_pickle=False)
    return data[:3],data[3]>0,(left+c0*res,res,0.,top-r0*res,0.,-res),{
        "source_subset_sha256":digest(output/"source-rgba.npy"),"array_slice":[r0,r1,c0,c1],
        "source_dataset":SOURCE,"source_flight_years":[2022,2023,2024],"exact_local_flight_year_verified":False,
        "zarr_version":zarr.__version__,"source_group_attributes":attrs,"root_attributes":rootattrs}

def export(output,a,mask,gt):
    if a.shape[1]*a.shape[2]>MAX_PIXELS:raise ValueError("image budget")
    # Keep the published pixel grid before resampling. Use alpha to retain
    # coverage; no assumption that a nonzero tile is legitimate imagery.
    mem=gdal.GetDriverByName("MEM").Create("",a.shape[2],a.shape[1],4,gdal.GDT_Byte)
    mem.SetGeoTransform(gt);mem.SetSpatialRef(srs(3857))
    for i,v in enumerate((*a,mask.astype(np.uint8)*255),1):
        band=mem.GetRasterBand(i);band.WriteArray(v)
        band.SetColorInterpretation((gdal.GCI_RedBand,gdal.GCI_GreenBand,gdal.GCI_BlueBand,gdal.GCI_AlphaBand)[i-1])
    p=output/"reference.tif"
    ds=gdal.Warp(str(p),mem,format="GTiff",dstSRS=srs(7791),outputBounds=BOUNDS,
                 xRes=.5,yRes=.5,resampleAlg="bilinear",srcAlpha=True,dstAlpha=True,
                 creationOptions=["COMPRESS=DEFLATE","TILED=YES"])
    if ds is None or (ds.RasterXSize,ds.RasterYSize,ds.RasterCount)!=(600,540,4):raise ValueError("warped image layout")
    actual=ds.ReadAsArray()
    if max(abs(x-y) for x,y in zip(ds.GetGeoTransform(),(BOUNDS[0],.5,0.,BOUNDS[3],0.,-.5)))>1e-6 or not ds.GetSpatialRef().IsSame(srs(7791)):
        raise ValueError("warped georeferencing")
    result=quality(actual[:3],actual[3]>0)
    ds=None
    result.update({"reference_sha256":digest(p),"reference_pixel_m":.5,"reference_bounds_epsg7791":BOUNDS,
                   "source_grid_m_webmercator":gt[1],"source_geotransform_epsg3857":gt})
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("provider",choices=("wmts","mindearth"));p.add_argument("output",type=Path);args=p.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    r={"scope":"c04_cached_aerial_reference","provider":args.provider,"retrieved_at_utc":datetime.datetime.now(datetime.timezone.utc).isoformat(),
       "license":"CC-BY-4.0","attribution":ATTR if args.provider=="mindearth" else "© AGEA, 2024 flight, CC BY 4.0; cropped and reprojected.",
       "image_acquired":False,"visual_registration_verified":False,"production_admitted":False}
    try:
        a,mask,gt,meta=(wmts if args.provider=="wmts" else mindearth)(args.output)
        r.update(meta);r.update(export(args.output,a,mask,gt));r["image_acquired"]=True
    except Exception as e:r["error"]=type(e).__name__+": "+str(e)
    finally:
        with (args.output/"receipt.json").open("x") as f:json.dump(r,f,indent=2,sort_keys=True,allow_nan=False)
        print(json.dumps({k:v for k,v in r.items() if k not in ("source_group_attributes","root_attributes","source_tiles")},sort_keys=True))
    return 0 if r["image_acquired"] else 1
if __name__=="__main__":raise SystemExit(main())
