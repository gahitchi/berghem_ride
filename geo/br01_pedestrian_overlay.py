# SPDX-License-Identifier: GPL-3.0-only
"""Bounded visual pedestrian surfaces from the pinned AC_PED survey layer.

No invented kerbs, stairs, material, road access, or collision.
Reject unresolved positive-area overlap rather than pick a level.
"""
import argparse
import json
import math
from pathlib import Path
import re
import shutil
import tempfile
import shapely
from shapely.geometry import Polygon
from shapely.strtree import STRtree
from geo.world_mesh import Mesh,encode,decode,sha256,publish,MAX_PAYLOAD,MAX_VERTICES,MAX_TRIANGLES
from geo.world_collection import read_bounded,DBGT,rebase

MAX_FEATURES=2048
MAX_VERTS=250000
MAX_BYTES=16*1024*1024
MAX_BATCHES=64
MAX_PAIRS=100000

def footprint(mesh):
    triangles=[Polygon([(mesh.vertices[i][0],mesh.vertices[i][2]) for i in t[:3]]) for t in mesh.triangles]
    shape=shapely.union_all(triangles)
    if shape.is_empty or not shape.is_valid or abs(math.fsum(t.area for t in triangles)-shape.area)>max(1.e-8,shape.area*1.e-10):
        raise ValueError("invalid or overlapping surface triangles")
    return shape

def conflicts(shapes,road_shape):
    """Report all overlapping participants, independent of source iteration order."""
    result={}
    tree=STRtree(shapes)
    pairs=0
    for i,g in enumerate(shapes):
        area=g.intersection(road_shape).area
        if area>0:
            result.setdefault(i,[]).append({"other":"road","area_m2":area})
        for j0 in tree.query(g):
            j=int(j0)
            if j<=i:continue
            pairs+=1
            if pairs>MAX_PAIRS:raise ValueError("pedestrian overlap pair budget")
            area=g.intersection(shapes[j]).area
            if area>0:
                result.setdefault(i,[]).append({"other":j,"area_m2":area})
                result.setdefault(j,[]).append({"other":i,"area_m2":area})
    return result

def road_identity(road):
    m=json.loads(read_bounded(road/"manifest.json",32*1024*1024))
    payload=read_bounded(road/"mesh.brmesh",MAX_PAYLOAD)
    q=decode(payload)
    if (m.get("kind")!="br01_experimental_road_riding" or m.get("source_member_sha256")!=DBGT
            or m.get("production_admitted") is not False or q.version!=1
            or len(payload)!=m.get("payload_bytes") or sha256(payload)!=m.get("payload_sha256")
            or list(q.origin)!=m.get("origin_east_north_height")):
        raise ValueError("road bundle identity mismatch")
    return m,q

def read_pedestrian(road,road_sha,origin):
    """Return exact rendered footprint and manifest digest, or None if absent."""
    root=road/"pedestrian"
    if not root.exists():return None
    raw=read_bounded(root/"pedestrian.json",4*1024*1024)
    m=json.loads(raw)
    if (m.get("kind")!="br01_pedestrian_overlay" or m.get("source_member_sha256")!=DBGT
            or m.get("road_payload_sha256")!=road_sha or m.get("production_admitted") is not False
            or m.get("visual_only") is not True or m.get("collision_enabled") is not False
            or m.get("origin_east_north_height")!=list(origin)):
        raise ValueError("pedestrian overlay identity mismatch")
    rows=m["parts"]
    if not isinstance(rows,list) or len(rows)>MAX_BATCHES:
        raise ValueError("pedestrian batch budget")
    seen=set();shapes=[];total=0
    for row in rows:
        ident=row["id"]
        if not isinstance(ident,str) or not re.fullmatch(r"pedestrian-[0-9]{3}",ident) or ident in seen:
            raise ValueError("pedestrian part identity")
        seen.add(ident)
        data=read_bounded(root/ident/"mesh.brmesh",MAX_PAYLOAD)
        total+=len(data)
        q=decode(data)
        if (total>MAX_BYTES or len(data)!=row["payload_bytes"] or sha256(data)!=row["payload_sha256"]
                or q.version!=2 or q.origin!=tuple(origin) or not q.triangles):
            raise ValueError("pedestrian payload identity")
        shapes.append(footprint(q))
    if total!=m["payload_bytes"]:raise ValueError("pedestrian aggregate byte count")
    return shapely.union_all(shapes),sha256(raw)

