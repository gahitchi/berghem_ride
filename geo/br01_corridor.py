# SPDX-License-Identifier: GPL-3.0-only
"""BR-01 source-driven selection and bounded road compilation.
Named paths are selection geometry, not a certified riding alignment.
"""
import argparse
import json
import math
from pathlib import Path
import shutil
import tempfile
import shapely
from shapely.geometry import LineString
from shapely.strtree import STRtree
from osgeo import gdal,osr
from geo.archive import digest,extract
from geo.cross_reference import PIN_DBGT,srs
from geo.road_surfaces import transform
from geo.road_mesh import compile_layer,dependency_check
from geo.route_topology import audit
from geo.ordered_profile import SECTION_ORDER,section_path
from geo.san_vigilio import PRIMARY,TARGETS,normalize,path_metrics
from geo.world_collection import read_bounded,sha256

MAX_SOURCE_JSON=16*1024*1024
MAX_FEATURE_SCAN=20000
MAX_SELECTED=2048
MAX_VERTICES=500000
MAX_PATHS=1024
BATCH=64
LAYERS=("AC_VEI","AR_STR","AC_PED")

def read_json(path):
    raw=read_bounded(Path(path),MAX_SOURCE_JSON)
    return json.loads(raw),sha256(raw)

def route_paths(named,local):
    topo=audit(named,local)
    middle=topo.get("ordered_middle_candidate")
    if not middle or tuple(s["street"] for s in middle["sections"])!=SECTION_ORDER:
        raise ValueError("ordered BR-01 middle unavailable")
    if not middle["sections"][0]["entire_street_traversed"]:
        raise ValueError("entire Mura requirement not met")
    rows=[];count=0
    for f in named["features"]:
        a=f["attributes"];key=TARGETS.get(normalize(a["toponimo"]))
        if key not in (*PRIMARY,"via_al_castello"):continue
        for i,path in enumerate(f["geometry"]["paths"]):
            path_metrics(path)
            count+=len(path)
            if count>MAX_VERTICES or len(rows)>=MAX_PATHS:raise ValueError("route path budget")
            rows.append(dict(street=key,objectid=a["OBJECTID"],path_index=i,
                source_xy=[[p[0],p[1]] for p in path],role="entire_named_source_path"))
    for s in middle["sections"]:
        if s["street"]=="largo_colle_aperto":
            rows.append(dict(street=s["street"],source_xy=section_path(s),role="exact_connector",
                source_edges=s["edges"]))
    if set(PRIMARY)-{r["street"] for r in rows}:raise ValueError("primary path missing")
    if not any(r["street"]=="largo_colle_aperto" for r in rows):raise ValueError("connector missing")
    return rows,middle

def projected_paths(rows):
    tr=transform()
    result=[]
    for row in rows:
        pts=[tuple(tr.TransformPoint(x,y)[:2]) for x,y in row["source_xy"]]
        if not all(math.isfinite(x) for p in pts for x in p):raise ValueError("nonfinite projected route")
        line=LineString(pts)
        if line.is_empty or line.length<=0 or not line.is_valid:raise ValueError("invalid projected path")
        result.append((row,line))
    return result

def get_layer(ds,name):
    layer=ds.GetLayerByName(name)
    if layer is None:raise ValueError("source layer unavailable: "+name)
    ref=layer.GetSpatialRef()
    if ref is None:raise ValueError("source layer CRS missing")
    ref=ref.Clone();ref.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    if not ref.IsSame(srs(7791)):raise ValueError("unexpected source CRS")
    return layer

