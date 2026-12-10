#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Capture reproducible candidate traces; never imply gameplay qualification."""
import argparse
import hashlib
import json
import math
import platform
import subprocess
import sys
import time
from pathlib import Path

PHASES = [("preload",120),("stationary_hold",120),("combined_sliding",120),
          ("load_drop",60),("reversal",120),("detach",24),("reattach",24),
          ("rolling_transition_1",120),("rolling_transition_2",120),
          ("rolling_combined",120),("reduced_grip",120)]


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def finite_tree(x):
    if isinstance(x, float):
        require(math.isfinite(x), "nonfinite trace")
    elif isinstance(x, list):
        for v in x:
            finite_tree(v)
    elif isinstance(x, dict):
        for v in x.values():
            finite_tree(v)


def parse(data):
    rows = [json.loads(line) for line in data.splitlines() if line.strip()]
    require(bool(rows) and all(isinstance(r, dict) for r in rows), "malformed trace")
    finite_tree(rows)
    return rows


def tire(rows, fine):
    scale = 2 if fine else 1
    expected = [name for name,n in PHASES for _ in range(n*scale)]
    require([r["phase"] for r in rows] == expected, "phase sequence mismatch")
    require([r["tick"] for r in rows] == list(range(1,len(expected)+1)), "tick sequence mismatch")
    for r in rows:
        require(r["scope"]=="prescribed_tire_comparison" and r["runtime_admitted"] is False, "wrong scope")
        require(abs(r["dt_s"]-1/(240*scale))<1e-12, "wrong dt")
        require(r["contact"] == (r["phase"]!="detach"), "unexpected contact")
        require(abs(r["current_energy_residual_j"])<=1e-7, "current tire energy residual")
        require(r["current_dissipation_j"]>=-1e-8, "negative tire dissipation")
        require(0<=r["rolling_weight"]<=1, "invalid blend")
        for key in ("dahl_be","dahl_trapezoidal"):
            d=r[key]
            require(math.hypot(*d["force_n"])<=d["limit_n"]+1e-7, "Dahl force exceeds circle")
            if not r["contact"]:
                require(math.hypot(*d["next_bristle_m"])==0, "detached bristle")
    ends = {}
    for i,r in enumerate(rows):
        if i+1==len(rows) or rows[i+1]["phase"]!=r["phase"]:
            ends[r["phase"]] = {k:r[k] for k in ("current_force_n","rolling_force_n","blended_force_n")}
    return {"phase_end_forces_n":ends,
            "max_current_residual_j":max(abs(r["current_energy_residual_j"]) for r in rows),
            "max_dahl_energy_plus_work_j":{k:max(r[k]["energy_plus_work_j"] for r in rows)
                for k in ("dahl_be","dahl_trapezoidal")}}


def drive(rows):
    require([r["tick"] for r in rows]==list(range(1,1441)), "drive tick sequence")
    for r in rows:
        require(r["engine_rad_s"]>=0 and r["clutch_loss_j"]>=-1e-8, "invalid crank or loss")
        require(abs(r["energy_residual_j"])<=1e-7, "crank energy residual")
    events={k:sum(r[k] is True for r in rows) for k in ("stall","start","stop")}
    require(all(events.values()), "missing lifecycle event")
    return {"events":events,"max_residual_j":max(abs(r["energy_residual_j"]) for r in rows)}


def balance(rows):
    require(len(rows)==218,"balance case count")
    for r in rows:
        require(abs(r["torque_nm"])<=12+1e-9, "steering torque limit")
        if r["gate"] in ("reverse","fallen","unsupported"):
            require(r["torque_nm"]==0,"gated torque")
    return {"cases":len(rows),"max_abs_torque_nm":max(abs(r["torque_nm"]) for r in rows)}


