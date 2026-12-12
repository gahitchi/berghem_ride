# SPDX-License-Identifier: GPL-3.0-only
"""Characterize the existing Jolt Zontes road candidate on controlled geometry.

No physics replacement, no real-world handling admission. A fall or loss of
support is a measured outcome, not a harness error; invalid traces are errors.
"""
import argparse
import json
import math
from pathlib import Path
from geo.engineering_ground import Builder, build as engineering_ground
from geo.world_mesh import Mesh, encode, decode, VERSION
from tools.compare_physics import capture, require, sha

HZ=240
# name, fixture, speed m/s, seconds, steer, front, rear, ABS
CASES=(
    ("coast_8","flat",8,3,0,0,0,True),
    ("coast_16","flat",16,3,0,0,0,True),
    ("front_brake","flat",12,4,0,.8,0,True),
    ("rear_brake","flat",12,4,0,0,.8,True),
    ("combined_brake","flat",12,4,0,.8,.8,True),
    ("hard_brake_abs","flat",16,5,0,1,1,True),
    ("hard_brake_no_abs","flat",16,5,0,1,1,False),
    ("turn_left","flat",8,3,.12,0,0,True),
    ("turn_right","flat",8,3,-.12,0,0,True),
    ("grade_10","grade",8,4,0,0,0,True),
    ("bank_10","bank",8,4,0,0,0,True),
    ("bump_5","bump",5,4,0,0,0,True),
    ("bump_10","bump",10,3,0,0,0,True),
)
SPAWNS={"flat":(10,0),"grade":(5,104),"bank":(10,140),"bump":(10,194)}

def road_mesh(source, zone):
    # Reuse the existing station construction; road backend needs version 1,
    # unknown material and positive-Y triangles. No invented material grip.
    selected=[t for t in source.triangles if t[4]==zone]
    ids=sorted({i for t in selected for i in t[:3]})
    reindex={v:i for i,v in enumerate(ids)}
    return encode(Mesh(source.origin,tuple(source.vertices[i] for i in ids),
                       tuple((*[reindex[i] for i in t[:3]],0,t[4]) for t in selected),VERSION))

def make_fixtures(out):
    source=decode(engineering_ground()[0])
    b=Builder()
    b.strip(0,0,80,[(0,0),(120,0)],1)
    flat=Mesh((0.,0.,0.),tuple(b.vertices),tuple(b.triangles),2)
    fixtures={}
    for name,payload in (("flat",road_mesh(flat,1)),("grade",road_mesh(source,4)),
                         ("bank",road_mesh(source,6)),("bump",road_mesh(source,10))):
        path=out/(name+".brmesh")
        path.write_bytes(payload)
        fixtures[name]=path
    return fixtures

def percentile(values,q):
    a=sorted(values)
    return a[max(0,min(len(a)-1,math.ceil(q*len(a))-1))]

def horizontal(v): return math.hypot(v[0],v[2])

def heading(q):
    x,y,z,w=q
    return math.atan2(2*(x*z+y*w),1-2*(x*x+y*y))