def select(layer,paths,radius):
    # Whole source polygons, never clipped to an approximate road centerline.
    corridor=shapely.union_all([line.buffer(radius,quad_segs=8) for _,line in paths])
    if not corridor.is_valid or corridor.is_empty or corridor.area>10_000_000:
        raise ValueError("corridor extent/area budget")
    layer.SetSpatialFilterRect(*corridor.bounds)
    selected=[];rejected=[];footprints=[];scanned=0;vertices=0
    try:
        for f in layer:
            scanned+=1
            if scanned>MAX_FEATURE_SCAN:raise ValueError("candidate feature budget")
            fid=f.GetFID()
            if fid<0:raise ValueError("invalid source FID")
            g=f.GetGeometryRef()
            if g is None or g.IsEmpty():
                rejected.append(dict(fid=fid,reason="empty_candidate_geometry"));continue
            flat=g.Clone();flat.FlattenTo2D()
            try:
                shape=shapely.from_wkb(bytes(flat.ExportToWkb()))
                if shape.geom_type not in ("Polygon","MultiPolygon") or not shape.is_valid or shape.is_empty:
                    raise ValueError("invalid polygonal candidate")
                vertices+=int(shapely.get_num_coordinates(shape))
                if vertices>MAX_VERTICES:raise RuntimeError("candidate vertex budget")
                if not corridor.intersects(shape):continue
            except (ValueError,shapely.errors.GEOSException) as e:
                rejected.append(dict(fid=fid,reason=str(e)));continue
            if len(selected)>=MAX_SELECTED:raise ValueError("selected feature budget")
            selected.append(fid);footprints.append(shape)
    finally:
        layer.SetSpatialFilter(None)
    if len(set(selected))!=len(selected):raise ValueError("duplicate source FID")
    union=shapely.union_all(footprints)
    coverage=[]
    for row,line in paths:
        covered=line.intersection(union).length
        coverage.append(dict(street=row["street"],objectid=row.get("objectid"),
            path_index=row.get("path_index"),role=row["role"],
            projected_path_length_m=line.length,
            raw_polygon_xy_covered_length_m=covered,
            raw_polygon_xy_uncovered_length_m=max(0.,line.length-covered)))
    # Detect overlaps across the entire selection, including different batches.
    tree=STRtree(footprints);overlaps=[];pairs=0
    for i,g in enumerate(footprints):
        for j0 in tree.query(g):
            j=int(j0)
            if j<=i:continue
            pairs+=1
            if pairs>200000:raise ValueError("overlap pair budget")
            area=g.intersection(footprints[j]).area
            if area>0:overlaps.append(dict(a=selected[i],b=selected[j],area_m2=area,level="unresolved"))
    return dict(scanned_features=scanned,selected_fids=sorted(selected),
        rejected_candidates=rejected,raw_polygon_xy_coverage=coverage,
        positive_area_overlaps=overlaps,selection_buffer_m=radius,
        projected_selection_bounds=list(corridor.bounds),selection_area_m2=corridor.area)

def plan(named,local,gpkg,radius):
    dependencies=dependency_check()
    if type(radius) not in (int,float) or not math.isfinite(radius) or not 5<=radius<=100:
        raise ValueError("selection buffer must be 5–100 m")
    if digest(gpkg)!=PIN_DBGT:raise ValueError("DBGT member checksum mismatch")
    rows,middle=route_paths(named,local)
    paths=projected_paths(rows)
    ds=gdal.OpenEx(str(gpkg),gdal.OF_VECTOR|gdal.OF_READONLY,allowed_drivers=["GPKG"])
    if ds is None:raise ValueError("DBGT source unavailable")
    layers={name:select(get_layer(ds,name),paths,radius) for name in LAYERS}
    ds=None
    return dict(schema_version=1,route_id="BR-01",source_member_sha256=PIN_DBGT,
        named_source_crs="EPSG:32632",road_selection_crs="EPSG:7791",
        horizontal_projection_only=True,vertical_datum_verified=False,
        whole_named_paths=rows,ordered_middle=middle,
        projected_paths=[dict(street=r["street"],objectid=r.get("objectid"),
            path_index=r.get("path_index"),role=r["role"],xy=[list(p) for p in line.coords]) for r,line in paths],
        layers=layers,lower_funicular_start_resolved=False,san_vigilio_end_resolved=False,
        route_fully_defined=False,physical_connectivity_verified=False,
        all_cavagnis_source_paths_selected=True,all_mura_source_paths_selected=True,
        terrain_grid_selection=None,terrain_grid_selection_blocker="DTM horizontal CRS unresolved; no implicit transform",
        geometry_compiled=False,production_admitted=False,**dependencies)

