# SPDX-License-Identifier: GPL-3.0-only
"""Source-based simplified UN_VOL building shells in the road's local frame.

Only ground-supported, absolute-elevation extrusion records are implemented.
Missing fields, undocumented codes and unsupported building portions are
reported and omitted rather than replaced with assumed heights.
"""
import argparse
import json
import math
from pathlib import Path
import tempfile
import shutil
import shapely
from shapely.geometry import Polygon
from osgeo import gdal,ogr
from geo.archive import extract
from geo.br01_corridor import get_layer
from geo.road_mesh import dependency_check,polygon_parts,compile_polygon
from geo.world_mesh import Mesh,encode,decode,sha256,publish,MAX_PAYLOAD,MAX_VERTICES,MAX_TRIANGLES
from geo.world_collection import read_bounded,DBGT

MAX_FEATURES=2048
MAX_BATCHES=64
MAX_BYTES=32*1024*1024
MAX_OVERLAY_VERTICES=500000
SCHEMA_URL="https://www.cartografia.servizirl.it/arcgis5/rest/services/BaseMap/DBGT_Tema0201_Edificato/MapServer/0"

def shell(poly,origin,top):
    # Reuse the canonical road constrained triangulator and exact source rings.
    data,source,_=compile_polygon(poly,0)
    points=[tuple(r["source_xyz"]) for r in source["source_vertex_table"]]
    e,n,h=origin
    if not math.isfinite(top) or any(not .05<=top-p[2]<=150 for p in points):
        raise ValueError("invalid or implausible absolute extrusion elevation")
    # Roof reuses the exact constrained topology, retaining courtyard holes.
    roof=decode(data)
    vertices=[];triangles=[]
    def vertex(p):
        i=len(vertices)
        vertices.append((*p,i))
        return i
    def position(i,y):
        x,north,_=points[i]
        return x-e,y-h,n-north
    for i in range(len(points)):
        vertex(position(i,top))
    for t in roof.triangles:
        triangles.append((*t[:3],0,0))
    for ri,ring in enumerate(source["ring_source_keys"]):
        # Normalize exterior CCW and hole CW in source east/north axes.
        xy=[(points[i][0]-e,points[i][1]-n) for i in ring]
        signed=math.fsum(xy[k][0]*xy[(k+1)%len(xy)][1]-xy[(k+1)%len(xy)][0]*xy[k][1] for k in range(len(xy)))
        if (signed>0)!=(ri==0):
            ring=list(reversed(ring))
        for i,a in enumerate(ring):
            b=ring[(i+1)%len(ring)]
            # Split wall vertices from adjacent faces and roof for hard normals.
            ids=[vertex(position(a,points[a][2])),vertex(position(b,points[b][2])),
                 vertex(position(b,top)),vertex(position(a,top))]
            triangles.extend(((ids[0],ids[1],ids[2],0,0),(ids[0],ids[2],ids[3],0,0)))
    if any(abs(x)>10000 for v in vertices for x in v[:3]):
        raise ValueError("overlay extent budget")
    # Use v2 to represent vertical walls, with unknown material 0.
    q=decode(encode(Mesh(origin,tuple(vertices),tuple(triangles),2)))
    return q

def code(value):
    # The live service documents coded values; don't infer textual aliases.
    return str(value).strip() if value is not None else ""

