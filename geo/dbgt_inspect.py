# SPDX-License-Identifier: GPL-3.0-only
"""Inspect a bounded region of the pinned DBGT without municipal services.

Use whole source polygons, retain independent features even when they overlap.
3D meshes must pass the existing compiler checks; valid 2D footprints remain
visible as outlines when the 3D compiler rejects a feature. Never a ride bundle.
"""
import argparse
from collections import Counter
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
from geo.br01_buildings import shell,code,building_extrusion
from geo.br01_roadside import source_local,object_kind
from geo.br01_inspect import write_html,write_glb
from geo.world_mesh import decode,sha256
from geo.world_collection import DBGT,rebase

# Engineering selection in EPSG:7791 near Colle Aperto. Not a surveyed route
# or district boundary. Coordinates may be overridden explicitly.
DEFAULT_BOUNDS=(550950.,5061380.,551550.,5062000.)
SURFACES={"AC_VEI":"road","AC_PED":"pedestrian","UN_VOL":"buildings","MU_DIV_MU_DIV_SUP":"walls","MU_SOS_MSOS_SUP":"retaining"}
ATTRIBUTE_TABLES={"MU_DIV_MU_DIV_SUP":"MU_DIV","MU_SOS_MSOS_SUP":"MU_SOS"}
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

def attributes(f):
    names={f.GetDefnRef().GetFieldDefn(i).GetName().upper():f.GetDefnRef().GetFieldDefn(i).GetName() for i in range(f.GetFieldCount())}
    return {key:f.GetField(name) for key,name in names.items()}

def source_id(value):
    # Exact nonempty identifiers; never coerce numeric IDs or trim them.
    if not isinstance(value,str) or not value.strip() or len(value)>512:
        raise ValueError("invalid source class identifier")
    return value

def unique_attribute_index(rows):
    index={}
    ambiguous=set()
    for row in rows:
        try:
            key=source_id(row.get("CLASSID"))
        except ValueError:
            continue
        if key in index:
            ambiguous.add(key)
        index[key]=row
    for key in ambiguous:
        del index[key]
    return index,ambiguous

def read_attribute_index(ds,name):
    l=ds.GetLayerByName(name)
    if l is None or l.GetGeomType()!=ogr.wkbNone:
        raise ValueError("expected separate nonspatial attribute table: "+name)
    rows=[]
    for f in l:
        if len(rows)>=MAX_SCAN:
            raise ValueError("attribute table scan budget")
        row=attributes(f)
        row["_attribute_fid"]=f.GetFID()
        rows.append(row)
    index,ambiguous=unique_attribute_index(rows)
    return index,{"attribute_table":name,"attribute_rows":len(rows),
                  "unique_ids":len(index),"ambiguous_ids":len(ambiguous),
                  "invalid_ids":len(rows)-sum(1 for r in rows if isinstance(r.get("CLASSID"),str) and r["CLASSID"].strip() and len(r["CLASSID"])<=512)}

def resolve_attributes(layer,geometry_attrs,index):
    if layer not in ATTRIBUTE_TABLES:
        return geometry_attrs
    ref=source_id(geometry_attrs.get("CLASSREF"))
    if ref not in index:
        raise ValueError("missing or ambiguous exact CLASSREF/CLASSID join")
    return index[ref]

def compile_feature(layer,attrs,g,origin,allow_underpass=False):
    def field(name):
        if name not in attrs:raise ValueError("missing source field "+name)
        return attrs[name]
    if layer=="UN_VOL":
        underside=allow_underpass and code(attrs.get("UN_VOL_POR"))=="04"
        if underside:
            # Regional content specification, class 020101: POR 04 base
            # is at the intrados. EX/QE retain their existing interpretation.
            # Do not admit POR 03 (ambiguous base semantics), or use AV.
            if not ogr.GT_HasZ(g.GetGeometryType()):
                raise ValueError("underpass missing surveyed intrados Z")
            extrusion=dict(attrs,UN_VOL_POR="01")
            height,relative=building_extrusion(extrusion)
        else:
            height,relative=building_extrusion(attrs)
        return [shell(p,origin,height,relative=relative,include_underside=underside) for p in polygon_parts(g)]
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

