#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise the same native road candidate as the Godot game, without GPU.

Report actual physics observations separately from qualification thresholds.
Optional bounded route following sends ordinary controls only; no teleportation,
source repairs, or claim of gameplay.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

from shapely.geometry import Point, LineString
from shapely import union_all
from geo.br01_pedestrian_overlay import road_identity
from geo.br01_route_surface import Surface
from geo.world_mesh import Mesh, encode, decode, sha256, publish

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


def analyze(rows,mesh,spawn,speed,require_native_identity=False):
    surface=Surface(mesh)
    first=rows[0]["position"]
    dx,dz=spawn[2:]
    counts=[0,0];unmatched=[0,0];longest=[0,0];missing=[0,0]
    transitions=[[],[]];previous=[None,None]
    native_transitions=[[],[]];native_previous=[None,None];native_observations=[0,0]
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
                missing[i]+=1;longest[i]=max(longest[i],missing[i]);previous[i]=None;native_previous[i]=None
                continue
            counts[i]+=1;missing[i]=0
            if require_native_identity:
                index=w.get("contact_triangle")
                if w.get("contact_surface")!=1 or type(index) is not int or not 0<=index<len(mesh.triangles):
                    raise ValueError("invalid native road contact triangle")
                native_observations[i]+=1
                source=mesh.triangles[index][4]
                old=native_previous[i]
                if old is not None and old[1]!=source:
                    native_transitions[i].append({"tick":r["tick"],"from_triangle":old[0],"to_triangle":index,
                        "from_source_part_index":old[1],"to_source_part_index":source})
                native_previous[i]=(index,source)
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
            "native_seam_identity_verified":require_native_identity and any(native_transitions),
            "native_contact_identity_observations":native_observations,
            "native_source_part_transitions":native_transitions,
            "max_abs_lean_rad":max_lean,
            "min_chassis_up_y":min_up,"max_lateral_offset_m":max_offset,
            "forward_displacement_m":forward,"horizontal_displacement_m":distance,
            "final_speed_m_s":math.hypot(rows[-1]["linear_velocity"][0],rows[-1]["linear_velocity"][2]),
            "experimental_gates":gates,"candidate_motion_passed":all(gates.values())}


def fixture_payload():
    # Separate local engineering surface; no DBGT identity or CRS.
    vertices=[];triangles=[]
    for part,(a,b) in enumerate(((-10.,2.),(2.,40.))):
        i=len(vertices)
        vertices.extend([(a,0.,-5.,i),(a,0.,5.,i+1),(b,0.,-5.,i+2),(b,0.,5.,i+3)])
        triangles.extend([(i,i+1,i+2,0,part),(i+2,i+1,i+3,0,part)])
    return encode(Mesh((0.,0.,0.),tuple(vertices),tuple(triangles)))


def analyze_powered(rows,mesh,spawn,require_native_identity=False,brake_tick=None):
    r=analyze(rows,mesh,spawn,2.,require_native_identity)
    for row in rows:
        i=row.get("ignition")
        if (not isinstance(i,dict) or not all(type(i.get(k)) is bool for k in
                ("firing","starter_active","starter_interlocked")) or not number(i.get("battery_v"))):
            raise ValueError("invalid ignition telemetry")
    firing=[row["tick"] for row in rows[:481] if row["ignition"]["firing"]]
    starter=[row["tick"] for row in rows[:481] if row["ignition"]["starter_active"]]
    def speed(row):return math.hypot(row["linear_velocity"][0],row["linear_velocity"][2])
    if brake_tick is None:brake_tick=len(rows)-1-240
    if not 600<=brake_tick<len(rows)-1:raise ValueError("invalid braking onset")
    a,b=rows[600]["position"],rows[brake_tick]["position"]
    forward=(b[0]-a[0])*spawn[2]+(b[2]-a[2])*spawn[3]
    before=speed(rows[brake_tick]);after=speed(rows[-1])
    gates={k:v for k,v in r["experimental_gates"].items() if k!="motion_target"}
    gates.update(starter_observed=bool(starter),ignition_started_in_neutral=bool(firing),
                 powered_phase_forward_m_at_least_one=forward>=1.,
                 powered_phase_speed_at_least_one_m_s=before>=1.,
                 braking_reduced_speed=before>=1. and after<=before*.75)
    r.update(brake_onset_tick=brake_tick,first_firing_tick=min(firing,default=None),starter_active_ticks=len(starter),
             powered_phase_forward_m=forward,speed_before_brake_m_s=before,
             speed_after_brake_m_s=after,experimental_gates=gates,
             candidate_motion_passed=all(gates.values()))
    return r


