# SPDX-License-Identifier: GPL-3.0-only
"""Isolate the cornering deficit using the pinned upstream grip implementation.
Do not alter the production callback, impose lean angles, or fit unknown tyres.
"""
import argparse
import json
import math
import statistics
from pathlib import Path
from tools.c06_handling_baseline import HZ, make_fixtures, evaluate, heading, horizontal
from tools.compare_physics import capture, require, sha

def dot(a,b):return sum(x*y for x,y in zip(a,b))
def lateral(q):
    x,y,z,w=q
    a=(1-2*(y*y+z*z),0.,2*(x*z-y*w))
    n=math.hypot(*a)
    require(n>.2,"horizontal lateral axis undefined")
    return tuple(v/n for v in a)

def course(v):return math.atan2(v[0],v[2])

def measure(rows,ticks,upstream):
    result=evaluate(rows,ticks,True)
    require(all(r["upstream_grip"] is upstream for r in rows),"wrong grip mode")
    # The velocity-derived equilibrium estimate does not assume heading == course.
    # Centred 0.2 s difference suppresses tick-to-tick solver jitter.
    half=24
    samples=[]
    for i in range(2*HZ,ticks-half+1,12):
        r=rows[i]
        if not all(w["contact"] for w in r["wheels"]) or horizontal(r["linear_velocity"])<2:
            continue
        v=r["linear_velocity"]
        if horizontal(v)<2:continue
        axis=lateral(r["rotation_xyzw"])
        acc=[(b-a)*HZ/(2*half) for a,b in zip(rows[i-half]["linear_velocity"],rows[i+half]["linear_velocity"])]
        lean=math.degrees(r["lean_rad"])
        required=math.degrees(math.atan2(dot(acc,axis),9.81))
        # Reconstruct the instantaneous upstream target impulse from the exact
        # normal/lateral terms in MotorcycleController::PreCollide. Upstream
        # uses previous contact state, projects off forward, smooths and clamps;
        # this is a raw unfiltered proxy, not internal mTargetLean.
        impulse=[0.,0.,0.]
        for w in r["wheels"]:
            for k in range(3):
                impulse[k]+=w["normal"][k]*w["suspension_lambda_nms"]+w["lateral_direction"][k]*w["lateral_lambda_nms"]
        if impulse[1]<=1e-6:continue
        target=math.degrees(math.atan2(dot(impulse,axis),impulse[1]))
        slip=math.degrees(math.remainder(course(v)-heading(r["rotation_xyzw"]),2*math.pi))
        samples.append({"time_s":i/HZ,"actual_lean_deg":lean,"acceleration_lean_proxy_deg":required,
                        "raw_impulse_lean_proxy_deg":target,"heading_course_difference_deg":slip,
                        "lateral_accel_m_s2":dot(acc,axis)})
    result["steady_sample_count"]=len(samples)
    result["steady_medians"]={k:statistics.median(s[k] for s in samples) for k in samples[0] if k!="time_s"} if samples else None
    result["steady_abs_lean_error_deg"]=statistics.median(abs(s["actual_lean_deg"]-s["acceleration_lean_proxy_deg"]) for s in samples) if samples else None
    result["samples"]=samples
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    out=a.output.resolve()
    out.mkdir(parents=True,exist_ok=False)
    exe=a.build.resolve()/"br_jolt_bike_runner"
    flat=make_fixtures(out)["flat"]
    runs={}
    for speed in (8,12):
        for steer,label in ((.12,"left"),(-.12,"right")):
            for upstream in (False,True):
                name=f"{speed}_{label}_{'upstream' if upstream else 'combined'}"
                ticks=720
                cmd=[exe,flat,str(ticks),str(speed),str(steer),"0","0","0","0","0",
                     "--lean-assist","--road-spawn=10,0,1,0","--every-tick","--require-all-triangles"]
                if upstream:cmd.append("--upstream-grip")
                run=capture(out,name,cmd,lambda rows,u=upstream:measure(rows,ticks,u),90)
                runs[name]=run
                print(json.dumps({"case":name,"status":run["status"],"metrics":{k:v for k,v in run.get("metrics",{}).items() if k!="samples"},"error":run.get("error")},allow_nan=False),flush=True)
    report={"scope":"c06_cornering_cause_isolation","source_jolt_revision":"0373ec0dd762e4bc2f6acdb08371ee84fa23c6db",
            "fixture_sha256":sha(flat),"runs":runs,"trace_checks_pass":all(r["status"]=="trace_checks_pass" for r in runs.values()),
            "handling_admitted":False,"production_callback_changed":False}
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({"scope":report["scope"],"trace_checks_pass":report["trace_checks_pass"],"case_count":len(runs)}))
    return 0 if report["trace_checks_pass"] else 1

if __name__=="__main__":
    raise SystemExit(main())