def bike(rows, kind, ticks):
    require([r["tick"] for r in rows]==list(range(0,ticks+1,24)), "bike sample ticks")
    poses=[]
    for r in rows:
        require(r["scope"]==kind and r["station"]==1 and r["zontes_admitted"] is False, "wrong scope")
        require(abs(r["mass_kg"]-241)<1e-5, "comparison mass mismatch")
        b=r if kind=="jolt_vehicle_comparison" else next(b for b in r["bodies"] if b["name"]=="chassis")
        require(abs(math.hypot(*b["rotation_xyzw"])-1)<1e-4, "invalid quaternion")
        poses.append(b)
    contacts=[r["wheels"] if kind=="jolt_vehicle_comparison" else r["tires"] for r in rows[1:]]
    return {"chassis_displacement_m":[b-a for a,b in zip(poses[0]["position"],poses[-1]["position"])],
            "final_speed_m_s":math.hypot(*poses[-1]["linear_velocity"]),
            "both_contact_samples":sum(all(w["contact"] for w in c) for c in contacts),
            "evaluated_samples":len(contacts),
            "note":"Chassis geometry, tire contact, assists, inertia and energy differ; not parity."}


def capture(output, name, command, evaluator, timeout):
    trace=output/(name+".jsonl")
    log=output/(name+".stderr.txt")
    receipt={"command":list(map(str,command)), "status":"failed", "trace":trace.name}
    try:
        exe=Path(command[0])
        receipt["executable_sha256"]=sha(exe)
        start=time.perf_counter()
        with trace.open("wb") as out,log.open("wb") as err:
            result=subprocess.run(list(map(str,command)),stdout=out,stderr=err,timeout=timeout,check=False)
        receipt["wall_s"]=time.perf_counter()-start
        receipt["returncode"]=result.returncode
        receipt["trace_sha256"]=sha(trace)
        require(result.returncode==0,"nonzero exit")
        require(trace.stat().st_size<=32*1024*1024,"trace exceeds budget")
        receipt["metrics"]=evaluator(parse(trace.read_text(encoding="utf-8")))
        receipt["status"]="trace_checks_pass"
    except (OSError,ValueError,TypeError,KeyError,StopIteration,subprocess.TimeoutExpired) as e:
        receipt["error"]=str(e)
    return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--build",type=Path,required=True)
    p.add_argument("--mesh",type=Path)
    p.add_argument("--scope",choices=("all","standalone","vehicle"),default="all")
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--timeout",type=int,default=60)
    a=p.parse_args()
    require(1<=a.timeout<=600,"invalid timeout")
    build=a.build.resolve();mesh=a.mesh.resolve() if a.mesh else None;out=a.output.resolve()
    if a.scope!="standalone":
        require(mesh is not None and mesh.is_file(),"mesh missing")
    out.mkdir(parents=True,exist_ok=False)
    report={"schema":1,"scope":"synthetic_comparison", "platform":platform.platform(),
            "machine":platform.machine(),"python":sys.version,"mesh_sha256":sha(mesh) if mesh else None,
            "requested_scope":a.scope,
            "gameplay_verified":False,"zontes_admitted":False,
            "phone_performance_verified":False,"runs":{}}
    def run(name,exe,args,fn):
        report["runs"][name]=capture(out,name,[build/exe,*args],fn,a.timeout)
    if a.scope!="vehicle":
        run("tire_240","br_chrono_tire_probe",[],lambda r:tire(r,False))
        run("tire_480","br_chrono_tire_probe",["--fine"],lambda r:tire(r,True))
        run("drive","br_drive_probe",[],drive)
        run("balance","br_balance_probe",[],balance)
    if a.scope!="standalone":
        for name,steer,front,rear in [("coast",0,0,0),("turn",.1,0,0),("brake",0,.4,.4)]:
            common=[mesh,"240","8",str(steer),"0",str(front),str(rear)]
            for assisted in (False,True):
                run("jolt_"+name+("_assist" if assisted else "_raw"),"br_jolt_bike_runner",
                    [*common,"0","0",*(["--lean-assist"] if assisted else [])],
                    lambda r:bike(r,"jolt_vehicle_comparison",240))
            run("rig_"+name,"br_rig_runner",
                [*common,"--rounded-tread","--drivetrain","--rider-body","--rider-feet","--rider-balance"],
                lambda r:bike(r,"synthetic_mechanical_rig",240))
    report["all_trace_checks_pass"]=bool(report["runs"]) and all(r["status"]=="trace_checks_pass" for r in report["runs"].values())
    (out/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    print(json.dumps({"report":str(out/"report.json"),"all_trace_checks_pass":report["all_trace_checks_pass"]}))
    return 0 if report["all_trace_checks_pass"] else 1


if __name__=="__main__":
    sys.exit(main())
