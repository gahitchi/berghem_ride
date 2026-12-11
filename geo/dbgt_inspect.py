# SPDX-License-Identifier: GPL-3.0-only
"""Inspect a bounded region of the pinned DBGT without municipal services.

Use whole source polygons, retain independent features even when they overlap.
3D meshes must pass the existing compiler checks; valid 2D footprints remain
visible as outlines when the 3D compiler rejects a feature. Never a ride bundle.
"""
import argparse
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
from osgeo import gdal,ogr
import shapely
from shapely.geometry import box
from geo.archive import extract
from geo.br01_corridor import get_layer
from geo.road_mesh import dependency_check,polygon_parts,compile_polygon
from geo.br01_buildings import shell,code
from geo.br01_roadside import source_local,object_kind
from geo.br01_inspect import write_html,write_glb
from geo.world_mesh import decode,sha256
from geo.world_collection import DBGT,rebase

# Engineering selection in EPSG:7791 near Colle Aperto. Not a surveyed route
# or district boundary. Coordinates may be overridden explicitly.
DEFAULT_BOUNDS=(550950.,5061380.,551550.,5062000.)
SURFACES={"AC_VEI":"road","AC_PED":"pedestrian","UN_VOL":"buildings","MU_DIV":"walls","MU_SOS":"retaining"}
MAX_SCAN=12000
MAX_VERTICES=400000
MAX_TRIANGLES=800000
MAX_OUTLINE_VERTICES=400000
MAX_POINTS=4096
MAX_PARTS=12000

def inspection_layer(ds,name,key,omissions,stats):
    # Optional inspection layers may be attribute-only tables, or have
    # unavailable/incompatible spatial references. Never assign a CRS.
    raw=ds.GetLayerByName(name)
    if raw is None:
        reason="source layer unavailable"
        stats[name]={"status":"omitted","reason":reason}
    else:
        ref=raw.GetSpatialRef()
        meta={"geometry_type":ogr.GeometryTypeToName(raw.GetGeomType()),
              "authority":None if ref is None else ref.GetAuthorityName(None),
              "authority_code":None if ref is None else ref.GetAuthorityCode(None)}
        try:
            layer=get_layer(ds,name)
        except ValueError as exc:
            reason=str(exc)
            stats[name]={"status":"omitted","reason":reason,**meta}
        else:
            stats[name]={"status":"accepted_spatial_reference",**meta}
            return layer
    omissions[key]=reason
    print("OMIT",name,reason,flush=True)
    return None

def polygon_outline(flat,origin):
    e,n,_=origin
    polygons=[flat] if flat.geom_type=="Polygon" else list(flat.geoms) if flat.geom_type=="MultiPolygon" else []
    if not polygons or not flat.is_valid or flat.is_empty:
        raise ValueError("invalid or unsupported source footprint")
    result=[]
    for p in polygons:
        rings=[]
        for r in [p.exterior,*p.interiors]:
            ring=[[float(x-e),float(n-y)] for x,y in r.coords]
            if any(not all(math.isfinite(v) and abs(v)<=10000 for v in q) for q in ring):
                raise ValueError("source footprint extent")
            rings.append(ring)
        result.append(rings)
    return result

def compile_feature(layer,f,g,origin):
    names={f.GetDefnRef().GetFieldDefn(i).GetName().upper():f.GetDefnRef().GetFieldDefn(i).GetName() for i in range(f.GetFieldCount())}
    def field(name):
        if name not in names:raise ValueError("missing source field "+name)
        return f.GetField(names[name])
    if layer=="UN_VOL":
        if code(field("UN_VOL_EX"))!="01" or code(field("UN_VOL_POR"))!="01":
            raise ValueError("unsupported building extrusion/portion")
        height=field("UN_VOL_QE")
        if type(height) not in (int,float):raise ValueError("missing numeric extrusion")
        return [shell(p,origin,float(height)) for p in polygon_parts(g)]
    if layer=="MU_DIV":
        ty=code(field("MU_DIV_TY"));ex=code(field("MU_DIV_EX"))
        if ty not in ("01","02","0201","0202","06") or ex not in ("01","02") or field("MU_DIV_LIV")!=0:
            raise ValueError("unsupported wall extrusion/type/level")
        height=field("MU_DIV_QE")
        if type(height) not in (int,float):raise ValueError("missing numeric extrusion")
        return [shell(p,origin,float(height),relative=ex=="02") for p in polygon_parts(g)]
    if layer=="MU_SOS" and code(field("MSOS_TY")) not in ("04","06"):
        raise ValueError("unsupported retaining surface")
    out=[]
    for pi,p in enumerate(polygon_parts(g)):
        data,info,_=compile_polygon(p,pi)
        _,q,_=rebase(decode(data),origin,info)
        out.append(q)
    return out

