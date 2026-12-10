# SPDX-License-Identifier: GPL-3.0-only
"""Compile a bounded, source-selected BR-01 inspection patch without inventing road geometry."""
import argparse
import json
import math
from pathlib import Path
import tempfile
import shutil
import shapely
from shapely.geometry import LineString
from shapely.ops import substring

def window(points,start,length):
    if not math.isfinite(start) or not math.isfinite(length) or start<0 or not 1<=length<=500:
        raise ValueError("invalid projected chainage window")
    line=LineString(points)
    if line.is_empty or not line.is_valid or not math.isfinite(line.length) or start+length>line.length:
        raise ValueError("window outside original path")
    part=substring(line,start,start+length)
    if part.geom_type!="LineString" or abs(part.length-length)>1e-6:
        raise ValueError("invalid chainage slice")
    return part

def self_test():
    line=window([(0,0),(50,0),(50,50)],25,50)
    assert list(line.coords)==[(25.,0.),(50.,0.),(50.,25.)]
    for start,length in [(-1,5),(95,10),(0,0),(0,float("nan"))]:
        try:
            window([(0,0),(100,0)],start,length)
        except ValueError:
            continue
        raise AssertionError("invalid window accepted")
    print(json.dumps({"scope":"synthetic_chainage_window","passed":True}))

def build(named_path,junction_path,archive,output,start,length,radius):
    from osgeo import gdal
    from geo.br01_corridor import read_json,route_paths,projected_paths,get_layer,select
    from geo.ordered_profile import section_path
    from geo.road_mesh import compile_layer,dependency_check
    from geo.archive import extract
    from geo.cross_reference import PIN_DBGT
    from geo.world_collection import assemble,read_part,sha256,MAX_MESHES
    from geo.road_seams import audit
    dependencies=dependency_check()
    if not math.isfinite(radius) or not 5<=radius<=40:
        raise ValueError("invalid preview search buffer")
    named,named_sha=read_json(named_path)
    local,junction_sha=read_json(junction_path)
    _,middle=route_paths(named,local)
    section=middle["sections"][0]
    if section["street"]!="viale_delle_mura" or not section["entire_street_traversed"]:
        raise ValueError("verified named Mura chain required")
    _,line=projected_paths([{"source_xy":section_path(section)}])[0]
    selection_line=window(list(line.coords),start,length)
    output=Path(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    if shutil.disk_usage(output.parent).free<1024*1024*1024:
        raise ValueError("insufficient free disk")
    output.mkdir()
    receipt={"schema_version":1,"scope":"br01_road_preview","route_id":"BR-01",
        "street":section["street"],"chainage_reference":"projected named Mura path from ordered middle entrance",
        "chainage_start_m":start,"chainage_end_m":start+length,"search_buffer_m":radius,
        "named_response_sha256":named_sha,"junction_response_sha256":junction_sha,
        "source_member_sha256":PIN_DBGT,"source_crs":"EPSG:7791",
        "collection_available":False,"status":"incomplete","production_admitted":False,
        "rideable_world":False,"vertical_datum_verified":False,"geographic_accuracy_verified":False,
        "terrain_road_fusion":False,"source_rights_reviewed":False,**dependencies}
    try:
        with tempfile.TemporaryDirectory(dir=output.parent) as temp:
            gpkg=Path(temp)/"dbgt.gpkg"
            source=extract(archive,"dbgt.gpkg",gpkg,max_bytes=768*1024*1024)
            if source["sha256"]!=PIN_DBGT:
                raise ValueError("pinned DBGT member changed")
            receipt["archive_sha256"]=source["archive_sha256"]
            ds=gdal.OpenEx(str(gpkg),gdal.OF_VECTOR|gdal.OF_READONLY,allowed_drivers=["GPKG"])
            if ds is None:
                raise ValueError("DBGT source unavailable")
            row={"street":section["street"],"role":"preview_selection_only"}
            selected=select(get_layer(ds,"AC_VEI"),[(row,selection_line)],radius)
            ds=None
            fids=selected["selected_fids"]
            receipt.update(selected_features=len(fids),selected_fids=fids,
                rejected_selection_candidates=selected["rejected_candidates"],
                raw_xy_coverage=selected["raw_polygon_xy_coverage"],
                positive_area_overlaps=selected["positive_area_overlaps"])
            if not fids or len(fids)>MAX_MESHES:
                raise ValueError("preview feature count outside bounded collection budget")
            compiled=compile_layer(gpkg,"AC_VEI",output/"originals",fids=fids)
            parts=compiled["compiled_parts"]
            rejected=compiled["rejected_features"]
            receipt.update(compiled_parts=len(parts),rejected_features=rejected)
            accounted={p["feature_id"] for p in parts}|{p["feature_id"] for p in rejected}
            if accounted!=set(fids):
                raise ValueError("incomplete preview feature accounting")
            if not parts or len(parts)>MAX_MESHES or rejected or selected["rejected_candidates"]:
                raise ValueError("preview has rejected or excessive source parts; no incomplete collection published")
            directories=[];objects=[]
            for p in parts:
                ident=p["id"]
                if ident!=f"AC_VEI-{p['feature_id']}-{p['part']}":
                    raise ValueError("unexpected part identity")
                path=output/"originals"/ident
                obj=read_part(path)
                if obj["name"]!=ident or sha256(obj["manifest_raw"])!=p["manifest_sha256"] or sha256(obj["payload"])!=p["payload_sha256"]:
                    raise ValueError("preview part digest mismatch")
                directories.append(path);objects.append(obj)
            seam=audit(sorted(objects,key=lambda p:p["name"]))
            receipt["seam_diagnostic"]={"boundary_segments":seam["boundary_segments"],
                "shared_length_by_status_m":seam["shared_length_by_status_m"],
                "candidate_adjacency_count":len(seam["candidate_adjacency"]),
                "overlap_pairs":len(seam["positive_area_overlaps"])}
            if selected["positive_area_overlaps"] or seam["positive_area_overlaps"]:
                raise ValueError("unresolved overlapping source roads; no collection published")
            # No snapping, clipping, deletion of disagreeing polygons or synthetic infill.
            collection=assemble(directories,output/"collection")
            receipt.update(collection_available=True,status="diagnostic_collection_created",
                collection_manifest_sha256=sha256((output/"collection"/"collection.json").read_bytes()),
                collection_parts=len(collection["parts"]),vertices=collection["vertices"],
                triangles=collection["triangles"],collection_checks=collection["checks"])
    except (OSError,ValueError,RuntimeError,shapely.errors.GEOSException) as e:
        receipt.update(status="blocked",error=str(e))
    (output/"preview-receipt.json").write_text(json.dumps(receipt,sort_keys=True,indent=2,allow_nan=False)+"\n")
    return receipt

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    p.add_argument("--named",type=Path)
    p.add_argument("--junction",type=Path)
    p.add_argument("--dbgt-archive",type=Path)
    p.add_argument("--output",type=Path)
    p.add_argument("--start-m",type=float,default=0)
    p.add_argument("--length-m",type=float,default=200)
    p.add_argument("--buffer-m",type=float,default=10)
    a=p.parse_args()
    if a.self_test:
        self_test()
        return 0
    if not all((a.named,a.junction,a.dbgt_archive,a.output)):
        p.error("named, junction, dbgt-archive and output required")
    r=build(a.named,a.junction,a.dbgt_archive,a.output,a.start_m,a.length_m,a.buffer_m)
    print(json.dumps(r,sort_keys=True,allow_nan=False))
    return 0 if r["collection_available"] else 1

if __name__=="__main__":
    raise SystemExit(main())