def tracking_path(mesh,spawn,fixture):
    x,z,dx,dz=spawn
    points=[(x,z),(x+8*dx,z+8*dz)]
    if fixture:
        # Broad engineering surface, gentle turn to the left.
        points=[(0.,0.),(1.5,0.),(4.,-.3),(8.,-1.),(12.,-2.),(18.,-3.)]
    line=LineString(points)
    strip=line.buffer(.35,cap_style="flat")
    surface=union_all(Surface(mesh).polygons)
    if not surface.covers(strip):
        raise ValueError("tracking path lacks centered planar strip support")
    return points


def analyze_tracking(rows,mesh,spawn,points):
    line=LineString(points)
    active=rows[601:]
    offsets=[];chainages=[];stops=[]
    for row in active:
        t=row.get("route")
        if (not isinstance(t,dict) or not all(number(t.get(k)) for k in ("steer","along_m","offset_m","remaining_m"))
                or type(t.get("stop")) is not bool or abs(t["steer"])>.350001
                or not 0<=t["along_m"]<=line.length+1e-5 or t["offset_m"]<0
                or abs(t["along_m"]+t["remaining_m"]-line.length)>1e-5):
            raise ValueError("invalid native route telemetry")
        x,_,z=row["position"]
        p=Point(x,z)
        offsets.append(line.distance(p))
        chainages.append(line.project(p))
        if t["stop"]:stops.append(row["tick"])
    if stops and stops!=list(range(stops[0],rows[-1]["tick"]+1)):
        raise ValueError("route stop not latched")
    scheduled=len(rows)-1-240
    # Commands in row N were applied during the step from N-1 to N.
    onset=min(scheduled,stops[0]-1) if stops else scheduled
    report=analyze_powered(rows,mesh,spawn,True,onset)
    endpoint=False
    if stops:
        t=rows[stops[0]]["route"]
        x,_,z=rows[stops[0]-1]["position"]
        p=Point(x,z)
        endpoint=(t["remaining_m"]<=1.50001 and t["offset_m"]<=.5
                  and line.length-line.project(p)<=1.51 and line.distance(p)<=.5)
        for row in rows[stops[0]:]:
            c=row.get("controls",{})
            if c.get("throttle")!=0 or c.get("clutch")!=0 or c.get("front_brake")!=.5 or c.get("rear_brake")!=.35:
                raise ValueError("route stop did not apply braking controls")
    gates=report["experimental_gates"]
    gates["no_premature_route_abort"]=not stops or endpoint
    if endpoint and onset<scheduled:
        gates["endpoint_rest_within_speed_limit"]=report["final_speed_m_s"]<=.2
    gates.pop("lateral_deviation_at_most_half_metre",None)
    gates["route_offset_at_most_half_metre"]=max(offsets)<=.5
    gates["route_chainage_progress_at_least_one_metre"]=max(chainages)-chainages[0]>=1.
    # Initial-axis displacement is not meaningful on a curved route.
    # Score the same minimum progress at actual brake onset along the path.
    def chainage(tick):
        x,_,z=rows[tick]["position"]
        return line.project(Point(x,z))
    powered_chainage=chainage(onset)-chainage(600)
    gates.pop("powered_phase_forward_m_at_least_one",None)
    gates["powered_phase_route_progress_at_least_one_metre"]=powered_chainage>=1.
    report.update(route_length_m=line.length,max_route_offset_m=max(offsets),
                  max_route_chainage_m=max(chainages),route_stop_tick=min(stops,default=None),
                  endpoint_stop_observed=endpoint,powered_phase_route_progress_m=powered_chainage,
                  candidate_motion_passed=all(gates.values()),route_tracking_verified=False)
    return report


