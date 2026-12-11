#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the same native road candidate as the Godot game, without GPU.

Report actual physics observations separately from qualification thresholds.
No steering controller, teleportation, source repairs, or claim of gameplay.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

from shapely.geometry import Point
from geo.br01_pedestrian_overlay import road_identity
from geo.br01_route_surface import Surface
from geo.world_collection import read_bounded

TICKS=480
SETTLE=60
HEIGHT_TOL=.02
SCENARIOS=(
    ("stationary_braked_assisted",0.,True,.35,.35),
    ("coast_assisted",2.,True,0.,0.),
    ("coast_unassisted",2.,False,0.,0.),
)


def number(x):
    return type(x) in (int,float) and math.isfinite(x)


def vector(x,n=3):
    return isinstance(x,list) and len(x)==n and all(number(v) for v in x)


def validate_trace(rows,ticks,assist):
    if len(rows)!=ticks+1:
        raise ValueError("incomplete native tick trace")
    for tick,r in enumerate(rows):
        if (r.get("scope")!="jolt_road_candidate" or r.get("tick")!=tick
                or r.get("lean_assist") is not assist or r.get("gameplay_verified") is not False
                or r.get("zontes_admitted") is not False or r.get("pitch_roll_limit") is not False
                or not all(vector(r.get(k)) for k in ("position","linear_velocity","angular_velocity"))
                or not vector(r.get("rotation_xyzw"),4)
                or abs(math.hypot(*r["rotation_xyzw"])-1)>1e-4
                or not all(number(r.get(k)) for k in ("lean_rad","engine_rpm","clutch"))):
            raise ValueError("invalid native chassis sample at tick "+str(tick))
        wheels=r.get("wheels")
        if not isinstance(wheels,list) or len(wheels)!=2:
            raise ValueError("missing wheel state")
        for w in wheels:
            if (w.get("evaluated") is not (tick>0) or type(w.get("contact")) is not bool
                    or not vector(w.get("position")) or not all(number(w.get(k)) for k in
                    ("spin_rad_s","steer_rad","suspension_m","suspension_lambda_nms",
                     "longitudinal_lambda_nms","lateral_lambda_nms"))):
                raise ValueError("invalid wheel state")
            if w["contact"] and (tick==0 or not vector(w.get("point")) or not vector(w.get("normal"))
                    or abs(math.hypot(*w["normal"])-1)>1e-3):
                raise ValueError("invalid wheel contact")


def support_keys(surface,mesh,point):
    x,y,z=point
    p=Point(x,z)
    # Exact XY membership with a bounded vertical comparison; this is
    # geometric corroboration, NOT native Jolt triangle/subshape identity.
    keys={mesh.triangles[int(i)][4] for i in surface.tree.query(p,predicate="intersects")
          if abs(surface.height(int(i),x,z)-y)<=HEIGHT_TOL}
    return sorted(keys)