def load_zone(zone_id):
    # Only checked-in engineering selections, not arbitrary paths.
    if zone_id!="colle-aperto-01":
        raise ValueError("unknown detailed reconstruction zone")
    path=Path(__file__).resolve().parents[1]/"data"/"zones"/(zone_id+".json")
    raw=path.read_bytes()
    if not 0<len(raw)<=65536:raise ValueError("zone manifest budget")
    zone=json.loads(raw)
    bounds=zone.get("bounds")
    if (zone.get("schema_version")!=1 or zone.get("id")!=zone_id
            or zone.get("source_crs")!="EPSG:7791" or zone.get("source_member_sha256")!=DBGT
            or zone.get("production_admitted") is not False
            or not isinstance(bounds,list) or len(bounds)!=4
            or not all(type(v) in (int,float) and math.isfinite(v) for v in bounds)):
        raise ValueError("zone identity or bounds mismatch")
    if not 0<bounds[2]-bounds[0]<=250 or not 0<bounds[3]-bounds[1]<=250:
        raise ValueError("detailed zone exceeds initial 250 m axis budget")
    return zone,sha256(raw)


def build(archive,output,bounds,dtm_archive=None,spatial_package=False,zone_id=None,surface_preview=False,gate_preview=False):
    if gate_preview and zone_id!="colle-aperto-01":
        raise ValueError("gate preview requires registered Colle Aperto zone")
    if surface_preview and (zone_id is None or dtm_archive is None):
        raise ValueError('surface preview requires registered zone and DTM')
    zone_binding=None
    if zone_id is not None:
        zone,zone_sha=load_zone(zone_id)
        if tuple(bounds)!=tuple(zone["bounds"]):
            raise ValueError("zone selection differs from registered bounds")
        zone_binding={"id":zone_id,"manifest_sha256":zone_sha,"reconstruction_accepted":False}
    deps=dependency_check()
    if len(bounds)!=4 or not all(math.isfinite(v) for v in bounds):
        raise ValueError("invalid bounds")
    e0,n0,e1,n1=bounds
    if not 0<e1-e0<=1200 or not 0<n1-n0<=1200:
        raise ValueError("inspection window must be <=1200 m per axis")
    if output.exists():raise ValueError("output exists; choose a fresh directory")
    origin=(math.floor((e0+e1)/2),math.floor((n0+n1)/2),0.)
    window=box(*bounds)
    inventory=None
    if zone_binding is not None:
        from geo.zone_landmarks import Inventory
        inventory=Inventory(zone,origin)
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
                table=ATTRIBUTE_TABLES.get(layer)
                index={}
                if table is not None:
                    try:
                        index,join_stats=read_attribute_index(ds,table)
                        stats[layer].update(join_stats)
                    except ValueError as exc:
                        stats[layer]["attribute_join_error"]=str(exc)
                l.SetSpatialFilterRect(*bounds)
                group=[];outline=[];count=selected=accepted=outline_only=0
                modes=Counter();reasons=Counter()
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
                    candidate=None
                    geometry_attrs=attributes(f)
                    if inventory is not None:
                        candidate=inventory.add(layer,fid,shape,g,geometry_attrs,rings)
                    try:
                        attrs=resolve_attributes(layer,geometry_attrs,index)
                        if candidate is not None and table is not None:
                            candidate['resolved_attributes']={k:str(v) if v is not None else None for k,v in attrs.items()}
                        if layer=="UN_VOL":
                            modes[(code(attrs.get("UN_VOL_EX")),code(attrs.get("UN_VOL_POR")))]+=1
                        meshes=compile_feature(table or layer,attrs,g,origin,allow_underpass=zone_binding is not None)
                        if not meshes:raise ValueError("empty compiled feature")
                    except (ValueError,RuntimeError,shapely.errors.GEOSException) as exc:
                        outline_vertices+=sum(len(r) for p in rings for r in p)
                        if outline_vertices>MAX_OUTLINE_VERTICES:raise ValueError("outline budget; reduce bounds")
                        outline.extend(rings);outline_only+=1
                        reasons[str(exc)[:240]]+=1
                        rejected.append({"layer":layer,"fid":fid,"reason":str(exc)[:240],"outline":True})
                        if candidate is not None:
                            candidate["status"]="outline_only"
                            candidate["rejection_reason"]=str(exc)[:240]
                        continue
                    vertices+=sum(len(q.vertices) for q in meshes)
                    triangles+=sum(len(q.triangles) for q in meshes)
                    part_count+=len(meshes)
                    if vertices>MAX_VERTICES or triangles>MAX_TRIANGLES or part_count>MAX_PARTS:
                        raise ValueError("3D inspection budget; reduce bounds")
                    for pi,q in enumerate(meshes):
                        name=f"{layer}-{fid}-{pi}"
                        group.append((name,q))
                        record={"id":name,"layer":layer,"fid":fid,"part":pi,
                                "vertices":len(q.vertices),"triangles":len(q.triangles),
                                "bounds_xz":[min(v[0] for v in q.vertices),min(v[2] for v in q.vertices),
                                             max(v[0] for v in q.vertices),max(v[2] for v in q.vertices)],
                                "height_range":[min(v[1] for v in q.vertices),max(v[1] for v in q.vertices)]}
                        if table is not None:
                            record.update(attribute_table=table,attribute_fid=attrs["_attribute_fid"],
                                          classref=geometry_attrs["CLASSREF"],classid=attrs["CLASSID"])
                        if layer=="UN_VOL":
                            record.update(underpass_intrados_visual_only=zone_binding is not None and code(attrs.get("UN_VOL_POR"))=="04",
                                          extrusion_type=code(attrs.get("UN_VOL_EX")),
                                          portion=code(attrs.get("UN_VOL_POR")),extrusion_value=attrs.get("UN_VOL_QE"))
                        records.append(record)
                        if candidate is not None:candidate["compiled_parts"].append(name)
                    if candidate is not None:candidate["status"]="compiled_coarse_geometry"
                    accepted+=1
                groups[key]=group
                outlines[key]=outline
                stats[layer].update(scanned=count,selected=selected,**{"3d_features":accepted},outline_only=outline_only,
                                    rejection_reason_counts=dict(reasons))
                if layer=="UN_VOL":
                    stats[layer]["extrusion_portion_counts"]=[{"extrusion":a,"portion":b,"count":c} for (a,b),c in sorted(modes.items())]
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
            from geo.dbgt_linear import collect as collect_linear
            print("INSPECT dividing lines and poles",flush=True)
            linear=collect_linear(ds,bounds,origin)
            ds=None
        if not any(groups.values()) and not any(outlines.values()) and not points:
            raise ValueError("no usable source geometry")
        terrain_report=None
        terrain_grid=None
        if dtm_archive is None:
            omissions["terrain"]="not requested in regional-only inspection"
        else:
            from geo.dbgt_terrain import build as build_terrain
            print("INSPECT DTM (numeric alignment hypothesis only)",flush=True)
            terrain,terrain_grid,terrain_report=build_terrain(dtm_archive,bounds,origin,groups,stage)
            groups["terrain"]=terrain
            omissions["terrain"]="unverified registration; independent layer, no road fusion"
            if surface_preview:
                from geo.zone_visual_terrain import build as build_visual_terrain
                groups["terrain"],visual_report=build_visual_terrain(groups,origin,records)
                terrain_report["visual_surface_preview"]=visual_report
                omissions["terrain"]="visual footprint exclusion only; gaps and elevation disagreements unresolved; 2D hillshade remains original"
        omissions["route"]="municipal source unavailable; no route inferred"
        linear_data=(json.dumps(linear,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
        if len(linear_data)>16*1024*1024:raise ValueError("linear evidence file budget")
        (stage/"linear-evidence.json").write_bytes(linear_data)
        spatial=None
        if spatial_package:
            from geo.regional_spatial import pack
            spatial=pack(stage/"stream",groups,origin,source["archive_sha256"],terrain_report)
        write_html(stage/"map.html",groups,points,[],omissions,footprints=outlines,regional_only=True,terrain_grid=terrain_grid,
                   survey_lines=[[[p[0],p[2]] for p in part["local_xyz"]] for row in linear["lines"] for part in row["parts"]],
                   survey_points=[{"p":p["p"],"kind":p["kind"],"id":p["id"]} for p in linear["points"]])
        if any(groups.values()):
            write_glb(stage/"map.glb",groups)
        gate_report=None
        if inventory is not None:
            evidence=inventory.report()
            evidence["zone_manifest_sha256"]=zone_binding["manifest_sha256"]
            raw=(json.dumps(evidence,sort_keys=True,allow_nan=False)+"\n").encode()
            if len(raw)>16*1024*1024:raise ValueError("zone feature evidence byte budget")
            (stage/"zone-features.json").write_bytes(raw)
            zone_binding["feature_inventory_sha256"]=sha256(raw)
            if gate_preview:
                from geo.zone_gate_preview import build as build_gate
                gate_groups,gate_report=build_gate(evidence)
                candidate={k:list(g) for k,g in groups.items()}
                for k,items in gate_groups.items():candidate.setdefault(k,[]).extend(items)
                # Separate GLB only; canonical map and streaming package unchanged.
                write_glb(stage/"map-gate-preview.glb",candidate,part_colors={
                    "gate-facade-candidate":[.49,.46,.39],
                    "gate-hip-roof-candidate":[.52,.27,.15]})
                gate_report["source_inventory_sha256"]=sha256(raw)
                gate_report["preview_glb_sha256"]=sha256((stage/"map-gate-preview.glb").read_bytes())
                (stage/"gate-preview.json").write_text(json.dumps(gate_report,indent=2,sort_keys=True,allow_nan=False)+"\n")
        receipt={"scope":"regional_dbgt_visual_inspection_only","source_member_sha256":DBGT,
                 "source_crs":"EPSG:7791","source_archive_sha256":source["archive_sha256"],
                 "selection_bounds":list(bounds),"origin_east_north_height":list(origin),
                 "source_features":stats,"compiled_parts":records,"rejected_3d_or_source":rejected,
                 "vertices":vertices,"triangles":triangles,"outline_vertices":outline_vertices,
                 "terrain":terrain_report,"spatial_package":spatial,
                 "linear_evidence":{"lines":len(linear["lines"]),"pole_points":len(linear["points"]),
                    "rejected":len(linear["rejected"]),"missing_layers":linear["missing_layers"],"sha256":sha256(linear_data)},
                 "roadside_points":len(points),"omissions":omissions,
                 "overlap_resolution_performed":False,"terrain_road_fusion":False,"municipal_route_used":False,
                 "production_admitted":False,"gameplay_verified":False,"source_rights_reviewed":False,
                 "vertical_datum_verified":False,"geographic_accuracy_verified":False,
                 "artifacts":{p.name:sha256(p.read_bytes()) for p in stage.iterdir() if p.is_file()},**deps}
        if zone_binding is not None:
            receipt["detailed_zone"]=zone_binding
        if gate_report is not None:
            receipt["gate_preview"]=gate_report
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
    selection=p.add_mutually_exclusive_group()
    selection.add_argument("--bounds",type=float,nargs=4,metavar=("E_MIN","N_MIN","E_MAX","N_MAX"))
    selection.add_argument("--zone",choices=("colle-aperto-01",),help="use the frozen detailed reconstruction zone")
    p.add_argument("--dtm-archive",type=Path,help="optional exact pinned original ASC archive")
    p.add_argument("--assume-numeric-alignment",action="store_true",help="opt in to unverified DTM/DBGT registration")
    p.add_argument("--spatial-package",action="store_true",help="also compile bounded visual streaming batches")
    p.add_argument("--surface-preview",action="store_true",help="exclude terrain from surveyed zone footprints for visual inspection only")
    p.add_argument("--gate-preview",action="store_true",help="also export separate provisional source-constrained gate facade GLB")
    a=p.parse_args()
    if bool(a.dtm_archive)!=a.assume_numeric_alignment:
        p.error("--dtm-archive and --assume-numeric-alignment must be supplied together")
    bounds=load_zone(a.zone)[0]["bounds"] if a.zone else a.bounds or DEFAULT_BOUNDS
    r=build(a.dbgt_archive,a.output,bounds,a.dtm_archive,a.spatial_package,zone_id=a.zone,surface_preview=a.surface_preview,gate_preview=a.gate_preview)
    summary={k:r[k] for k in ("scope","source_features","vertices","triangles","outline_vertices","roadside_points","omissions","artifacts","linear_evidence","spatial_package")}
    if "detailed_zone" in r:summary["detailed_zone"]=r["detailed_zone"]
    if r["terrain"] is not None:
        summary["terrain"]={k:v for k,v in r["terrain"].items() if k not in ("tiles","source_members")}
    print(json.dumps(summary,indent=2,sort_keys=True))

if __name__=="__main__":
    main()