def build(road,archive,radius=35.):
    from osgeo import gdal
    from geo.archive import extract
    from geo.br01_corridor import get_layer
    from geo.road_mesh import dependency_check,polygon_parts,compile_polygon
    dependencies=dependency_check()
    if not math.isfinite(radius) or not 5<=radius<=100:
        raise ValueError("pedestrian selection radius")
    m,road_mesh=road_identity(road)
    road_shape=footprint(road_mesh)
    from geo.zone_scenery import selection
    area,selection_info=selection(road_shape,radius,m,road_mesh.origin)
    if area.area>1_000_000:raise ValueError("pedestrian extent budget")
    e,n,h=road_mesh.origin
    xmin,zmin,xmax,zmax=area.bounds
    output=road/"pedestrian"
    if output.exists():raise ValueError("pedestrian output exists")
    candidates=[];shapes=[];rejected=[];scanned=selected=total_vertices=0
    with tempfile.TemporaryDirectory(dir=road) as tmp:
        gpkg=Path(tmp)/"dbgt.gpkg"
        source=extract(archive,"dbgt.gpkg",gpkg,max_bytes=768*1024*1024)
        if source["sha256"]!=DBGT:raise ValueError("pinned DBGT member changed")
        ds=gdal.OpenEx(str(gpkg),gdal.OF_VECTOR|gdal.OF_READONLY,allowed_drivers=["GPKG"])
        if ds is None:raise ValueError("DBGT unavailable")
        layer=get_layer(ds,"AC_PED")
        layer.SetSpatialFilterRect(e+xmin,n-zmax,e+xmax,n-zmin)
        from shapely.affinity import affine_transform
        for f in layer:
            scanned+=1
            if scanned>MAX_FEATURES:raise ValueError("pedestrian feature budget")
            fid=f.GetFID()
            try:
                g=f.GetGeometryRef()
                if g is None or g.IsEmpty():raise ValueError("empty candidate")
                flat=g.Clone();flat.FlattenTo2D()
                shape=affine_transform(shapely.from_wkb(bytes(flat.ExportToWkb())),[1,0,0,-1,-e,n])
                if not shape.is_valid or shape.is_empty:raise ValueError("invalid source footprint")
                if not area.intersects(shape):continue
                selected+=1
                attrs={}
                for i in range(f.GetFieldCount()):
                    name=f.GetDefnRef().GetFieldDefn(i).GetName()
                    if name.upper().startswith("AC_PED"):
                        value=str(f.GetField(i))
                        if len(value)>512:raise ValueError("pedestrian attribute budget")
                        attrs[name]=value
                staged=[]
                for pi,poly in enumerate(polygon_parts(g)):
                    payload,info,_=compile_polygon(poly,pi)
                    _,q,_=rebase(decode(payload),road_mesh.origin,info)
                    staged.append((pi,q,sha256(payload)))
                if not staged:raise ValueError("empty compiled feature")
                parts=[footprint(q) for _,q,_ in staged]
                joined=shapely.union_all(parts)
                if abs(math.fsum(p.area for p in parts)-joined.area)>max(1.e-8,joined.area*1.e-10):
                    raise ValueError("overlapping multipart feature")
            except (ValueError,RuntimeError,shapely.errors.GEOSException) as exc:
                rejected.append({"feature_id":fid,"reason":str(exc)[:240]})
                continue
            total_vertices+=sum(len(q.vertices) for _,q,_ in staged)
            if total_vertices>MAX_VERTS:raise ValueError("pedestrian vertex budget")
            candidates.append((fid,attrs,staged))
            shapes.append(joined)
        ds=None
    bad=conflicts(shapes,road_shape)
    for i,rows in sorted(bad.items()):
        rejected.append({"feature_id":candidates[i][0],"reason":"unresolved_positive_area_overlap",
                         "overlaps":[{"other_feature_id":None if r["other"]=="road" else candidates[r["other"]][0],
                                      "with_road":r["other"]=="road","area_m2":r["area_m2"]} for r in rows]})
    staging=Path(tempfile.mkdtemp(prefix=".pedestrian-",dir=road))
    batches=[];verts=[];tris=[];features=[];total=0;accepted=[]
    def flush():
        nonlocal verts,tris,features,total
        if not tris:return
        if len(batches)>=MAX_BATCHES:raise ValueError("pedestrian batch budget")
        data=encode(Mesh(road_mesh.origin,tuple(verts),tuple(tris),2))
        total+=len(data)
        if total>MAX_BYTES:raise ValueError("pedestrian byte budget")
        ident=f"pedestrian-{len(batches):03d}"
        row={"id":ident,"payload_sha256":sha256(data),"payload_bytes":len(data),
             "vertex_count":len(verts),"triangle_count":len(tris),"features":features,
             "origin_east_north_height":list(road_mesh.origin),"visual_only":True,"production_admitted":False}
        publish(staging/ident,data,row)
        batches.append(row)
        verts=[];tris=[];features=[]
    try:
        for i,(fid,attrs,staged) in enumerate(candidates):
            if i in bad:continue
            accepted.append(fid)
            for pi,q,original_sha in staged:
                if len(verts)+len(q.vertices)>MAX_VERTICES or len(tris)+len(q.triangles)>MAX_TRIANGLES:flush()
                first=len(verts);start=len(tris)
                verts.extend((*v[:3],first+k) for k,v in enumerate(q.vertices))
                tris.extend((first+t[0],first+t[1],first+t[2],0,len(features)) for t in q.triangles)
                features.append({"feature_id":fid,"source_part":pi,"vertex_start":first,"vertex_count":len(q.vertices),
                                 "triangle_start":start,"triangle_count":len(q.triangles),"original_payload_sha256":original_sha,
                                 "source_attributes":attrs})
        flush()
        report={"schema_version":1,"kind":"br01_pedestrian_overlay","source_layer":"AC_PED",
                "source_member_sha256":DBGT,"source_crs":"EPSG:7791","road_payload_sha256":m["payload_sha256"],
                "origin_east_north_height":list(road_mesh.origin),"radius_m":radius,"scanned_features":scanned,
                "selected_features":selected,"accepted_features":accepted,"rejected_features":rejected,
                "scenery_selection":selection_info,
                "parts":batches,"payload_bytes":total,"visual_only":True,"collision_enabled":False,
                "production_admitted":False,"geographic_accuracy_verified":False,"vertical_datum_verified":False,
                "source_rights_reviewed":False,"pedestrian_navigation_verified":False,
                "surface_model":"source_boundary_TIN_no_kerb_or_stair_inference",**dependencies}
        (staging/"pedestrian.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
        if output.exists():raise ValueError("pedestrian output appeared")
        staging.rename(output)
        return report
    except BaseException:
        shutil.rmtree(staging)
        raise

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("road",type=Path)
    p.add_argument("--dbgt-archive",type=Path,required=True)
    p.add_argument("--radius-m",type=float,default=35.)
    a=p.parse_args()
    r=build(a.road,a.dbgt_archive,a.radius_m)
    print(json.dumps({k:r[k] for k in ("kind","selected_features","accepted_features","rejected_features","payload_bytes")},sort_keys=True))
    return 1 if r["rejected_features"] else 0

if __name__=="__main__":
    raise SystemExit(main())