def build(road,archive,radius=75):
    dependencies=dependency_check()
    if not math.isfinite(radius) or not 10<=radius<=200:
        raise ValueError("invalid overlay radius")
    manifest=json.loads(read_bounded(road/"manifest.json",4*1024*1024))
    payload=read_bounded(road/"mesh.brmesh",MAX_PAYLOAD)
    mesh=decode(payload)
    if (manifest.get("kind")!="br01_experimental_road_riding" or manifest.get("production_admitted") is not False
            or manifest.get("source_member_sha256")!=DBGT or mesh.version!=1
            or sha256(payload)!=manifest.get("payload_sha256") or len(payload)!=manifest.get("payload_bytes")
            or list(mesh.origin)!=manifest["origin_east_north_height"]):
        raise ValueError("road bundle identity mismatch")
    e,n,h=mesh.origin
    road_shape=shapely.union_all([Polygon([(e+mesh.vertices[i][0],n-mesh.vertices[i][2]) for i in t[:3]]) for t in mesh.triangles])
    area=road_shape.buffer(radius)
    if not area.is_valid or area.is_empty or area.area>2_000_000:
        raise ValueError("overlay selection exceeds spatial budget")
    output=road/"buildings"
    if output.exists():
        raise ValueError("overlay output already exists")
    staging=Path(tempfile.mkdtemp(prefix=".building-overlay-",dir=road))
    rows=[];rejected=[];parts=[];verts=[];tris=[];features=[];total_bytes=0;total_vertices=0;scanned=0;selected=0
    def flush():
        nonlocal verts,tris,features,total_bytes,total_vertices
        if not tris:return
        if len(parts)>=MAX_BATCHES:raise ValueError("overlay batch budget")
        data=encode(Mesh(mesh.origin,tuple(verts),tuple(tris),2))
        total_bytes+=len(data);total_vertices+=len(verts)
        if total_bytes>MAX_BYTES or total_vertices>MAX_OVERLAY_VERTICES:
            raise ValueError("overlay aggregate budget")
        ident=f"buildings-{len(parts):03d}"
        row={"id":ident,"payload_sha256":sha256(data),"payload_bytes":len(data),
             "vertex_count":len(verts),"triangle_count":len(tris),"features":features,
             "origin_east_north_height":list(mesh.origin),"production_admitted":False,
             "visual_only":True}
        publish(staging/ident,data,row)
        parts.append(row)
        verts=[];tris=[];features=[]
    try:
        with tempfile.TemporaryDirectory() as tmp:
            gpkg=Path(tmp)/"dbgt.gpkg"
            source=extract(archive,"dbgt.gpkg",gpkg,max_bytes=768*1024*1024)
            if source["sha256"]!=DBGT:raise ValueError("DBGT member changed")
            ds=gdal.OpenEx(str(gpkg),gdal.OF_VECTOR|gdal.OF_READONLY,allowed_drivers=["GPKG"])
            if ds is None:raise ValueError("DBGT unavailable")
            layer=get_layer(ds,"UN_VOL")
            definition=layer.GetLayerDefn()
            names={definition.GetFieldDefn(i).GetName().upper():definition.GetFieldDefn(i).GetName() for i in range(definition.GetFieldCount())}
            if not {"UN_VOL_EX","UN_VOL_QE","UN_VOL_POR"}<=names.keys():
                raise ValueError("historical UN_VOL schema not compatible with documented fields")
            layer.SetSpatialFilterRect(*area.bounds)
            for feature in layer:
                scanned+=1
                if scanned>MAX_FEATURES:raise ValueError("building selection budget")
                fid=feature.GetFID()
                try:
                    g=feature.GetGeometryRef()
                    if g is None or g.IsEmpty():raise ValueError("empty geometry")
                    flat=g.Clone();flat.FlattenTo2D()
                    footprint=shapely.from_wkb(bytes(flat.ExportToWkb()))
                    if not footprint.is_valid:raise ValueError("invalid footprint")
                    if not area.intersects(footprint):continue
                    selected+=1
                    ex=code(feature.GetField(names["UN_VOL_EX"]))
                    por=code(feature.GetField(names["UN_VOL_POR"]))
                    if ex!="01" or por!="01":
                        raise ValueError("unsupported extrusion or building portion: "+ex+"/"+por)
                    qe=feature.GetField(names["UN_VOL_QE"])
                    if isinstance(qe,bool) or not isinstance(qe,(int,float)):
                        raise ValueError("missing numeric extrusion elevation")
                    compiled=[shell(poly,mesh.origin,float(qe)) for poly in polygon_parts(g)]
                    if not compiled:raise ValueError("empty volume")
                    if any(len(q.vertices)>MAX_VERTICES or len(q.triangles)>MAX_TRIANGLES for q in compiled):
                        raise ValueError("building part exceeds mesh budget")
                except (ValueError,RuntimeError,shapely.errors.GEOSException) as exc:
                    rejected.append({"feature_id":fid,"reason":str(exc)[:240]})
                    continue
                for pi,q in enumerate(compiled):
                    if len(verts)+len(q.vertices)>MAX_VERTICES or len(tris)+len(q.triangles)>MAX_TRIANGLES:flush()
                    first=len(verts);start=len(tris)
                    verts.extend((*v[:3],first+i) for i,v in enumerate(q.vertices))
                    tris.extend((first+t[0],first+t[1],first+t[2],0,len(features)) for t in q.triangles)
                    features.append({"feature_id":fid,"source_part":pi,"vertex_start":first,"vertex_count":len(q.vertices),
                                     "triangle_start":start,"triangle_count":len(q.triangles),"extrusion_elevation":float(qe)})
                rows.append(fid)
            ds=None
        flush()
        report={"schema_version":1,"kind":"br01_volumetric_building_overlay","source_member_sha256":DBGT,
                "source_layer":"UN_VOL","source_schema_reference":SCHEMA_URL,
                "historical_code_mapping_verified":False,"road_payload_sha256":sha256(payload),
                "origin_east_north_height":list(mesh.origin),"radius_m":radius,
                "scanned_features":scanned,"selected_features":selected,"compiled_features":rows,
                "rejected_features":rejected,"parts":parts,"payload_bytes":total_bytes,
                "visual_only":True,"production_admitted":False,"geographic_accuracy_verified":False,
                "vertical_datum_verified":False,"source_rights_reviewed":False,
                "roof_model":"horizontal_extrusion_plane_not_actual_roof","collision_enabled":False,**dependencies}
        (staging/"buildings.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
        if output.exists():raise ValueError("overlay output already exists")
        staging.rename(output)
        return report
    except BaseException:
        shutil.rmtree(staging)
        raise

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("road",type=Path)
    p.add_argument("--dbgt-archive",type=Path,required=True)
    p.add_argument("--radius-m",type=float,default=75)
    a=p.parse_args()
    result=build(a.road,a.dbgt_archive,a.radius_m)
    print(json.dumps({k:result[k] for k in ("kind","selected_features","compiled_features","rejected_features","payload_bytes","visual_only")},sort_keys=True))

if __name__=="__main__":
    main()