def build(named_path,local_path,archive,output,radius,compile_roads):
    named,named_sha=read_json(named_path);local,local_sha=read_json(local_path)
    output=Path(output);output.parent.mkdir(parents=True,exist_ok=True)
    output.mkdir()
    try:
        if shutil.disk_usage(output.parent).free<1024*1024*1024:
            raise ValueError("insufficient free disk for bounded source extraction")
        with tempfile.TemporaryDirectory(dir=output.parent) as temp:
            gpkg=Path(temp)/"dbgt.gpkg"
            source=extract(archive,"dbgt.gpkg",gpkg,max_bytes=768*1024*1024)
            if source["sha256"]!=PIN_DBGT:raise ValueError("DBGT member changed")
            receipt=plan(named,local,gpkg,radius)
            receipt.update(named_response_sha256=named_sha,junction_response_sha256=local_sha,
                archive_sha256=source["archive_sha256"])
            batches=[]
            if compile_roads:
                for name,row in receipt["layers"].items():
                    fids=row["selected_fids"]
                    for n in range(0,len(fids),BATCH):
                        chunk=fids[n:n+BATCH]
                        folder=output/"roads"/name/f"batch-{n//BATCH:03d}"
                        r=compile_layer(gpkg,name,folder,fids=chunk)
                        accounted={p["feature_id"] for p in r["compiled_parts"]}|{p["feature_id"] for p in r["rejected_features"]}
                        if accounted!=set(chunk):raise ValueError("compiler feature accounting mismatch")
                        batches.append(dict(layer=name,batch=n//BATCH,requested_fids=chunk,
                            compiled_parts=len(r["compiled_parts"]),rejected_features=r["rejected_features"],
                            collection_manifest=str((folder/"collection.json").relative_to(output)),
                            collection_sha256=digest(folder/"collection.json"),
                            selection_complete=r["selection_complete"]))
                receipt["geometry_compiled"]=any(b["compiled_parts"] for b in batches)
            receipt["road_batches"]=batches
            receipt["requested_compile"]=compile_roads
            receipt["all_selected_features_compiled"]=bool(batches) and all(b["selection_complete"] for b in batches) and all(
                row["selected_fids"] and not row["rejected_candidates"] for row in receipt["layers"].values())
            receipt["cross_layer_composition_allowed"]=False
            receipt["terrain_road_fusion"]=False
            receipt["rideable_world"]=False
        (output/"corridor.json").write_text(json.dumps(receipt,sort_keys=True,indent=2,allow_nan=False)+"\n")
        return receipt
    except BaseException:
        shutil.rmtree(output);raise

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--named",type=Path,required=True)
    p.add_argument("--junction",type=Path,required=True)
    p.add_argument("--dbgt-archive",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--buffer-m",type=float,default=40.)
    p.add_argument("--compile-roads",action="store_true")
    a=p.parse_args()
    r=build(a.named,a.junction,a.dbgt_archive,a.output,a.buffer_m,a.compile_roads)
    print(json.dumps(dict(route_id=r["route_id"],ordered_middle_m=r["ordered_middle"]["subtotal_horizontal_m"],
        selected_fids={k:len(v["selected_fids"]) for k,v in r["layers"].items()},
        road_batches=len(r["road_batches"]),all_selected_features_compiled=r["all_selected_features_compiled"],
        route_fully_defined=False,production_admitted=False),sort_keys=True,allow_nan=False))
    return 0 if not a.compile_roads or r["all_selected_features_compiled"] else 1
if __name__=="__main__":raise SystemExit(main())
