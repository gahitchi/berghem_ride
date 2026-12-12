# SPDX-License-Identifier: GPL-3.0-only
"""Compare the opt-in speed/steer equilibrium target against existing Jolt assist."""
import argparse
import json
import math
import statistics
from pathlib import Path
from tools.c06_handling_baseline import HZ, CASES, SPAWNS, make_fixtures, evaluate
from tools.c06_cornering_cause import measure
from tools.compare_physics import capture, require, sha

def mode_check(rows,enabled):
    require(all(r["kinematic_lean"] is enabled for r in rows),"incorrect lean mode")
    require(all(abs(r["kinematic_lean_target_rad"])<=.480001 for r in rows),"lean target out of bounds")

def corner(rows,ticks,enabled):
    mode_check(rows,enabled)
    m=measure(rows,ticks,False)
    m["median_target_deg"]=math.degrees(statistics.median(r["kinematic_lean_target_rad"] for r in rows[2*HZ:]))
    return m

def sweep(rows,ticks,enabled):
    mode_check(rows,enabled)
    m=evaluate(rows,ticks,True)
    m["phase_median_lean_deg"]=[math.degrees(statistics.median(r["lean_rad"] for r in rows[a:b]))
                              for a,b in ((360,480),(840,960),(1320,1440))]
    m["phase_median_target_deg"]=[math.degrees(statistics.median(r["kinematic_lean_target_rad"] for r in rows[a:b]))
                              for a,b in ((360,480),(840,960),(1320,1440))]
    return m

def regression(rows,ticks,enabled):
    mode_check(rows,enabled)
    return evaluate(rows,ticks,True)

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
    def run(name,fixture,speed,seconds,steer,front,rear,enabled,fn,extra=()):
        x,z=SPAWNS[fixture]
        ticks=seconds*HZ
        cmd=[exe,fixtures[fixture],str(ticks),str(speed),str(steer),"0",str(front),str(rear),"0","0",
             "--lean-assist",f"--road-spawn={x},{z},1,0","--every-tick","--require-all-triangles",*extra]
        if enabled:cmd.append("--kinematic-lean")
        entry=capture(out,name,cmd,lambda rows:fn(rows,ticks,enabled),90)
        runs[name]=entry
        print(json.dumps({"case":name,"status":entry["status"],"metrics":{k:v for k,v in entry.get("metrics",{}).items() if k!="samples"},"error":entry.get("error")},allow_nan=False),flush=True)
    for speed in (8,12):
        for steer,label in ((.12,"left"),(-.12,"right")):
            for enabled in (False,True):
                run(f"turn_{speed}_{label}_{'candidate' if enabled else 'base'}","flat",speed,3,steer,0,0,enabled,corner)
    for steer,label in ((.12,"left"),(-.12,"right")):
        run("sweep_"+label,"flat",8,6,steer,0,0,True,sweep,("--steering-sweep",))
    for name,fixture,speed,seconds,steer,front,rear,abs_enabled in CASES:
        if name not in ("coast_8","hard_brake_abs","bump_10","bank_10","grade_10"):continue
        for enabled in (False,True):
            run(name+("_candidate" if enabled else "_base"),fixture,speed,seconds,steer,front,rear,enabled,regression)
    trace_ok=all(r["status"]=="trace_checks_pass" for r in runs.values())
    gates={}
    if trace_ok:
        for speed in (8,12):
            for label,sign in (("left",1),("right",-1)):
                prefix=f"turn_{speed}_{label}"
                old=runs[prefix+"_base"]["metrics"]
                new=runs[prefix+"_candidate"]["metrics"]
                s=new["steady_medians"]
                gates[prefix]=bool(s and new["steady_sample_count"]>=10 and
                    sign*s["actual_lean_deg"]>=4 and sign*s["acceleration_lean_proxy_deg"]>=5 and
                    new["steady_abs_lean_error_deg"]<=min(6.,old["steady_abs_lean_error_deg"]*.5) and
                    new["both_wheels_contact_fraction"]>=.95 and new["min_chassis_up_y"]>.65 and
                    sign*new["net_heading_change_deg"]>=15)
        for label,sign in (("left",1),("right",-1)):
            m=runs["sweep_"+label]["metrics"]
            x,y,z=m["phase_median_lean_deg"]
            gates["sweep_"+label]=sign*x>=4 and sign*y<=-4 and abs(z)<=4 and m["min_chassis_up_y"]>.65 and m["both_wheels_contact_fraction"]>=.90
        for name in ("coast_8","hard_brake_abs","bump_10","bank_10","grade_10"):
            old=runs[name+"_base"]["metrics"]
            new=runs[name+"_candidate"]["metrics"]
            safe=new["min_chassis_up_y"]>.65 and new["both_wheels_contact_fraction"]>=old["both_wheels_contact_fraction"]-.05
            if name=="hard_brake_abs":
                safe=safe and new["stopping_distance_m"] is not None and old["stopping_distance_m"] is not None and new["stopping_distance_m"]<=1.1*old["stopping_distance_m"]
            else:
                safe=safe and abs(new["final_speed_m_s"]-old["final_speed_m_s"])<=1.
            gates[name]=safe
    report={"scope":"c06_kinematic_lean_candidate","trace_checks_pass":trace_ok,
            "candidate_behavior_pass":trace_ok and bool(gates) and all(gates.values()),
            "engineering_gates":gates,"runs":runs,"fixture_sha256":{n:sha(p) for n,p in fixtures.items()},
            "handling_admitted":False,"production_default_changed":False,
            "physical_countersteering":False}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="runs"},allow_nan=False))
    return 0 if report["candidate_behavior_pass"] else 1

if __name__=="__main__":
    raise SystemExit(main())
