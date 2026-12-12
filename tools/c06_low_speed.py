# SPDX-License-Identifier: GPL-3.0-only
"""Low-speed rider control on existing native contact and powertrain models.

Report behavioural outcomes separately from trace validity. A failed launch
or a fall is evidence, not an accepted handling result.
"""
import argparse
import json
import math
from pathlib import Path
from tools.c06_handling_baseline import HZ, evaluate, make_fixtures, road_mesh, horizontal
from tools.compare_physics import capture, require, sha
from geo.engineering_ground import build as engineering_ground
from geo.world_mesh import decode

def foot_metrics(rows):
    for r in rows:
        feet=r["foot_support"]
        require(len(feet)==2,"foot telemetry missing")
        for f in feet:
            require(0<=f["deployment"]<=1 and 0<=f["normal_n"]<=850.001*f["deployment"]+1e-6,
                    "invalid foot normal bound")
            require(0<=f["tangent_n"]<=.650001*f["normal_n"]+1e-6,"invalid foot friction bound")
            require(f["surface_hit"] or f["normal_n"]==0,"force without support")
    return {"peak_foot_load_n":max(sum(f["normal_n"] for f in r["foot_support"]) for r in rows),
            "foot_contact_fraction":sum(any(f["normal_n"]>0 for f in r["foot_support"]) for r in rows[1:])/(len(rows)-1),
            "foot_force_above_retract_speed_ticks":sum(horizontal(r["linear_velocity"])>2.6 and any(f["normal_n"]>0 for f in r["foot_support"]) for r in rows[1:])}

def tight_turn(rows,ticks,steer,enabled):
    m=evaluate(rows,ticks,True)
    require(all(r["kinematic_lean"] is enabled for r in rows),"wrong lean mode")
    m.update(foot_metrics(rows))
    # Approximate path radius; meaningful only for a substantial heading
    # change and nonfallen motion. This is not a measured OEM turning circle.
    angle=abs(math.radians(m["net_heading_change_deg"]))
    m["path_over_heading_radius_proxy_m"]=m["horizontal_path_m"]/angle if angle>.25 and m["min_chassis_up_y"]>.65 else None
    m["turn_direction_correct"]=m["net_heading_change_deg"]*steer>0
    m["upright_engineering_gate"]=m["min_chassis_up_y"]>.65
    return m

def hill_start(rows,ticks,overlap):
    m=evaluate(rows,ticks,True)
    require(all(r["kinematic_lean"] is True for r in rows),"wrong lean mode")
    m.update(foot_metrics(rows))
    # Spawn points all face +X; report signed progression, not travelled
    # path length which would hide rollback.
    x=[r["position"][0] for r in rows]
    release=600
    engage=840
    brake=2160
    for i in range(release+1,engage+1):
        controls=rows[i]["controls"]
        expect=.35*(1.-controls["clutch"]) if overlap else 0.
        require(abs(controls["rear_brake"]-expect)<1e-8,"wrong manual overlap schedule")
    firing=[r["ignition"]["firing"] for r in rows]
    m.update({"started_before_release":any(firing[:release+1]),
        "brake_hold_max_rollback_m":max(0.,x[0]-min(x[:release+1])),
        "release_max_rollback_m":max(0.,x[release]-min(x[release:engage+1])),
        "launch_max_rollback_m":max(0.,x[release]-min(x[release:brake+1])),
        "powered_advance_m":x[brake]-x[release],
        "final_signed_advance_m":x[-1]-x[0],
        "peak_forward_speed_m_s":max(r["linear_velocity"][0] for r in rows),
        "firing_at_brake":firing[brake],
        "firing_fraction_during_drive":sum(firing[engage:brake])/(brake-engage),
        "final_engine_rpm":rows[-1]["engine_rpm"]})
    m["launch_engineering_gate"]=bool(m["started_before_release"] and m["firing_at_brake"] and
        m["powered_advance_m"]>3 and m["launch_max_rollback_m"]<.5 and
        m["min_chassis_up_y"]>.65 and m["final_speed_m_s"]<1.)
    return m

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
        # Both wheels on constant grade, not flat approach or crest.
        grades[name]=(15,90+14*index)
    runs={}
    def run(name,cmd,fn):
        result=capture(out,name,cmd,fn,90)
        runs[name]=result
        print(json.dumps({"case":name,"status":result["status"],"metrics":result.get("metrics"),"error":result.get("error")},allow_nan=False),flush=True)
    for speed in (1,2.5,4):
        for steer,label in ((.65,"left"),(-.65,"right")):
            for enabled in (False,True):
                name=f"tight_{speed}_{label}_{'candidate' if enabled else 'base'}"
                cmd=[exe,fixtures["flat"],"960",str(speed),str(steer),"0","0","0","0","0",
                    "--lean-assist","--road-spawn=10,0,1,0","--every-tick","--require-all-triangles"]
                if enabled:cmd.append("--kinematic-lean")
                run(name,cmd,lambda rows,s=steer,e=enabled:tight_turn(rows,960,s,e))
    for name,(x,z) in grades.items():
        for overlap in (False,True):
            cmd=[exe,fixtures[name],"2400","0","--lean-assist","--kinematic-lean",
                f"--road-spawn={x},{z},1,0","--every-tick","--require-all-triangles","--powered-cycle"]
            if overlap:cmd.append("--hill-start-overlap")
            run(f"{name}_{'overlap' if overlap else 'release'}",cmd,lambda rows,o=overlap:hill_start(rows,2400,o))
    report={"scope":"c06_low_speed_characterization","case_count":len(runs),
        "trace_checks_pass":all(r["status"]=="trace_checks_pass" for r in runs.values()),
        "fixtures":{k:sha(v) for k,v in fixtures.items()},"runs":runs,
        "handling_admitted":False,"automatic_hill_hold_added":False}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({k:v for k,v in report.items() if k!="runs"}))
    return 0 if report["trace_checks_pass"] else 1

if __name__=="__main__":
    raise SystemExit(main())
