# SPDX-License-Identifier: GPL-3.0-only
"""Actual native/Godot parity for walking and uphill launch controls."""
import argparse
import json
import math
from pathlib import Path
from tools.compare_physics import parse, require
from tools.c06_bridge_parity import check
from tools.c06_handling_baseline import make_fixtures, road_mesh
from geo.engineering_ground import build as engineering_ground
from geo.world_mesh import decode

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder",type=Path,required=True)
    p.add_argument("--fixtures",action="store_true")
    a=p.parse_args()
    if a.fixtures:
        a.folder.mkdir(parents=True,exist_ok=False)
        make_fixtures(a.folder)
        (a.folder/"hill_15.brmesh").write_bytes(road_mesh(decode(engineering_ground()[0]),5))
        return
    report=json.loads((a.folder/"godot.json").read_text())
    require(report["scope"]=="c06_godot_foot_bridge" and report["passed"] is True and report["manual_foot_selectivity"] is True,"bridge scope")
    results={}
    samples=0
    for run in report["runs"]:
        scenario=run["scenario"]
        require(scenario in ("walk","hill_15"),"scenario")
        name=scenario+("_candidate" if run["enabled"] else "_base")
        require(name not in results,"duplicate")
        native=parse((a.folder/(name+".jsonl")).read_text())
        bridge=run["samples"]
        expected=list(range(0,(2400 if scenario=="hill_15" else 960)+1,24))
        require([r["tick"] for r in native]==expected and [r["tick"] for r in bridge]==expected,"tick schedule")
        require(all(r["standstill_feet"] is run["enabled"] and r["kinematic_lean"] is True for r in native),"native mode")
        worst=check(native,bridge,len(expected))
        for n,g in zip(native,bridge):
            require(n["ignition"]["firing"]==g["firing"],"ignition mismatch")
            require(len(n["foot_support"])==len(g["foot_support"])==2,"foot count")
            for nf,gf in zip(n["foot_support"],g["foot_support"]):
                for key in ("requested","surface_hit"):
                    require(nf[key]==gf[key],"foot gate mismatch")
                for key,tol in (("deployment",1e-8),("normal_n",1e-4),("tangent_n",1e-4)):
                    err=abs(nf[key]-gf[key])
                    require(math.isfinite(err) and err<=tol,f"foot {key}: {err}")
                    worst["foot_"+key]=max(worst.get("foot_"+key,0),err)
        results[name]=worst
        samples+=len(expected)
    require(set(results)=={"walk_base","walk_candidate","hill_15_base","hill_15_candidate"},"missing mode")
    receipt={"scope":"c06_native_godot_foot_parity","passed":True,"samples":samples,"runs":results,"manual_foot_selectivity":True,"gameplay_verified":False}
    (a.folder/"parity.json").write_text(json.dumps(receipt,indent=2,allow_nan=False)+"\n")
    print(json.dumps(receipt))
if __name__=="__main__":
    main()
