# SPDX-License-Identifier: GPL-3.0-only
"""Compare the actual GDExtension with the runner, not two Python models."""
import argparse
import json
import math
from pathlib import Path
from tools.compare_physics import parse, require

def check(native,bridge,expected_count=31):
    require(len(native)==len(bridge)==expected_count,"sample count")
    worst={}
    def compare(key,a,b,tol):
        err=abs(float(a)-float(b))
        require(math.isfinite(err) and err<=tol,f"{key}: {err} > {tol}")
        worst[key]=max(worst.get(key,0.),err)
    def vector(key,a,b,tol):
        require(len(a)==len(b),"vector shape")
        for x,y in zip(a,b):compare(key,x,y,tol)
    for n,g in zip(native,bridge):
        require(n["tick"]==g["tick"] and n["gear"]==g["gear"],"tick/gear mismatch")
        for key in ("position","linear_velocity"):
            vector(key,n[key],g[key],1e-4)
        q,r=n["rotation_xyzw"],g["rotation_xyzw"]
        if sum(a*b for a,b in zip(q,r))<0:r=[-x for x in r]
        vector("rotation_xyzw",q,r,1e-5)
        for key,tol in (("engine_rpm",.01),("clutch",1e-5),("lean_rad",1e-5),("kinematic_lean_target_rad",1e-5)):
            compare(key,n[key],g[key],tol)
        require(len(n["wheels"])==len(g["wheels"])==2,"wheel count")
        for nw,gw in zip(n["wheels"],g["wheels"]):
            require(nw["contact"]==gw["contact"] and nw["evaluated"]==gw["evaluated"],"contact mismatch")
            vector("wheel_position",nw["position"],gw["position"],1e-4)
            for key in ("spin_rad_s","steer_rad","suspension_m"):
                compare(key,nw[key],gw[key],1e-4)
    return worst

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder",type=Path,required=True)
    a=p.parse_args()
    report=json.loads((a.folder/"godot.json").read_text())
    require(report["scope"]=="c06_godot_lean_bridge" and report["passed"] is True,"bridge scope")
    runs={}
    for run in report["runs"]:
        mode="candidate" if run["enabled"] else "base"
        direction="left" if run["steer"]==.12 else "right"
        require(run["steer"] in (.12,-.12),"steer")
        name=mode+"-"+direction
        require(name not in runs,"duplicate")
        native=parse((a.folder/(name+".jsonl")).read_text())
        require(all(r["kinematic_lean"] is run["enabled"] for r in native),"runner mode")
        runs[name]=check(native,run["samples"])
    require(set(runs)=={"base-left","base-right","candidate-left","candidate-right"},"missing mode")
    receipt={"scope":"c06_native_godot_lean_parity","passed":True,"runs":runs,"samples":124,"gameplay_verified":False}
    (a.folder/"parity.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n")
    print(json.dumps(receipt))
if __name__=="__main__":
    main()
