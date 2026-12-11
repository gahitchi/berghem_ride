# SPDX-License-Identifier: GPL-3.0-only
"""Recover original local DBGT survey controls, levels and footprint evidence.

This is source evidence, not a new fused elevation model. Spot height
attributes and geometry Z remain distinct. Road level codes are preserved,
not inferred from slopes. Source features remain intact in a separate GPKG.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import tempfile
from osgeo import ogr, osr
import numpy as np
import shapely
from shapely.geometry import Point, Polygon, box
from shapely.strtree import STRtree
from geo.archive import extract
from geo.world_collection import DBGT, read_bounded
from geo.world_mesh import decode, sha256, MAX_PAYLOAD
from geo.br01_terrain_residuals import sample
from geo.terrain_mesh import GRID, MOSAIC_SHA
from tools.c04.paved_tin import plane, stats
from tools.c04.transition_probe import load

CORE=(551120.,5061520.,551340.,5061740.)
LAYERS=("PT_QUO","GZ_STR","GZ_VMS","BRK_LN","SCARPT_SCARPT_SUP_L",
        "MU_DIV_MU_DIV_SUP","MU_SOS_MSOS_SUP","EL_DIV","PONTE_PONTE_SEDE",
        "AC_VEI","AC_PED","AC_VEI_AC_VEI_SUP_SR","AC_PED_AC_PED_SUP_SR",
        "EDIFC_CR_EDF_IS","EDIFC_CR_EDF_ME","UN_VOL")
POINTS=("PT_QUO","GZ_STR","GZ_VMS")
MAX_FEATURES=12000
MAX_VERTICES=300000
MAX_REPORT=24*1024*1024

def crs():
    s=osr.SpatialReference()
    if s.ImportFromEPSG(7791)!=0:raise ValueError("CRS unavailable")
    s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return s

def field(layer,name,kind):
    if layer.CreateField(ogr.FieldDefn(name,kind))!=0:raise ValueError("field creation")

def json_write(path,obj):
    data=(json.dumps(obj,indent=2,sort_keys=True,allow_nan=False)+"\n").encode()
    if len(data)>MAX_REPORT:raise ValueError("report budget")
    with path.open("xb") as f:f.write(data)

def coordinates(g):
    if g.GetGeometryCount():
        for i in range(g.GetGeometryCount()):
            yield from coordinates(g.GetGeometryRef(i))
    else:
        for i in range(g.GetPointCount()):
            yield tuple(g.GetPoint(i))

def collect(source,dest):
    ds=ogr.Open(str(source),0)
    if ds is None:raise ValueError("DBGT open failed")
    out=ogr.GetDriverByName("GPKG").CreateDataSource(str(dest))
    if out is None:raise ValueError("output GPKG failed")
    rows={};counts={};total=0;nv=0;omissions=[]
    for name in LAYERS:
        layer=ds.GetLayerByName(name)
        if layer is None or layer.GetSpatialRef() is None:raise ValueError("missing spatial layer "+name)
        s=layer.GetSpatialRef()
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        if not s.IsSame(crs()):raise ValueError("unexpected CRS "+name)
        layer.SetSpatialFilterRect(*CORE)
        dst=out.CreateLayer(name,crs(),layer.GetGeomType())
        if dst is None:raise ValueError("layer creation "+name)
        field(dst,"source_fid",ogr.OFTInteger64)
        field(dst,"source_sha256",ogr.OFTString)
        field(dst,"attributes_json",ogr.OFTString)
        # Expose key raw fields for QGIS filtering, in addition to full JSON.
        keys=[layer.GetLayerDefn().GetFieldDefn(i).GetName() for i in range(layer.GetLayerDefn().GetFieldCount())]
        visible=[k for k in keys if k in ("CLASSID","CLASSREF","SUBREGID","PT_QUO_Q","PT_QUO_SED","PT_QUO_RIL","BRK_LN_TY","UN_VOL_POR") or k.endswith(("_LIV","_SED"))]
        for k in visible:field(dst,k,ogr.OFTString)
        if dst.StartTransaction()!=0:raise ValueError("transaction start")
        records=[]
        for f in layer:
            total+=1
            if total>MAX_FEATURES:raise ValueError("feature budget")
            g=f.GetGeometryRef()
            if g is None or g.IsEmpty():
                omissions.append({"layer":name,"fid":f.GetFID(),"reason":"empty geometry"});continue
            pts=list(coordinates(g));nv+=len(pts)
            if nv>MAX_VERTICES or not all(math.isfinite(x) for pt in pts for x in pt):raise ValueError("coordinate budget")
            raw=bytes(g.ExportToIsoWkb());digest=sha256(raw)
            attrs={k:None if v is None else str(v) for k,v in f.items().items()}
            rec={"fid":f.GetFID(),"source_geometry_sha256":digest,"attributes":attrs,
                 "bounds_east_north":list(g.GetEnvelope()[::2])+list(g.GetEnvelope()[1::2]),
                 "geometry_has_z":bool(ogr.GT_HasZ(g.GetGeometryType()))}
            if name in POINTS:
                if len(pts)!=1 or not rec["geometry_has_z"]:raise ValueError("unexpected point geometry")
                rec["xyz"]=list(pts[0])
            elif name in ("BRK_LN","SCARPT_SCARPT_SUP_L","EL_DIV","MU_DIV_MU_DIV_SUP","MU_SOS_MSOS_SUP"):
                rec["source_xyz_vertices"]=pts
            q=ogr.Feature(dst.GetLayerDefn())
            q.SetField("source_fid",f.GetFID());q.SetField("source_sha256",digest)
            q.SetField("attributes_json",json.dumps(attrs,ensure_ascii=False,sort_keys=True))
            for k in visible:
                if attrs[k] is not None:q.SetField(k,attrs[k])
            if q.SetGeometry(g)!=0 or dst.CreateFeature(q)!=0:raise ValueError("feature write "+name)
            records.append(rec)
        if dst.CommitTransaction()!=0:raise ValueError("transaction commit")
        rows[name]=records;counts[name]=len(records)
        layer.SetSpatialFilter(None)
    dst=None;out=None;ds=None
    return rows,counts,omissions

def point_comparison(rows,q,window):
    e,n,h=q.origin
    xyz=np.asarray([v[:3] for v in q.vertices],dtype=np.float64)
    tris=[t[:3] for t in q.triangles]
    polys=[Polygon(xyz[list(t)][:,[0,2]]) for t in tris]
    tree=STRtree(polys)
    a,col,row,gt=window
    if tuple(gt)!=GRID:raise ValueError("terrain grid mismatch")
    core=box(*CORE)
    groups=defaultdict(list);counts=Counter()
    for name in POINTS:
        for r in rows[name]:
            east,north,z=r["xyz"]
            if not core.covers(Point(east,north)):continue
            attr=r["attributes"];sed=attr.get("PT_QUO_SED") if name=="PT_QUO" else None
            raw=attr.get("PT_QUO_Q") if name=="PT_QUO" else None
            try:declared=float(raw) if raw is not None else None
            except ValueError:declared=None
            if declared is not None and not math.isfinite(declared):declared=None
            dtm=sample((a,col,row),east,north)
            p=Point(east-e,n-north)
            heights=[]
            for j in tree.query(p,predicate="covered_by"):
                pts=xyz[list(tris[int(j)])]
                heights.append(plane((p.x,p.y),[(float(x),float(south),float(y)) for x,y,south in pts])+h)
            paved=None if not heights or max(heights)-min(heights)>.001 else min(heights)
            r.update({"declared_spot_height":declared,
                "attribute_minus_geometry_z":None if declared is None else declared-z,
                "source_dtm_tin_z":None if dtm is None else dtm[0],
                "geometry_z_minus_dtm":None if dtm is None else z-dtm[0],
                "paved_tin_z":paved,"geometry_z_minus_paved":None if paved is None else z-paved,
                "paved_covering_faces":len(heights)})
            key=name+":"+str(sed);groups[key].append(r);counts[key]+=1
    summary={}
    for key,rs in groups.items():
        summary[key]={"count":len(rs)}
        for fld in ("attribute_minus_geometry_z","geometry_z_minus_dtm","geometry_z_minus_paved"):
            vals=[r[fld] for r in rs if r[fld] is not None]
            summary[key][fld]={"signed":stats(vals),"absolute":stats([abs(x) for x in vals])}
    return summary

def level_inventory(rows):
    out={}
    for name in ("AC_VEI","AC_PED"):
        sub=name+"_"+name+"_SUP_SR"
        byref=defaultdict(list)
        for r in rows[sub]:
            ref=r["attributes"].get("CLASSREF")
            if ref:byref[ref].append(r)
        records=[];hist=Counter()
        for r in rows[name]:
            key=r["attributes"].get("CLASSID")
            matches=byref.get(key,[]) if key else []
            codes=sorted({str(s["attributes"].get(name+"_LIV")) for s in matches})
            for code in codes:hist[code]+=1
            records.append({"fid":r["fid"],"class_id":key,"matching_subregion_fids":[s["fid"] for s in matches],
                            "raw_level_codes":codes,"match_count":len(matches)})
        out[name]={"records":records,"raw_level_code_feature_counts":dict(hist),
                   "unmatched_main_features":sum(not r["match_count"] for r in records),
                   "multiple_subregions":sum(r["match_count"]>1 for r in records),
                   "method":"exact CLASSID/CLASSREF only; no spatial or semantic admission"}
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive",type=Path);p.add_argument("paved",type=Path)
    p.add_argument("controls",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    q,m,c,window=load(a.paved,a.controls)
    a.output.mkdir(parents=True,exist_ok=False)
    with tempfile.TemporaryDirectory(dir=a.output) as tmp:
        source=Path(tmp)/"dbgt.gpkg"
        receipt=extract(a.archive,"dbgt.gpkg",source,max_bytes=768*1024*1024)
        if receipt["sha256"]!=DBGT:raise ValueError("pinned member mismatch")
        gpkg=a.output/"survey-evidence.gpkg"
        rows,counts,omissions=collect(source,gpkg)
    summary=point_comparison(rows,q,window)
    with gpkg.open("rb") as f:gpkg_sha=hashlib.file_digest(f,"sha256").hexdigest()
    report={"scope":"c04_survey_elevation_and_level_evidence",
            "source_member_sha256":DBGT,"source_archive_sha256":receipt["archive_sha256"],
            "paved_payload_sha256":m["payload_sha256"],"dtm_window_sha256":c["dtm_window_sha256"],
            "source_mosaic_sha256":MOSAIC_SHA,"gpkg_sha256":gpkg_sha,
            "bounds_epsg7791":CORE,"layer_counts":counts,"omissions":omissions,
            "point_residuals_by_raw_seat_code":summary,"road_level_source_links":level_inventory(rows),
            "source_features":rows,"vertical_datum_verified":False,"level_semantics_admitted":False,
            "source_heights_modified":False,"production_admitted":False}
    json_write(a.output/"survey-evidence.json",report)
    print(json.dumps({k:v for k,v in report.items() if k not in ("source_features","road_level_source_links")},sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
