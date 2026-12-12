# SPDX-License-Identifier: GPL-3.0-only
"""Controlled A/B of automatic near-standstill foot intent, not new contact forces."""
import argparse
import json
from pathlib import Path
from tools.c06_handling_baseline import evaluate, make_fixtures, road_mesh, SPAWNS
from tools.c06_low_speed import tight_turn, hill_start, foot_metrics
from tools.compare_physics import capture, require, sha
from geo.engineering_ground import build as engineering_ground
from geo.world_mesh import decode

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    exe=a.build.resolve()/"br_jolt_bike_runner"
    fixtures=make_fixtures(out)
    src=decode(engineering_ground()[0])
    grades={"flat":(10,0)}
    for index,grade in enumerate((5,10,15)):
        name=f"hill_{grade}"
        path=out/(name+".brmesh")
        path.write_bytes(road_mesh(src,3+index))
        fixtures[name]=path
        grades[name]=(15,90+14*index)
    runs={}
    def paired(name,fixture,ticks,speed,x,z,controls,extra,fn):
        for enabled in (False,True):
            label=name+("_candidate" if enabled else "_base")
            cmd=[exe,fixtures[fixture],str(ticks),str(speed),*map(str,controls),
                 "--lean-assist","--kinematic-lean",f"--road-spawn={x},{z},1,0",
                 "--every-tick","--require-all-triangles",*extra]
            if enabled:cmd.append("--standstill-feet")
            def measure(rows):
                require(all(r["standstill_feet"] is enabled for r in rows),"wrong foot mode")
                m=fn(rows)
                # Tangential impulse integral is a drag magnitude proxy;
                # no assumption about direction or exact dissipated energy.
                m["foot_tangent_impulse_proxy_ns"]=sum(sum(f["tangent_n"] for f in r["foot_support"]) for r in rows[1:])/240
                m["initial_explicit_support_peak_n"]=max(sum(f["normal_n"] for f in r["foot_support"]) for r in rows[:min(600,len(rows))])
                return m
            entry=capture(out,label,cmd,measure,90)
            runs[label]=entry
            print(json.dumps({"case":label,"status":entry["status"],"metrics":entry.get("metrics"),"error":entry.get("error")},allow_nan=False),flush=True)
    for steer,side in ((.65,"left"),(-.65,"right")):
        paired("walk_"+side,"flat",960,1,10,0,(steer,0,0,0,0,0),(),
               lambda rows:tight_turn(rows,960,steer,True))
    for name,(x,z) in grades.items():
        paired(name,"flat" if name=="flat" else name,2400,0,x,z,(),("--powered-cycle",),
               lambda rows:hill_start(rows,2400,False))
    for name,fixture,ticks,speed,front,rear in (("coast","flat",720,8,0,0),("hard_brake","flat",1200,16,1,1),
                                               ("bump","bump",720,10,0,0)):
        x,z=SPAWNS[fixture]
        def regression(rows):
            m=evaluate(rows,ticks,True)
            m.update(foot_metrics(rows))
            return m
        paired(name,fixture,ticks,speed,x,z,(0,0,front,rear,0,0),(),regression)
    trace_ok=all(r["status"]=="trace_checks_pass" for r in runs.values())
    gates={}
    if trace_ok:
        for name in ("walk_left","walk_right"):
            b=runs[name+"_base"]["metrics"];c=runs[name+"_candidate"]["metrics"]
            gates[name]=c["horizontal_path_m"]>=1.5*b["horizontal_path_m"] and c["foot_tangent_impulse_proxy_ns"]<.75*b["foot_tangent_impulse_proxy_ns"] and c["min_chassis_up_y"]>.65 and c["both_wheels_contact_fraction"]>=.95 and c["turn_direction_correct"]
        for name in grades:
            b=runs[name+"_base"]["metrics"];c=runs[name+"_candidate"]["metrics"]
            gates[name]=c["launch_engineering_gate"] and c["initial_explicit_support_peak_n"]>=.9*b["initial_explicit_support_peak_n"] and c["powered_advance_m"]>=.95*b["powered_advance_m"]
        for name in ("coast","hard_brake","bump"):
            b=runs[name+"_base"]["metrics"];c=runs[name+"_candidate"]["metrics"]
            safe=c["min_chassis_up_y"]>.65 and c["both_wheels_contact_fraction"]>=b["both_wheels_contact_fraction"]-.05
            if name=="hard_brake":
                safe=safe and c["stopping_distance_m"] is not None and c["stopping_distance_m"]<=1.1*b["stopping_distance_m"]
            else:
                safe=safe and abs(c["final_speed_m_s"]-b["final_speed_m_s"])<=.25
            gates[name]=safe
    report={"scope":"c06_standstill_feet_candidate","case_count":len(runs),"trace_checks_pass":trace_ok,
        "candidate_behavior_pass":trace_ok and bool(gates) and all(gates.values()),
        "engineering_gates":gates,"fixtures":{k:sha(v) for k,v in fixtures.items()},"runs":runs,
        "handling_admitted":False,"production_default_changed":False,"automatic_hill_hold_added":False}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="runs"}))
    return 0 if report["candidate_behavior_pass"] else 1

if __name__=="__main__":
    raise SystemExit(main())