def run(road,exe,out,fixture=False):
    if fixture:
        payload=fixture_payload()
        mesh=decode(payload)
        m={"payload_sha256":sha256(payload),"spawn":[0.,0.,1.,0.],
           "kind":"synthetic_native_motion_fixture","production_admitted":False}
    else:
        m,mesh=road_identity(road)
    spawn=m["spawn"]
    if not vector(spawn,4) or not math.isclose(math.hypot(*spawn[2:]),1,abs_tol=1e-5):
        raise ValueError("invalid authenticated spawn")
    out.mkdir(parents=True,exist_ok=False)
    if fixture:
        road=out/"fixture"
        publish(road,payload,m)
    report={"scope":"br01_native_road_motion_diagnostic",
            "source_kind":"synthetic_engineering_fixture" if fixture else "pinned_regional_road_bundle",
            "road_payload_sha256":m["payload_sha256"],
            "executable_sha256":hashlib.sha256(exe.read_bytes()).hexdigest(),
            "road_spawn":spawn,"tick_rate_hz":240,"settling_ticks":SETTLE,
            "scenarios":[],"production_admitted":False,"gameplay_verified":False,
            "geographic_accuracy_verified":False,"terrain_collision_enabled":False}
    for name,speed,assist,front,rear in (*SCENARIOS,("powered_start_drive_brake",0.,True,0.,0.),
                                         ("powered_tracked",0.,True,0.,0.)):
        tracked=name=="powered_tracked"
        powered=name in ("powered_start_drive_brake","powered_tracked")
        ticks=2400 if tracked else 1440 if powered else TICKS
        row={"name":name,"initial_speed_m_s":speed,"lean_assist":assist,
             "front_brake":None if powered else front,"rear_brake":None if powered else rear,
             "control_profile":"powered_tracked" if tracked else "powered_cycle" if powered else "constant","execution_passed":False}
        try:
            argv=[str(exe.resolve()),str((road/"mesh.brmesh").resolve()),str(ticks),str(speed)]
            if powered:argv.append("--powered-cycle")
            else:argv.extend(["0","0",str(front),str(rear),"0","0"])
            argv.extend(["--road-spawn="+",".join(map(str,spawn)),"--every-tick"])
            if assist:argv.append("--lean-assist")
            if tracked:
                points=tracking_path(mesh,spawn,fixture)
                path=out/"tracking-path.txt"
                path.write_text("".join(f"{x:.17g} {z:.17g}\n" for x,z in points))
                row["tracking_path_sha256"]=sha256(path.read_bytes())
                argv.append("--track-path="+str(path.resolve()))
            p=subprocess.run(argv,capture_output=True,timeout=60)
            (out/(name+".stderr.txt")).write_bytes(p.stderr)
            if len(p.stdout)>8*1024*1024:raise ValueError("trace budget exceeded")
            (out/(name+".jsonl")).write_bytes(p.stdout)
            row["native_exit"]=p.returncode
            if p.returncode!=0:raise ValueError("native execution rejected")
            rows=[json.loads(line) for line in p.stdout.splitlines()]
            validate_trace(rows,ticks,assist)
            row.update(analyze_tracking(rows,mesh,spawn,points) if tracked else analyze_powered(rows,mesh,spawn,True) if powered else analyze(rows,mesh,spawn,speed,True))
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
    p.add_argument("road",type=Path,help="road bundle; ignored with --fixture")
    p.add_argument("--fixture",action="store_true",help="generate distinct synthetic v1 engineering surface")
    p.add_argument("executable",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    return run(a.road,a.executable,a.output,a.fixture)


if __name__=="__main__":
    sys.exit(main())
