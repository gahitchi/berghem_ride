# SPDX-License-Identifier: GPL-3.0-only
"""C02 bounded native-grid terrain compiler for the qualified Bergamo mosaic.

Source frame and vertical reference remain unresolved; all output is diagnostic.
The raster's nominal unit spacing is preserved without assigning a CRS.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import tempfile
import numpy as np
from osgeo import gdal
from geo.archive import digest
from geo.world_mesh import Mesh,encode,decode,sha256,UNKNOWN_MATERIAL

ARCHIVE_SHA="6ff0d37eb80582a32f3fe0b51ec404f114cdcd76e6d94a5b2868332a0b72f291"
MOSAIC_SHA="77c910b8f3596eeb6dfc0a923eff0e2d4b14274ed6a3f3b1b111de799a373e6b"
GRID=(548187.5,1.,0.,5064444.5,0.,-1.)
SHAPE=(7388,8476)
TILE=128

def validate_receipt(receipt):
    if (receipt.get("archive_sha256")!=ARCHIVE_SHA or receipt.get("mosaic_sha256")!=MOSAIC_SHA or
        tuple(receipt.get("geotransform",()))!=GRID or (receipt.get("width"),receipt.get("height"))!=SHAPE or
        receipt.get("roundtrip_all_source_samples_exact") is not True or receipt.get("resampling") is not False or
        receipt.get("crs_assigned") is not False or receipt.get("world_compiler_admitted") is not False or
        receipt.get("sample_reference")!="pixel_center"):
        raise ValueError("not the previously qualified diagnostic mosaic receipt")

def sample_key(col,row,width):
    return row*width+col

def sample_xy(gt,col,row):
    return gt[0]+(col+.5)*gt[1],gt[3]+(row+.5)*gt[5]

def edge_digest(a,valid,x,y,width,edge):
    h,w=a.shape
    ranges={"north":((0,i) for i in range(w)),"south":((h-1,i) for i in range(w)),
            "west":((i,0) for i in range(h)),"east":((i,w-1) for i in range(h))}
    out=hashlib.sha256()
    for r,c in ranges[edge]:
        good=bool(valid[r,c])
        out.update(struct.pack("<IBd",sample_key(x+c,y+r,width),int(good),float(a[r,c]) if good else 0.))
    return out.hexdigest()

def compile_window(a,valid,x,y,gt,width,height):
    if a.ndim!=2 or valid.shape!=a.shape:
        raise ValueError("invalid window arrays")
    h,w=a.shape
    if not (2<=w<=TILE+1 and 2<=h<=TILE+1 and x>=0 and y>=0 and x+w<=width and y+h<=height):
        raise ValueError("window outside bounded grid")
    if tuple(gt[1:3])!=(1,0) or tuple(gt[4:])!=(0,-1):
        raise ValueError("unsupported source grid")
    if np.isinf(a).any() or np.any(valid & ~np.isfinite(a)):
        raise ValueError("invalid source elevation")
    east,north=sample_xy(gt,x,y)
    # Fixed height origin preserves identical float Y for adjacent terrain tiles.
    origin=(east,north,0.)
    vertices=[];triangles=[];lookup={};holes=[]
    for r in range(h-1):
        for c in range(w-1):
            cell=sample_key(x+c,y+r,width)
            if not bool(valid[r:r+2,c:c+2].all()):
                holes.append(cell)
                continue
            indices=[]
            for rr,cc in ((r,c),(r,c+1),(r+1,c),(r+1,c+1)):
                key=sample_key(x+cc,y+rr,width)
                if key not in lookup:
                    sx,sy=sample_xy(gt,x+cc,y+rr)
                    lookup[key]=len(vertices)
                    vertices.append((sx-east,float(a[rr,cc]),north-sy,key))
                indices.append(lookup[key])
            nw,ne,sw,se=indices
            # Fixed NE-SW diagonal; both triangles face local +Y.
            triangles.extend(((nw,sw,ne,UNKNOWN_MATERIAL,cell),(ne,sw,se,UNKNOWN_MATERIAL,cell)))
    mesh=Mesh(origin,tuple(vertices),tuple(triangles))
    payload=encode(mesh)
    decoded=decode(payload)
    max_error=max((abs(v[1]-q[1]) for v,q in zip(vertices,decoded.vertices)),default=0.)
    total=(w-1)*(h-1)
    if len(triangles)//2+len(holes)!=total:
        raise ValueError("cell accounting failed")
    return payload,dict(
        source_sample_window=[x,y,w,h],cell_window=[x,y,w-1,h-1],
        vertex_count=len(vertices),triangle_count=len(triangles),owned_cells=total,
        meshed_cells=len(triangles)//2,unavailable_cells=len(holes),
        unavailable_cell_keys=holes,valid_samples=int(valid.sum()),
        edge_sample_sha256={k:edge_digest(a,valid,x,y,width,k) for k in ("north","south","west","east")},
        origin_east_north_height=list(origin),
        max_height_float_error_source_units=max_error,
        payload_sha256=sha256(payload),payload_bytes=len(payload),
        sample_reference="pixel_center",diagonal="NE_SW",upward_winding=True,
        global_vertex_key="row*source_width+column",triangle_source_key="NW_cell_sample_key",
        no_extrapolation=True,resampling=False,production_admitted=False)

def read_tile(mosaic,receipt,tile_x,tile_y):
    validate_receipt(receipt)
    if type(tile_x) is not int or type(tile_y) is not int or min(tile_x,tile_y)<0:
        raise ValueError("invalid tile address")
    x,y=tile_x*TILE,tile_y*TILE
    width,height=SHAPE
    w,h=min(TILE+1,width-x),min(TILE+1,height-y)
    if min(w,h)<2:raise ValueError("tile owns no source cells")
    if digest(mosaic)!=MOSAIC_SHA:raise ValueError("mosaic checksum mismatch")
    ds=gdal.OpenEx(str(mosaic),gdal.OF_RASTER|gdal.OF_READONLY,allowed_drivers=["GTiff"])
    if ds is None or ds.RasterCount!=1 or (ds.RasterXSize,ds.RasterYSize)!=SHAPE or tuple(ds.GetGeoTransform())!=GRID:
        raise ValueError("mosaic layout mismatch")
    if ds.GetSpatialRef() is not None or ds.GetMetadataItem("SOURCE_SHA256")!=ARCHIVE_SHA:
        raise ValueError("unexpected source frame or identity")
    b=ds.GetRasterBand(1)
    nodata=b.GetNoDataValue()
    if b.DataType!=gdal.GDT_Float64 or nodata is None or not math.isnan(nodata) or b.GetScale() not in (None,1.) or b.GetOffset() not in (None,0.):
        raise ValueError("mosaic sample encoding mismatch")
    a=b.ReadAsArray(x,y,w,h)
    mask=b.GetMaskBand().ReadAsArray(x,y,w,h)
    if a is None or mask is None or a.shape!=(h,w) or mask.shape!=(h,w):
        raise ValueError("incomplete bounded window")
    valid=mask!=0
    if not np.array_equal(valid,np.isfinite(a)):
        raise ValueError("mosaic validity mask mismatch")
    payload,report=compile_window(a,valid,x,y,GRID,width,height)
    report.update(schema_version=1,tile_id=f"dtm-{tile_x}-{tile_y}",tile_grid=[tile_x,tile_y],
        source_archive_sha256=ARCHIVE_SHA,source_mosaic_sha256=MOSAIC_SHA,
        source_size=[width,height],source_geotransform=list(GRID),
        source_frame="unresolved_DTM_native_grid",vertical_datum="unresolved",
        source_units="nominal_source_units_not_independently_certified",
        coordinate_axes="X east, Y up, Z south",horizontal_transform="none",
        vertical_transform="none",material_table={"0":"unknown_unqualified"},
        source_identity_verified=True,geographic_accuracy_verified=False,
        release_rights_reviewed=False,world_compiler_admitted=False,
        diagnostic_geometry=True,production_admitted=False)
    return payload,report

def publish(output,payload,report):
    output=Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    # Exclusively reserve destination; manifest published last as completion marker.
    output.mkdir()
    try:
        for name,data in (("mesh.brmesh",payload),("manifest.json",(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n").encode())):
            with tempfile.NamedTemporaryFile(dir=output,delete=False) as f:
                tmp=Path(f.name)
                try:
                    f.write(data);f.flush();os.fsync(f.fileno())
                    os.link(tmp,output/name)
                finally:tmp.unlink(missing_ok=True)
    except BaseException:
        for name in ("mesh.brmesh","manifest.json"):(output/name).unlink(missing_ok=True)
        output.rmdir()
        raise

def main():
    p=argparse.ArgumentParser()
    p.add_argument("mosaic",type=Path);p.add_argument("receipt",type=Path)
    p.add_argument("--tile-x",type=int,required=True);p.add_argument("--tile-y",type=int,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    payload,report=read_tile(a.mosaic,json.loads(a.receipt.read_text()),a.tile_x,a.tile_y)
    publish(a.output,payload,report)
    print(json.dumps({k:v for k,v in report.items() if k!="unavailable_cell_keys"},sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
