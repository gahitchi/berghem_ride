# SPDX-License-Identifier: GPL-3.0-only
"""Source-based simplified UN_VOL building shells in the road's local frame.

Ground-supported absolute-elevation and relative-height extrusions are implemented.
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
MAX_SCANNED_FEATURES=32768
MAX_BATCHES=64
MAX_BYTES=32*1024*1024
MAX_OVERLAY_VERTICES=500000
SCHEMA_URL="https://www.cartografia.servizirl.it/arcgis5/rest/services/BaseMap/DBGT_Tema0201_Edificato/MapServer/0"
WALL_SCHEMA="https://www.geoportale.regione.lombardia.it/documents/10180/0/Specifiche_Contenuto_Regionali_DBGT.pdf/19458997-44c0-4d54-b07d-d26ae5d4c6d8?t=1681218372225"

def shell(poly,origin,top,relative=False,include_underside=False):
    # Reuse the canonical road constrained triangulator and exact source rings.
    data,source,_=compile_polygon(poly,0)
    points=[tuple(r["source_xyz"]) for r in source["source_vertex_table"]]
    e,n,h=origin
    tops=[p[2]+top if relative else top for p in points]
    if not math.isfinite(top) or any(not .05<=q-p[2]<=150 for p,q in zip(points,tops)):
        raise ValueError("invalid or implausible extrusion elevation")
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
        vertex(position(i,tops[i]))
    for t in roof.triangles:
        triangles.append((*t[:3],0,0))
    if include_underside:
        # The source base of POR 04 is the intrados, not the ground.
        # Preserve its original vertex heights and face down into the passage.
        base=len(vertices)
        for i,p in enumerate(points):
            vertex(position(i,p[2]))
        for t in roof.triangles:
            triangles.append((base+t[0],base+t[2],base+t[1],0,0))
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
                 vertex(position(b,tops[b])),vertex(position(a,tops[a]))]
            triangles.extend(((ids[0],ids[1],ids[2],0,0),(ids[0],ids[2],ids[3],0,0)))
    if any(abs(x)>10000 for v in vertices for x in v[:3]):
        raise ValueError("overlay extent budget")
    # Use v2 to represent vertical walls, with unknown material 0.
    q=decode(encode(Mesh(origin,tuple(vertices),tuple(triangles),2)))
    return q

def code(value):
    # The live service documents coded values; don't infer textual aliases.
    return str(value).strip() if value is not None else ""

def building_extrusion(attrs):
    # Current regional documented domain: 01 absolute, 02 relative height.
    # Historical code compatibility remains a candidate, not an admission.
    ex=code(attrs.get("UN_VOL_EX"))
    por=code(attrs.get("UN_VOL_POR"))
    if por!="01" or ex not in ("01","02"):
        raise ValueError("unsupported building extrusion/portion: "+ex+"/"+por)
    height=attrs.get("UN_VOL_QE")
    if type(height) not in (int,float) or not math.isfinite(height):
        raise ValueError("missing numeric extrusion")
    return float(height),ex=="02"

def build(road,archive,radius=75,layer_name="UN_VOL"):
    if layer_name not in ("UN_VOL","MU_DIV","MU_SOS"):
        raise ValueError("unsupported structures layer")
    wall=layer_name=="MU_DIV"
    retaining=layer_name=="MU_SOS"
    prefix="walls" if wall else "retaining" if retaining else "buildings"
    kind="br01_wall_overlay" if wall else "br01_retaining_overlay" if retaining else "br01_volumetric_building_overlay"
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
    from geo.zone_scenery import selection
    area,selection_info=selection(road_shape,radius,manifest,mesh.origin,projected=True)
    if not area.is_valid or area.is_empty or area.area>2_000_000:
        raise ValueError("overlay selection exceeds spatial budget")
    output=road/prefix
    if output.exists():
        raise ValueError("overlay output already exists")
    staging=Path(tempfile.mkdtemp(prefix="."+prefix+"-overlay-",dir=road))
    rows=[];rejected=[];parts=[];verts=[];tris=[];features=[];total_bytes=0;total_vertices=0;scanned=0;selected=0
    geometry_layer={"MU_DIV":"MU_DIV_MU_DIV_SUP","MU_SOS":"MU_SOS_MSOS_SUP"}.get(layer_name,layer_name)
    join_info=None
    allow_underpass="detailed_zone" in manifest
    def flush():
        nonlocal verts,tris,features,total_bytes,total_vertices
        if not tris:return
        if len(parts)>=MAX_BATCHES:raise ValueError("overlay batch budget")
        data=encode(Mesh(mesh.origin,tuple(verts),tuple(tris),2))
        total_bytes+=len(data);total_vertices+=len(verts)
        if total_bytes>MAX_BYTES or total_vertices>MAX_OVERLAY_VERTICES:
            raise ValueError("overlay aggregate budget")
        ident=f"{prefix}-{len(parts):03d}"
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
            # Same exact CLASSREF/CLASSID join as the qualified inspection
            # compiler; the class tables themselves are nonspatial.
            from geo.dbgt_inspect import attributes,read_attribute_index,resolve_attributes
            layer=get_layer(ds,geometry_layer)
            index={}
            if geometry_layer!=layer_name:
                index,join_info=read_attribute_index(ds,layer_name)
            else:
                definition=layer.GetLayerDefn()
                names={definition.GetFieldDefn(i).GetName().upper() for i in range(definition.GetFieldCount())}
                if not {"UN_VOL_EX","UN_VOL_QE","UN_VOL_POR"}<=names:
                    raise ValueError("historical UN_VOL schema not compatible with documented fields")
            # Ask the provider for the actual buffered road shape, not its
            # rectangular envelope (which includes unrelated city blocks).
            selection_geometry=ogr.CreateGeometryFromWkb(bytes(area.wkb))
            if selection_geometry is None:raise ValueError("invalid spatial selection filter")
            layer.SetSpatialFilter(selection_geometry)
            for feature in layer:
                scanned+=1
                if scanned>MAX_SCANNED_FEATURES:raise ValueError("building scan budget")
                fid=feature.GetFID()
                try:
                    g=feature.GetGeometryRef()
                    if g is None or g.IsEmpty():raise ValueError("empty geometry")
                    flat=g.Clone();flat.FlattenTo2D()
                    footprint=shapely.from_wkb(bytes(flat.ExportToWkb()))
                    if not footprint.is_valid:raise ValueError("invalid footprint")
                    if not area.intersects(footprint):continue
                    selected+=1
                    if selected>MAX_FEATURES:raise OverflowError("building intersecting-feature budget")
                    raw_attrs=attributes(feature)
                    attrs=resolve_attributes(geometry_layer,raw_attrs,index)
                    underside=False
                    if retaining:
                        ty=code(attrs.get("MSOS_TY"))
                        if ty not in ("04","06"):
                            raise ValueError("not a supported retaining wall type: "+ty)
                        ex="none";qe=None
                        compiled=[]
                        for pi,poly in enumerate(polygon_parts(g)):
                            data,info,_=compile_polygon(poly,pi)
                            source_mesh=decode(data)
                            raw=info["source_vertex_table"]
                            e,n,h=mesh.origin
                            vertices=tuple((v["source_xyz"][0]-e,v["source_xyz"][2]-h,n-v["source_xyz"][1],i)
                                           for i,v in enumerate(raw))
                            compiled.append(decode(encode(Mesh(mesh.origin,vertices,source_mesh.triangles,2))))
                    else:
                        ex=code(attrs.get("MU_DIV_EX" if wall else "UN_VOL_EX"))
                        ty=code(attrs.get("MU_DIV_TY" if wall else "UN_VOL_POR"))
                        if wall:
                            if ty not in ("01","02","0201","0202","06") or ex not in ("01","02") or attrs.get("MU_DIV_LIV")!=0:
                                raise ValueError("unsupported wall type, extrusion or level: "+ty+"/"+ex)
                        if wall:
                            qe=attrs.get("MU_DIV_QE")
                            if isinstance(qe,bool) or not isinstance(qe,(int,float)) or not math.isfinite(qe):
                                raise ValueError("missing numeric extrusion elevation")
                            qe=float(qe)
                            relative=ex=="02"
                        else:
                            underside=allow_underpass and ty=="04"
                            if underside and not ogr.GT_HasZ(g.GetGeometryType()):
                                raise ValueError("underpass missing surveyed intrados Z")
                            qe,relative=building_extrusion({"UN_VOL_EX":ex,"UN_VOL_POR":"01" if underside else ty,
                                "UN_VOL_QE":attrs.get("UN_VOL_QE")})
                        compiled=[shell(poly,mesh.origin,qe,relative=relative,include_underside=underside) for poly in polygon_parts(g)]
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
                    entry={"feature_id":fid,"source_part":pi,"vertex_start":first,"vertex_count":len(q.vertices),
                           "triangle_start":start,"triangle_count":len(q.triangles),"source_type":ty,
                           "extrusion_type":ex,"extrusion_value":None if qe is None else float(qe),
                           "underpass_intrados_visual_only":underside}
                    if layer_name=="UN_VOL" and manifest.get("detailed_zone",{}).get("id")=="colle-aperto-01":
                        # Only the exact pinned surveyed feature is eligible.
                        # POI containment supports a candidate, not an accepted identity.
                        digest=sha256(bytes(g.ExportToIsoWkb()))
                        entry["source_geometry_wkb_sha256"]=digest
                        if fid==26619 and digest=="fee1a3a844f099defd2d19ada02939f131dc4dfdcb79c91a322e04c16005108c" and ty=="01" and ex=="02":
                            entry.update(appearance_candidate="torre_adalberto_stone_candidate",landmark_identity_confirmed=False)
                    if join_info is not None:
                        entry.update(attribute_fid=attrs["_attribute_fid"],classref=raw_attrs["CLASSREF"],classid=attrs["CLASSID"])
                    features.append(entry)
                rows.append(fid)
            ds=None
        flush()
        report={"schema_version":1,"kind":kind,"source_member_sha256":DBGT,
                "source_layer":layer_name,"geometry_layer":geometry_layer,"attribute_join":join_info,
                "source_schema_reference":WALL_SCHEMA if wall or retaining else SCHEMA_URL,
                "historical_code_mapping_verified":False,"road_payload_sha256":sha256(payload),
                "origin_east_north_height":list(mesh.origin),"radius_m":radius,
                "scanned_features":scanned,"selected_features":selected,"compiled_features":rows,
                "selection_filter":"scenery_selection_with_exact_intersection_postfilter",
                "scenery_selection":selection_info,
                "scan_budget":MAX_SCANNED_FEATURES,"selected_feature_budget":MAX_FEATURES,
                "rejected_features":rejected,"parts":parts,"payload_bytes":total_bytes,
                "visual_only":True,"production_admitted":False,"geographic_accuracy_verified":False,
                "vertical_datum_verified":False,"source_rights_reviewed":False,
                "surface_model":"boundary_TIN_only_not_wall_volume" if retaining else "source_extrusion_envelope",
                "roof_model":"not_applicable" if retaining else "simplified_extrusion_not_actual_roof",
                "collision_enabled":False,**dependencies}
        (staging/(prefix+".json")).write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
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
    p.add_argument("--layer",choices=("UN_VOL","MU_DIV","MU_SOS"),default="UN_VOL")
    a=p.parse_args()
    result=build(a.road,a.dbgt_archive,a.radius_m,a.layer)
    print(json.dumps({k:result[k] for k in ("kind","selected_features","compiled_features","rejected_features","payload_bytes","visual_only")},sort_keys=True))

if __name__=="__main__":
    main()
