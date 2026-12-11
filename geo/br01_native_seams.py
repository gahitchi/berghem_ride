# SPDX-License-Identifier: GPL-3.0-only
"""Select and traverse surveyed road seams without inventing road geometry.

A seam candidate is tested on the actual serialized regional road mesh.
No snapping, gap filling, road-level inference, or production admission.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

from shapely import union_all, prepare
from shapely.geometry import LineString, Point
from geo.br01_native_motion import analyze, validate_trace
from geo.br01_pedestrian_overlay import road_identity
from geo.br01_route_surface import Surface, audit_route
from geo.world_collection import read_bounded, DBGT
from geo.world_mesh import sha256

MAX_SEAMS=100000
MAX_CHECKS=4096
MAX_RUNS=8
TICKS=480
SPEED=2.
WHEELBASE=1.355


def unique_height(surface,p):
    values=surface.heights(Point(p))
    if not values or max(values)-min(values)>.001:
        return None
    return sum(values)/len(values)


def source_at(surface,mesh,p):
    return {mesh.triangles[int(i)][4] for i in surface.tree.query(Point(p),predicate="intersects")}


def choose(mesh,manifest,seams,limit=MAX_RUNS):
    if not 1<=limit<=MAX_RUNS:raise ValueError("seam run budget")
    parts=manifest["parts"]
    ids=[p["id"] for p in parts]
    if len(set(ids))!=len(ids) or not ids:raise ValueError("invalid road parts")
    by_id={name:i for i,name in enumerate(ids)}
    if any(t[4]>=len(ids) for t in mesh.triangles):raise ValueError("invalid triangle source identity")
    surface=Surface(mesh)
    union=union_all(surface.polygons)
    prepare(union)
    rows=seams["seam_segments"]
    if not isinstance(rows,list) or len(rows)>MAX_SEAMS:raise ValueError("seam inventory budget")
    eligible=[r for r in rows if r["a"] in by_id and r["b"] in by_id
              and r["status"] in ("exact_candidate","within_numerical_budget")
              and r["shared_length_m"]>=.7]
    eligible.sort(key=lambda r:(-r["shared_length_m"],r["a"],r["b"],r["a_ring"],r["a_segment"],r["b_ring"],r["b_segment"]))
    selected=[];tested=0;pairs=set();reasons={}
    def reject(k):reasons[k]=reasons.get(k,0)+1
    for row in eligible:
        pair=tuple(sorted((row["a"],row["b"])))
        if pair in pairs:continue
        a,b=row["local_xz"]
        ux,uz=b[0]-a[0],b[1]-a[1]
        length=math.hypot(ux,uz)
        if length<.7:continue
        nx,nz=-uz/length,ux/length
        # The rear wheel begins 2.2 m before the target seam; the front
        # wheel begins ~0.845 m before it, after the settling window at 2 m/s.
        for fraction in (.5,.25,.75):
            p=(a[0]+fraction*ux,a[1]+fraction*uz)
            for sign in (1.,-1.):
                dx,dz=sign*nx,sign*nz
                for angle in (0.,math.pi/6,-math.pi/6):
                    if tested>=MAX_CHECKS:
                        return selected,{"eligible_segments":len(eligible),"tested":tested,"rejections":reasons,"search_budget_reached":True}
                    tested+=1
                    vx=dx*math.cos(angle)-dz*math.sin(angle)
                    vz=dx*math.sin(angle)+dz*math.cos(angle)
                    x,z=p[0]-2.2*vx,p[1]-2.2*vz
                    def at(s):return (x+s*vx,z+s*vz)
                    before=source_at(surface,mesh,at(0.))
                    after=source_at(surface,mesh,at(3.))
                    expected={by_id[row["a"]],by_id[row["b"]]}
                    if len(before)!=1 or len(after)!=1 or before|after!=expected:
                        reject("source_identity");continue
                    if source_at(surface,mesh,at(WHEELBASE))!=before:
                        reject("front_spawn_identity");continue
                    corridor=[at(-2.),at(8.)]
                    if not union.covers(LineString(corridor).buffer(.35)):
                        reject("corridor_coverage");continue
                    yr=unique_height(surface,at(0.));yf=unique_height(surface,at(WHEELBASE))
                    if yr is None or yf is None or abs(yf-yr)/WHEELBASE>.25:
                        reject("spawn_grade");continue
                    audit=audit_route(mesh,corridor)
                    # Tiny interval splits can result from floating-point
                    # intersection arithmetic. Report them, never fill them.
                    totals=audit["interval_totals_m"]
                    if totals["gap"]>1e-8 or totals["ambiguous_height"]>1e-8 or audit["height_jumps"]:
                        reject("centerline_discontinuity");continue
                    if audit["max_abs_grade"] is None or audit["max_abs_grade"]>.25:
                        reject("corridor_grade");continue
                    selected.append({"spawn":[x,z,vx,vz],"source_pair":list(pair),
                        "from_source_part_index":next(iter(before)),"to_source_part_index":next(iter(after)),
                        "seam_local_xz":row["local_xz"],"seam_status":row["status"],
                        "shared_length_m":row["shared_length_m"],"corridor_length_m":10.,
                        "centerline_audit":audit})
                    pairs.add(pair)
                    break
                if pair in pairs:break
            if pair in pairs:break
        if len(selected)>=limit:break
    return selected,{"eligible_segments":len(eligible),"tested":tested,"rejections":reasons,"search_budget_reached":False}


def run_case(exe,road,mesh,candidate,out,index):
    spawn=candidate["spawn"]
    p=subprocess.run([str(exe.resolve()),str((road/"mesh.brmesh").resolve()),str(TICKS),str(SPEED),
                      "0","0","0","0","0","0","--road-spawn="+",".join(map(str,spawn)),
                      "--every-tick","--lean-assist"],capture_output=True,timeout=60)
    prefix=out/f"seam-{index:02d}"
    prefix.with_suffix(".stderr.txt").write_bytes(p.stderr)
    if len(p.stdout)>8*1024*1024:raise ValueError("native seam trace budget")
    prefix.with_suffix(".jsonl").write_bytes(p.stdout)
    if p.returncode!=0:raise ValueError("native seam execution rejected")
    rows=[json.loads(line) for line in p.stdout.splitlines()]
    validate_trace(rows,TICKS,True)
    result=analyze(rows,mesh,spawn,SPEED,True)
    a,b=candidate["from_source_part_index"],candidate["to_source_part_index"]
    observed=[any(t["from_source_part_index"]==a and t["to_source_part_index"]==b
                  for t in wheel) for wheel in result["native_source_part_transitions"]]
    result["experimental_gates"]["both_wheels_cross_target_source_seam"]=all(observed)
    result["candidate_motion_passed"]=all(result["experimental_gates"].values())
    return {"candidate":candidate,"execution_passed":True,"target_transition_observed":observed,**result}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("road",type=Path)
    p.add_argument("executable",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--limit",type=int,default=MAX_RUNS)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    report={"scope":"br01_native_regional_seam_traversal","production_admitted":False,
            "gameplay_verified":False,"entire_network_verified":False,"scenarios":[]}
    try:
        m,mesh=road_identity(a.road)
        raw=read_bounded(a.road/"seam-audit.json",64*1024*1024)
        seams=json.loads(raw)
        if (m.get("selection_method")!="regional_source_seam_component"
                or sha256(raw)!=m["source_seam_audit_sha256"]
                or seams.get("source_member_sha256")!=DBGT
                or seams.get("origin_east_north_height")!=list(mesh.origin)):
            raise ValueError("seam receipt identity mismatch")
        report.update(road_payload_sha256=m["payload_sha256"],seam_audit_sha256=sha256(raw),
                      executable_sha256=hashlib.sha256(a.executable.read_bytes()).hexdigest())
        candidates,search=choose(mesh,m,seams,a.limit)
        report["search"]=search
        for i,c in enumerate(candidates):
            try:r=run_case(a.executable,a.road,mesh,c,a.output,i)
            except (OSError,ValueError,TypeError,KeyError,RuntimeError,subprocess.TimeoutExpired) as e:
                r={"candidate":c,"execution_passed":False,"error":str(e)}
            report["scenarios"].append(r)
        report["execution_passed"]=bool(candidates) and all(r["execution_passed"] for r in report["scenarios"])
        report["both_wheel_crossings_passed"]=sum(r.get("candidate_motion_passed") is True for r in report["scenarios"])
        report["physical_seam_candidates_tested"]=len(candidates)
    except (OSError,ValueError,TypeError,KeyError,RuntimeError) as e:
        report.update(execution_passed=False,error=str(e))
    (a.output/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="scenarios"},allow_nan=False))
    return 0 if report["execution_passed"] else 1


if __name__=="__main__":
    sys.exit(main())
