# SPDX-License-Identifier: GPL-3.0-only
"""Collect source-located trees and furniture; no inferred point spacing."""
import argparse
import json
import math
from pathlib import Path
import tempfile
import shapely
from shapely.geometry import Point
from geo.br01_pedestrian_overlay import road_identity,footprint
from geo.world_collection import DBGT

LAYERS={"ALBERO":"tree","MN_ARR":"furniture","PALO":"pole"}
MAX_POINTS=4096
MAX_SCAN=20000
MAX_FILE=4*1024*1024

def object_kind(layer,attrs):
    if layer=="ALBERO":return "tree"
    # The pinned survey's PALO class carries installation type and maximum
    # elevation, but historical code mapping/base-height semantics have not
    # been independently checked. Retain the source point, never infer a lamp.
    if layer=="PALO":return "pole_unknown"
    if layer!="MN_ARR":raise ValueError("unsupported object layer")
    # Both historical and newer encodings are candidates; require the
    # description to independently agree if present. No fuzzy matching.
    fields={k.upper():v.strip().casefold() for k,v in attrs.items()}
    mapping={"0201":"bench","010201":"bench","0202":"lamp","010202":"lamp"}
    kind=mapping.get(fields.get("MN_ARR_TY",""),"unknown")
    desc=fields.get("MN_ARR_TY_D","")
    accepted={"bench":{"panchina","categoria arredo urbano - panchina"},
              "lamp":{"lampione","categoria arredo urbano - lampione"}}
    if desc and desc not in accepted.get(kind,set()):return "unknown"
    return kind

def source_local(xyz,origin):
    if len(xyz)!=3 or not all(math.isfinite(v) for v in xyz) or xyz[2]==0:
        raise ValueError("missing or nonfinite surveyed elevation")
    p=[xyz[0]-origin[0],xyz[2]-origin[2],origin[1]-xyz[1]]
    if any(abs(v)>10000 for v in p):raise ValueError("object extent budget")
    return p

