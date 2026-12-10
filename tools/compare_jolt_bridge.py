#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Compare the identical upstream backend in runner and Godot, not two physics models."""
import argparse
import json
import math
from pathlib import Path


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("native",type=Path)
    p.add_argument("godot",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    report={"scope":"jolt_bike_bridge_parity","gameplay_verified":False,"passed":False,"max_abs_error":{}}
    def require(ok,message):
        if not ok:
            raise ValueError(message)
    def near(key,x,y,tolerance):
        x,y=float(x),float(y)
        require(math.isfinite(x) and math.isfinite(y),"nonfinite "+key)
        error=abs(x-y)
        report["max_abs_error"][key]=max(report["max_abs_error"].get(key,0),error)
        require(error<=tolerance,"tolerance exceeded: "+key)
    def vector(key,x,y,n,tolerance):
        require(len(x)==len(y)==n,"vector dimension "+key)
        for u,v in zip(x,y):
            near(key,u,v,tolerance)
    try:
        native=[json.loads(line) for line in a.native.read_text().splitlines() if line.strip()]
        bridge=json.loads(a.godot.read_text())
        require(bridge["scope"]=="godot_jolt_bike_bridge" and bridge["gameplay_verified"] is False,"wrong bridge scope")
        samples=bridge["samples"]
        expected=list(range(0,241,24))
        require([r["tick"] for r in native]==expected and [r["tick"] for r in samples]==expected,"sample ticks")
        for n,g in zip(native,samples):
            require(n["scope"]=="jolt_vehicle_comparison" and n["lean_assist"] is True,"wrong native mode")
            require(n["gear"]==g["gear"]==0 and n["clutch"]==g["clutch"]==0,"gear or clutch")
            vector("position_m",n["position"],g["position"],3,1e-4)
            vector("velocity_m_s",n["linear_velocity"],g["linear_velocity"],3,1e-4)
            q,r=n["rotation_xyzw"],g["rotation_xyzw"]
            require(len(q)==len(r)==4,"quaternion dimension")
            # q and -q represent the same orientation.
            sign=-1 if sum(x*y for x,y in zip(q,r))<0 else 1
            vector("quaternion",q,[sign*x for x in r],4,1e-5)
            near("engine_rpm",n["engine_rpm"],g["engine_rpm"],.01)
            require(len(n["wheels"])==len(g["wheels"])==2,"wheel count")
            for x,y in zip(n["wheels"],g["wheels"]):
                require(x["contact"]==y["contact"] and x["evaluated"]==y["evaluated"],"contact flags")
                vector("wheel_position_m",x["position"],y["position"],3,1e-4)
                for k in ("spin_rad_s","steer_rad","suspension_m"):
                    near(k,x[k],y[k],1e-4)
        report["passed"]=True
    except (OSError,ValueError,TypeError,KeyError) as e:
        report["error"]=str(e)
    a.output.write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps(report))
    return 0 if report["passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