def build(archive,output,bounds):
    deps=dependency_check()
    if len(bounds)!=4 or not all(math.isfinite(v) for v in bounds):
        raise ValueError("invalid bounds")
    e0,n0,e1,n1=bounds
    if not 0<e1-e0<=1200 or not 0<n1-n0<=1200:
        raise ValueError("inspection window must be <=1200 m per axis")
    if output.exists():raise ValueError("output exists; choose a fresh directory")
    origin=(math.floor((e0+e1)/2),math.floor((n0+n1)/2),0.)
    window=box(*bounds)
    groups={};outlines={};points=[];omissions={};stats={};rejected=[];records=[]
    scanned=vertices=triangles=outline_vertices=part_count=0
    output.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".dbgt-inspection-",dir=output.parent))
    try:
        with tempfile.TemporaryDirectory(dir=stage) as tmp:
            gpkg=Path(tmp)/"dbgt.gpkg"
            source=extract(archive,"dbgt.gpkg",gpkg,max_bytes=768*1024*1024)
            if source["sha256"]!=DBGT:raise ValueError("pinned DBGT member changed")
            ds=gdal.OpenEx(str(gpkg),gdal.OF_VECTOR|gdal.OF_READONLY,allowed_drivers=["GPKG"])
            if ds is None:raise ValueError("DBGT unavailable")
            for layer,key in SURFACES.items():
                print("INSPECT",layer,flush=True)
                l=inspection_layer(ds,layer,key,omissions,stats)
                if l is None:
                    continue
                l.SetSpatialFilterRect(*bounds)
                group=[];outline=[];count=selected=accepted=outline_only=0
                for f in l:
                    scanned+=1;count+=1
                    if scanned>MAX_SCAN:raise ValueError("feature scan budget; reduce bounds")
                    fid=f.GetFID()
                    try:
                        g=f.GetGeometryRef()
                        if g is None or g.IsEmpty():raise ValueError("empty source geometry")
                        flat=g.Clone();flat.FlattenTo2D()
                        shape=shapely.from_wkb(bytes(flat.ExportToWkb()))
                        if not shape.is_valid:raise ValueError("invalid source footprint")
                        if not window.intersects(shape):continue
                        selected+=1
                        rings=polygon_outline(shape,origin)
                    except (ValueError,RuntimeError,shapely.errors.GEOSException) as exc:
                        rejected.append({"layer":layer,"fid":fid,"reason":str(exc)[:240],"outline":False})
                        continue
                    try:
                        meshes=compile_feature(layer,f,g,origin)
                        if not meshes:raise ValueError("empty compiled feature")
                    except (ValueError,RuntimeError,shapely.errors.GEOSException) as exc:
                        outline_vertices+=sum(len(r) for p in rings for r in p)
                        if outline_vertices>MAX_OUTLINE_VERTICES:raise ValueError("outline budget; reduce bounds")
                        outline.extend(rings);outline_only+=1
                        rejected.append({"layer":layer,"fid":fid,"reason":str(exc)[:240],"outline":True})
                        continue
                    vertices+=sum(len(q.vertices) for q in meshes)
                    triangles+=sum(len(q.triangles) for q in meshes)
                    part_count+=len(meshes)
                    if vertices>MAX_VERTICES or triangles>MAX_TRIANGLES or part_count>MAX_PARTS:
                        raise ValueError("3D inspection budget; reduce bounds")
                    for pi,q in enumerate(meshes):
                        name=f"{layer}-{fid}-{pi}"
                        group.append((name,q))
                        records.append({"id":name,"layer":layer,"fid":fid,"part":pi,
                                        "vertices":len(q.vertices),"triangles":len(q.triangles)})
                    accepted+=1
                groups[key]=group
                outlines[key]=outline
                stats[layer].update(scanned=count,selected=selected,**{"3d_features":accepted},outline_only=outline_only)
                if outline_only:omissions[key]=f"{outline_only} source features shown as outlines only"
                elif not group:omissions[key]="no usable features in window"
                l.SetSpatialFilter(None)
            for layer in ("ALBERO","MN_ARR"):
                l=inspection_layer(ds,layer,layer,omissions,stats)
                if l is None:
                    continue
                l.SetSpatialFilterRect(*bounds)
                point_start=len(points)
                for f in l:
                    scanned+=1
                    if scanned>MAX_SCAN:raise ValueError("feature scan budget")
                    fid=f.GetFID()
                    try:
                        g=f.GetGeometryRef()
                        if g is None or g.IsEmpty() or ogr.GT_Flatten(g.GetGeometryType())!=ogr.wkbPoint:
                            raise ValueError("not a source point")
                        xyz=list(g.GetPoint(0)[:3])
                        if not (e0<=xyz[0]<=e1 and n0<=xyz[1]<=n1):continue
                        if not ogr.GT_HasZ(g.GetGeometryType()):raise ValueError("point lacks source Z")
                        p=source_local(xyz,origin)
                        attrs={f.GetDefnRef().GetFieldDefn(j).GetName():str(f.GetField(j)) for j in range(f.GetFieldCount())}
                        points.append({"p":p,"kind":object_kind(layer,attrs),"id":[layer,fid]})
                    except ValueError as exc:
                        rejected.append({"layer":layer,"fid":fid,"reason":str(exc)[:240],"outline":False})
                    if len(points)>MAX_POINTS:raise ValueError("point budget; reduce bounds")
                stats[layer]["accepted_points"]=len(points)-point_start
                l.SetSpatialFilter(None)
            ds=None
        if not any(groups.values()) and not any(outlines.values()) and not points:
            raise ValueError("no usable source geometry")
        omissions["terrain"]="not generated in regional-only inspection"
        omissions["route"]="municipal source unavailable; no route inferred"
        write_html(stage/"map.html",groups,points,[],omissions,footprints=outlines,regional_only=True)
        if any(groups.values()):
            write_glb(stage/"map.glb",groups)
        receipt={"scope":"regional_dbgt_visual_inspection_only","source_member_sha256":DBGT,
                 "source_crs":"EPSG:7791","source_archive_sha256":source["archive_sha256"],
                 "selection_bounds":list(bounds),"origin_east_north_height":list(origin),
                 "source_features":stats,"compiled_parts":records,"rejected_3d_or_source":rejected,
                 "vertices":vertices,"triangles":triangles,"outline_vertices":outline_vertices,
                 "roadside_points":len(points),"omissions":omissions,
                 "overlap_resolution_performed":False,"terrain_road_fusion":False,"municipal_route_used":False,
                 "production_admitted":False,"gameplay_verified":False,"source_rights_reviewed":False,
                 "vertical_datum_verified":False,"geographic_accuracy_verified":False,
                 "artifacts":{p.name:sha256(p.read_bytes()) for p in stage.iterdir() if p.is_file()},**deps}
        (stage/"receipt.json").write_text(json.dumps(receipt,indent=2,sort_keys=True,allow_nan=False)+"\n")
        if output.exists():raise ValueError("output appeared")
        stage.rename(output)
        return receipt
    except BaseException:
        shutil.rmtree(stage)
        raise

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dbgt-archive",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--bounds",type=float,nargs=4,default=DEFAULT_BOUNDS,metavar=("E_MIN","N_MIN","E_MAX","N_MAX"))
    a=p.parse_args()
    r=build(a.dbgt_archive,a.output,a.bounds)
    print(json.dumps({k:r[k] for k in ("scope","source_features","vertices","triangles","outline_vertices","roadside_points","omissions","artifacts")},indent=2,sort_keys=True))

if __name__=="__main__":
    main()