def build(road,archive,radius=60.):
    from osgeo import gdal,ogr
    from geo.archive import extract
    from geo.br01_corridor import get_layer
    from geo.road_mesh import dependency_check
    dependencies=dependency_check()
    if not math.isfinite(radius) or not 5<=radius<=150:
        raise ValueError("invalid point selection radius")
    m,mesh=road_identity(road)
    surface=footprint(mesh)
    from geo.zone_scenery import selection
    area,selection_info=selection(surface,radius,m,mesh.origin)
    if area.area>2_000_000:raise ValueError("point selection extent")
    e,n,_=mesh.origin
    xmin,zmin,xmax,zmax=area.bounds
    path=road/"roadside.json"
    if path.exists():raise ValueError("roadside inventory already exists")
    rows=[];rejected=[];missing=[];scanned=0;seen=set();layer_counts={}
    with tempfile.TemporaryDirectory(dir=road) as tmp:
        gpkg=Path(tmp)/"dbgt.gpkg"
        source=extract(archive,"dbgt.gpkg",gpkg,max_bytes=768*1024*1024)
        if source["sha256"]!=DBGT:raise ValueError("pinned DBGT member changed")
        ds=gdal.OpenEx(str(gpkg),gdal.OF_VECTOR|gdal.OF_READONLY,allowed_drivers=["GPKG"])
        if ds is None:raise ValueError("DBGT unavailable")
        for name in LAYERS:
            if ds.GetLayerByName(name) is None:
                missing.append(name)
                continue
            layer=get_layer(ds,name)
            layer_counts[name]=0
            layer.SetSpatialFilterRect(e+xmin,n-zmax,e+xmax,n-zmin)
            for f in layer:
                scanned+=1
                if scanned>MAX_SCAN:raise ValueError("roadside scan budget")
                fid=f.GetFID()
                if fid<0 or (name,fid) in seen:raise ValueError("duplicate or invalid point identity")
                seen.add((name,fid))
                try:
                    g=f.GetGeometryRef()
                    if g is None or g.IsEmpty() or ogr.GT_Flatten(g.GetGeometryType())!=ogr.wkbPoint:
                        raise ValueError("not a single source point")
                    xyz=list(g.GetPoint(0)[:3])
                    if not all(math.isfinite(v) for v in xyz[:2]):raise ValueError("nonfinite XY")
                    p2=Point(xyz[0]-e,n-xyz[1])
                    if not area.covers(p2):continue
                    if not ogr.GT_HasZ(g.GetGeometryType()):raise ValueError("source point lacks Z")
                    p=source_local(xyz,mesh.origin)
                    attrs={}
                    for i in range(f.GetFieldCount()):
                        k=f.GetDefnRef().GetFieldDefn(i).GetName()
                        if k.upper().startswith(name+"_"):
                            v=str(f.GetField(i))
                            if len(v)>512:raise ValueError("attribute budget")
                            attrs[k]=v
                    kind=object_kind(name,attrs)
                    # A survey point is not a full footprint. Avoid putting a
                    # proxy in the road even when the point is just outside.
                    clearance=.30 if kind=="tree" else .18
                    near_road=surface.distance(p2)<=clearance
                    rows.append({"layer":name,"feature_id":fid,"source_xyz":xyz,"local_xyz":p,
                                 "source_attributes":attrs,"kind_candidate":kind,
                                 "road_clearance_conflict":near_road,
                                 "proxy_allowed":not near_road and kind in ("tree","lamp")})
                    layer_counts[name]+=1
                    if len(rows)>MAX_POINTS:raise RuntimeError("point count budget")
                except ValueError as exc:
                    rejected.append({"layer":name,"feature_id":fid,"reason":str(exc)[:240]})
            layer.SetSpatialFilter(None)
        ds=None
    rows.sort(key=lambda r:(r["layer"],r["feature_id"]))
    # Multiple records at the same XY are retained but no proxy is selected.
    by_xy={}
    for row in rows:
        key=tuple(row["local_xyz"][i] for i in (0,2))
        by_xy.setdefault(key,[]).append(row)
    for group in by_xy.values():
        if len(group)>1:
            for row in group:row["proxy_allowed"]=False
    report={"schema_version":1,"kind":"br01_roadside_point_inventory","source_member_sha256":DBGT,
            "source_crs":"EPSG:7791","road_payload_sha256":m["payload_sha256"],
            "origin_east_north_height":list(mesh.origin),"radius_m":radius,"scanned":scanned,
            "missing_layers":missing,"accepted_points_by_layer":layer_counts,
            "pole_source_semantics_verified":False,
            "pole_visual_policy":"source_point_evidence_only",
            "rejected":rejected,"points":rows,
            "scenery_selection":selection_info,
            "proxy_dimensions_measured":False,"historical_schema_verified":False,
            "vertical_datum_verified":False,"geographic_accuracy_verified":False,
            "source_rights_reviewed":False,"visual_only":True,"collision_enabled":False,
            "production_admitted":False,**dependencies}
    data=(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n").encode()
    if len(data)>MAX_FILE:raise ValueError("roadside inventory byte budget")
    with tempfile.NamedTemporaryFile(dir=road) as f:
        import os
        f.write(data);f.flush();os.fsync(f.fileno())
        os.link(f.name,path)
    return report

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("road",type=Path)
    p.add_argument("--dbgt-archive",type=Path,required=True)
    p.add_argument("--radius-m",type=float,default=60.)
    a=p.parse_args()
    r=build(a.road,a.dbgt_archive,a.radius_m)
    print(json.dumps({"points":len(r["points"]),"proxies":sum(p["proxy_allowed"] for p in r["points"]),
                      "missing_layers":r["missing_layers"],"rejected":r["rejected"]},sort_keys=True))
    return 1 if r["missing_layers"] or r["rejected"] else 0
if __name__=="__main__":
    raise SystemExit(main())
