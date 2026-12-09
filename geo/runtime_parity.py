# SPDX-License-Identifier: GPL-3.0-only
"""Compare independently executed native and Godot fixture traces."""
import argparse
import json
import math
from pathlib import Path

TICKS=(0,1,60,120,240,480,720)
TOLERANCE=1e-6

def read_trace(path,scope):
    matches=[]
    for line in Path(path).read_text().splitlines():
        try:obj=json.loads(line)
        except json.JSONDecodeError:continue
        if isinstance(obj,dict) and obj.get("scope")==scope:matches.append(obj)
    if len(matches)!=1:raise ValueError("expected exactly one "+scope)
    return matches[0]

def validate(trace,scope):
    if trace.get("scope")!=scope or trace.get("hz")!=240 or trace.get("gameplay_verified") is not False:
        raise ValueError("trace scope mismatch")
    rows=trace["samples"]
    if tuple(r["tick"] for r in rows)!=TICKS:raise ValueError("trace tick mismatch")
    for r in rows:
        for key in ("position","velocity"):
            a=r[key]
            if not isinstance(a,list) or len(a)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) for x in a):
                raise ValueError("invalid vector")
    if scope=="godot_fixture_trace" and trace.get("mesh_mirror_verified") is not True:
        raise ValueError("scene mirror not verified")
    return rows

def compare(native,godot):
    a=validate(native,"native_fixture_trace");b=validate(godot,"godot_fixture_trace")
    maxima={}
    for key in ("position","velocity"):
        maximum=max(abs(x-y) for r,s in zip(a,b) for x,y in zip(r[key],s[key]))
        maxima[key]=maximum
        if maximum>TOLERANCE:raise ValueError(key+" parity failure")
    return dict(scope="native_godot_fixture_parity",samples=len(a),ticks=list(TICKS),
                tolerance=TOLERANCE,max_position_component_error_m=maxima["position"],
                max_velocity_component_error_m_s=maxima["velocity"],
                native_godot_parity_passed=True,mesh_mirror_verified=True,
                gpu_rendering_verified=False,gameplay_verified=False)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("native",type=Path);p.add_argument("godot",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    r=compare(read_trace(a.native,"native_fixture_trace"),read_trace(a.godot,"godot_fixture_trace"))
    data=json.dumps(r,sort_keys=True,allow_nan=False)
    a.output.write_text(data+"\n");print(data)
if __name__=="__main__":main()
