# SPDX-License-Identifier: GPL-3.0-only
"""Summarize real BR-01 compilation, verify original parts and audit AC_VEI seams.
Outputs receipt metadata, not raw coordinates or redistributable geometry.
"""
import argparse
import json
from pathlib import Path
from geo.world_collection import read_part, read_bounded, sha256, DBGT
from geo.road_seams import audit, MAX_PARTS, MAX_INPUT_BYTES

LAYERS=("AC_VEI","AR_STR","AC_PED")

def require(ok,message):
    if not ok:
        raise ValueError(message)

def summarize(root):
    raw=read_bounded(root/"corridor.json",32*1024*1024)
    c=json.loads(raw)
    require(c["route_id"]=="BR-01" and c["source_member_sha256"]==DBGT and
            c["production_admitted"] is False and c["requested_compile"] is True,
            "wrong corridor scope")
    require(set(c["layers"])==set(LAYERS),"unexpected road layers")
    receipt={"schema_version":1,"route_id":"BR-01","corridor_sha256":sha256(raw),
             "source_member_sha256":DBGT,"named_response_sha256":c["named_response_sha256"],
             "junction_response_sha256":c["junction_response_sha256"],
             "layers":{},"seams":{"status":"not_evaluated"},"rideable_world":False,
             "vertical_datum_verified":False,"production_admitted":False}
    selected={k:set(c["layers"][k]["selected_fids"]) for k in LAYERS}
    accounted={k:set() for k in LAYERS}
    parts=[];bytes_total=0;seam_budget=False;all_names=set()
    for k in LAYERS:
        v=c["layers"][k]
        coverage=v["raw_polygon_xy_coverage"]
        receipt["layers"][k]={"selected_features":len(selected[k]),
            "rejected_selection_candidates":len(v["rejected_candidates"]),
            "positive_area_overlaps":len(v["positive_area_overlaps"]),
            "raw_named_path_m":sum(r["projected_path_length_m"] for r in coverage),
            "raw_covered_path_m":sum(r["raw_polygon_xy_covered_length_m"] for r in coverage),
            "raw_uncovered_path_m":sum(r["raw_polygon_xy_uncovered_length_m"] for r in coverage),
            "compiled_features":0,"compiled_parts":0,"rejected_features":[]}
    require(bool(c["road_batches"]),"no compilation batches")
    for b in c["road_batches"]:
        k=b["layer"]
        require(k in LAYERS and type(b["batch"]) is int and b["batch"]>=0,"invalid batch")
        folder=root/"roads"/k/f"batch-{b['batch']:03d}"
        require(b["collection_manifest"]==str((folder/"collection.json").relative_to(root)),"batch path mismatch")
        braw=read_bounded(folder/"collection.json",32*1024*1024)
        require(sha256(braw)==b["collection_sha256"],"batch digest mismatch")
        data=json.loads(braw)
        require(data["source_layer"]==k and data["source_member_sha256"]==DBGT and data["production_admitted"] is False,"batch scope mismatch")
        expected=set(b["requested_fids"])
        require(expected<=selected[k] and not expected&accounted[k],"batch selection mismatch")
        compiled=set()
        row=receipt["layers"][k]
        require(len(data["compiled_parts"])==b["compiled_parts"],"part count mismatch")
        for p in data["compiled_parts"]:
            ident=p["id"]
            require(ident==f"{k}-{p['feature_id']}-{p['part']}" and ident not in all_names,"part identity mismatch")
            all_names.add(ident)
            obj=read_part(folder/ident)
            require(obj["family"]==("road",DBGT,k) and obj["name"]==ident and
                obj["manifest"]["source_feature_id"]==p["feature_id"] and
                sha256(obj["manifest_raw"])==p["manifest_sha256"] and
                sha256(obj["payload"])==p["payload_sha256"],"original part mismatch")
            compiled.add(p["feature_id"])
            row["compiled_parts"]+=1
            if k=="AC_VEI":
                bytes_total+=len(obj["manifest_raw"])+len(obj["payload"])
                if not seam_budget and len(parts)<MAX_PARTS and bytes_total<=MAX_INPUT_BYTES:
                    parts.append(obj)
                else:
                    seam_budget=True
                    parts.clear()
        rejected=data["rejected_features"]
        bad={x["feature_id"] for x in rejected}
        require(not compiled&bad and compiled|bad==expected,"feature accounting mismatch")
        row["compiled_features"]+=len(compiled)
        row["rejected_features"].extend(rejected)
        accounted[k].update(expected)
    require(accounted==selected,"incomplete batch inventory")
    receipt["all_selected_features_compiled"]=all(v["selected_features"]>0 and
        not v["rejected_features"] and not v["rejected_selection_candidates"] for v in receipt["layers"].values())
    if seam_budget:
        receipt["seams"]={"status":"blocked_by_full_selection_budget","input_bytes":bytes_total,
                          "part_limit":MAX_PARTS,"byte_limit":MAX_INPUT_BYTES}
    elif not parts:
        receipt["seams"]={"status":"no_compiled_carriageway"}
    else:
        try:
            result=audit(sorted(parts,key=lambda p:p["name"]))
            receipt["seams"]={"status":"diagnostic_audit_completed",
                "parts":result["parts"],"boundary_segments":result["boundary_segments"],
                "positive_area_overlaps":len(result["positive_area_overlaps"]),
                "point_only_intersections":result["point_only_intersections"],
                "shared_length_by_status_m":result["shared_length_by_status_m"],
                "candidate_adjacency_count":len(result["candidate_adjacency"]),
                "physical_connectivity_verified":False}
        except (ValueError,RuntimeError) as e:
            receipt["seams"]={"status":"audit_failed","error":str(e)}
    return receipt

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("corridor",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    result=summarize(a.corridor)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")
    print(json.dumps(result,sort_keys=True,allow_nan=False))
    return 0 if result["all_selected_features_compiled"] and result["seams"]["status"]=="diagnostic_audit_completed" else 1

if __name__=="__main__":
    raise SystemExit(main())