def evaluate(rows,ticks,expected_abs):
    require([r["tick"] for r in rows]==list(range(ticks+1)),"trace tick mismatch")
    for r in rows:
        require(r["scope"]=="jolt_road_candidate" and r["zontes_admitted"] is False
                and r["gameplay_verified"] is False and r["lean_assist"] is True
                and abs(r["mass_kg"]-225)<1e-5,"wrong road candidate")
        require(abs(math.hypot(*r["rotation_xyzw"])-1)<1e-4,"invalid quaternion")
        require(len(r["wheels"])==2 and len(r["abs_candidate"]["channels"])==2
                and len(r["grip_callback_limits"])==2,"missing telemetry")
        require(r["abs_candidate"]["enabled"] is expected_abs,"ABS mode mismatch")
        for a in r["abs_candidate"]["channels"]:
            require(0<=a["scale"]<=1 and 0<=a["applied"]<=1 and 0<=a["slip"]<=1,"invalid ABS values")
            require(expected_abs or not a["intervening"],"disabled ABS intervened")
    steady=rows[1:]
    speeds=[horizontal(r["linear_velocity"]) for r in rows]
    distance=[0.]
    turn=0.
    for a,b in zip(rows,rows[1:]):
        distance.append(distance[-1]+horizontal([x-y for x,y in zip(b["position"],a["position"])]))
        turn+=math.remainder(heading(b["rotation_xyzw"])-heading(a["rotation_xyzw"]),2*math.pi)
    # First sustained near-stop, not single-sample threshold crossing.
    hold=HZ//4
    stop=next((i for i in range(1,len(rows)-hold+1) if speeds[i]<=.5 and max(speeds[i:i+hold])<=.5),None)
    wheels=[]
    for axle in range(2):
        ws=[r["wheels"][axle] for r in steady]
        abs_rows=[r["abs_candidate"]["channels"][axle] for r in steady]
        lengths=[w["suspension_m"] for w in ws]
        # Jolt suspension impulses divided by dt are solver load proxies,
        # not independently calibrated vertical contact forces.
        loads=[w["suspension_lambda_nms"]*HZ for w in ws if w["contact"]]
        wheels.append({"contact_fraction":sum(w["contact"] for w in ws)/ticks,
            "suspension_min_m":min(lengths),"suspension_max_m":max(lengths),
            "suspension_travel_used_m":max(lengths)-min(lengths),
            "support_load_proxy_p95_n":percentile(loads,.95) if loads else None,
            "abs_evaluated_ticks":sum(a["evaluated"] for a in abs_rows),
            "abs_intervening_ticks":sum(a["intervening"] for a in abs_rows),
            "abs_observed_max_slip":max(a["slip"] for a in abs_rows),
            "peak_abs_steer_deg":math.degrees(max(abs(w["steer_rad"]) for w in ws))})
    contact_lost=sum(not all(w["contact"] for w in r["wheels"]) for r in steady)
    up_min=min(1-2*(r["rotation_xyzw"][0]**2+r["rotation_xyzw"][2]**2) for r in rows)
    vertical=[abs(b["linear_velocity"][1]-a["linear_velocity"][1])*HZ for a,b in zip(rows,rows[1:])]
    return {"initial_speed_m_s":speeds[0],"final_speed_m_s":speeds[-1],
            "horizontal_path_m":distance[-1],"stopping_distance_m":distance[stop] if stop is not None else None,
            "stop_time_s":stop/HZ if stop is not None else None,
            "peak_lean_deg":math.degrees(max(abs(r["lean_rad"]) for r in rows)),
            "net_heading_change_deg":math.degrees(turn),
            "min_chassis_up_y":up_min,"both_wheels_contact_fraction":1-contact_lost/ticks,
            "peak_vertical_accel_proxy_m_s2":max(vertical),"p95_vertical_accel_proxy_m_s2":percentile(vertical,.95),
            "wheels":wheels,"not_handling_admitted":True}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    exe=a.build.resolve()/"br_jolt_bike_runner"
    fixtures=make_fixtures(out)
    runs={}
    for name,fixture,speed,seconds,steer,front,rear,abs_enabled in CASES:
        x,z=SPAWNS[fixture]
        ticks=seconds*HZ
        command=[exe,fixtures[fixture],str(ticks),str(speed),str(steer),"0",str(front),str(rear),"0","0",
                 "--lean-assist",f"--road-spawn={x},{z},1,0","--every-tick","--require-all-triangles"]
        if not abs_enabled:command.append("--abs-off")
        runs[name]=capture(out,name,command,lambda r,t=ticks,e=abs_enabled:evaluate(r,t,e),90)
        print(json.dumps({"case":name,"status":runs[name]["status"],"metrics":runs[name].get("metrics"),"error":runs[name].get("error")},allow_nan=False),flush=True)
    report={"scope":"c06_zontes_handling_characterization","tick_hz":HZ,
            "physics":"existing Jolt Zontes road candidate, lean assist enabled, neutral coasting/braking",
            "fixture_sha256":{n:sha(p) for n,p in fixtures.items()},"case_count":len(CASES),
            "runs":runs,"trace_checks_pass":all(r["status"]=="trace_checks_pass" for r in runs.values()),
            "handling_admitted":False,"gameplay_verified":False}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"scope":report["scope"],"trace_checks_pass":report["trace_checks_pass"],"case_count":len(CASES),"handling_admitted":False}))
    return 0 if report["trace_checks_pass"] else 1

if __name__=="__main__":
    raise SystemExit(main())