def analyze(rows,mesh,spawn,speed):
    surface=Surface(mesh)
    first=rows[0]["position"]
    dx,dz=spawn[2:]
    counts=[0,0];unmatched=[0,0];longest=[0,0];missing=[0,0]
    transitions=[[],[]];previous=[None,None]
    samples=rows[SETTLE:]
    if not samples:raise ValueError("no post-settling samples")
    max_lean=0.;min_up=1.;max_offset=0.
    for r in samples:
        x,_,z=r["position"]
        max_offset=max(max_offset,abs((x-first[0])*dz-(z-first[2])*dx))
        max_lean=max(max_lean,abs(r["lean_rad"]))
        qx,_,qz,_=r["rotation_xyzw"]
        min_up=min(min_up,1-2*(qx*qx+qz*qz))
        for i,w in enumerate(r["wheels"]):
            if not w["contact"]:
                missing[i]+=1;longest[i]=max(longest[i],missing[i]);previous[i]=None
                continue
            counts[i]+=1;missing[i]=0
            keys=support_keys(surface,mesh,w["point"])
            if not keys:unmatched[i]+=1
            if len(keys)==1:
                k=keys[0]
                if previous[i] is not None and previous[i]!=k:
                    transitions[i].append({"tick":r["tick"],"from_source_part_index":previous[i],
                                           "to_source_part_index":k})
                previous[i]=k
            else:
                previous[i]=None
    end=rows[-1]["position"]
    forward=(end[0]-first[0])*dx+(end[2]-first[2])*dz
    distance=math.hypot(end[0]-first[0],end[2]-first[2])
    coverage=[c/len(samples) for c in counts]
    gates={"both_wheel_contact_fraction_at_least_90_percent":min(coverage)>=.90,
           "upright_approximately_within_30_degrees":min_up>=math.cos(math.pi/6),
           "lateral_deviation_at_most_half_metre":max_offset<=.5,
           "motion_target":distance<=.5 if speed==0 else forward>=1.}
    return {"ticks":rows[-1]["tick"],"post_settle_samples":len(samples),
            "wheel_contact_fraction":coverage,"longest_contact_loss_ticks":longest,
            "unmatched_contact_points":unmatched,"contact_height_comparison_tolerance_m":HEIGHT_TOL,
            "geometrically_correlated_source_part_transitions":transitions,
            "native_seam_identity_verified":False,"max_abs_lean_rad":max_lean,
            "min_chassis_up_y":min_up,"max_lateral_offset_m":max_offset,
            "forward_displacement_m":forward,"horizontal_displacement_m":distance,
            "final_speed_m_s":math.hypot(rows[-1]["linear_velocity"][0],rows[-1]["linear_velocity"][2]),
            "experimental_gates":gates,"candidate_motion_passed":all(gates.values())}


def run(road,exe,out):
    m,mesh=road_identity(road)
    spawn=m["spawn"]
    if not vector(spawn,4) or not math.isclose(math.hypot(*spawn[2:]),1,abs_tol=1e-5):
        raise ValueError("invalid authenticated spawn")
    out.mkdir(parents=True,exist_ok=False)
    report={"scope":"br01_native_road_motion_diagnostic","road_payload_sha256":m["payload_sha256"],
            "executable_sha256":hashlib.sha256(exe.read_bytes()).hexdigest(),
            "road_spawn":spawn,"tick_rate_hz":240,"settling_ticks":SETTLE,
            "scenarios":[],"production_admitted":False,"gameplay_verified":False,
            "geographic_accuracy_verified":False,"terrain_collision_enabled":False}
    for name,speed,assist,front,rear in SCENARIOS:
        row={"name":name,"initial_speed_m_s":speed,"lean_assist":assist,
             "front_brake":front,"rear_brake":rear,"execution_passed":False}
        try:
            argv=[str(exe.resolve()),str((road/"mesh.brmesh").resolve()),str(TICKS),str(speed),
                  "0","0",str(front),str(rear),"0","0",
                  "--road-spawn="+",".join(map(str,spawn)),"--every-tick"]
            if assist:argv.append("--lean-assist")
            p=subprocess.run(argv,capture_output=True,timeout=60)
            (out/(name+".stderr.txt")).write_bytes(p.stderr)
            if len(p.stdout)>8*1024*1024:raise ValueError("trace budget exceeded")
            (out/(name+".jsonl")).write_bytes(p.stdout)
            row["native_exit"]=p.returncode
            if p.returncode!=0:raise ValueError("native execution rejected")
            rows=[json.loads(line) for line in p.stdout.splitlines()]
            validate_trace(rows,TICKS,assist)
            row.update(analyze(rows,mesh,spawn,speed))
            row["execution_passed"]=True
        except (OSError,ValueError,KeyError,TypeError,subprocess.TimeoutExpired) as exc:
            row["error"]=str(exc)
        report["scenarios"].append(row)
    report["execution_passed"]=all(r["execution_passed"] for r in report["scenarios"])
    report["all_experimental_motion_gates_passed"]=all(r.get("candidate_motion_passed") is True for r in report["scenarios"])
    with (out/"report.json").open("x") as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write("\n")
    print(json.dumps(report,allow_nan=False))
    # A physical failure is useful diagnostic evidence. CI checks the trace
    # contract; report fields separately expose failed motion gates.
    return 0 if report["execution_passed"] else 1


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("road",type=Path)
    p.add_argument("executable",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    return run(a.road,a.executable,a.output)


if __name__=="__main__":
    sys.exit(main())
