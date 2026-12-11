# SPDX-License-Identifier: GPL-3.0-only
"""Native environmental collision qualification, with distinct synthetic and DBGT scopes."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

from geo.br01_native_motion import fixture_payload, validate_trace
from geo.br01_pedestrian_overlay import road_identity, read_pedestrian, footprint
from geo.world_mesh import Mesh, encode, decode, sha256, MAX_PAYLOAD
from geo.world_collection import read_bounded, DBGT

TICKS=480


def plane(a,b,version=1):
    return Mesh((0.,0.,0.),((a,0.,-5.,0),(a,0.,5.,1),(b,0.,-5.,2),(b,0.,5.,3)),
                ((0,1,2,0,0),(2,1,3,0,0)),version)


def wall():
    # Normal faces the incoming +X rider. An explicit synthetic obstacle,
    # never used as a reconstruction of any actual Bergamo building.
    return Mesh((0.,0.,0.),((2.5,0.,-5.,0),(2.5,0.,5.,1),(2.5,3.,5.,2),(2.5,3.,-5.,3)),
                ((0,1,2,0,0),(0,2,3,0,0)),2)


def case(exe,road,spawn,out,name,support=None,facade=None):
    argv=[str(exe.resolve()),str(road.resolve()),str(TICKS),"2",
          "0","0","0","0","0","0","--road-spawn="+",".join(map(str,spawn)),
          "--every-tick","--lean-assist"]
    for key,path in (("support",support),("facade",facade)):
        if path is not None:argv.append("--"+key+"-mesh="+str(path.resolve()))
    p=subprocess.run(argv,capture_output=True,timeout=60)
    (out/(name+".stderr.txt")).write_bytes(p.stderr)
    if len(p.stdout)>8*1024*1024:raise ValueError("environment trace budget")
    (out/(name+".jsonl")).write_bytes(p.stdout)
    if p.returncode!=0:raise ValueError("native environment execution failed: "+name)
    rows=[json.loads(line) for line in p.stdout.splitlines()]
    validate_trace(rows,TICKS,True)
    ground_mesh=decode(read_bounded(road,MAX_PAYLOAD))
    support_mesh=decode(read_bounded(support,MAX_PAYLOAD)) if support else None
    counts=[0,0];transitions=[0,0];previous=[None,None]
    for r in rows:
        if r.get("pedestrian_support_loaded") is not (support is not None) or r.get("facade_collision_loaded") is not (facade is not None):
            raise ValueError("native environment load state mismatch")
        for i,w in enumerate(r["wheels"]):
            if not w["contact"]:
                previous[i]=None
                continue
            surface=w.get("contact_surface");index=w.get("contact_triangle")
            mesh=ground_mesh if surface==1 else support_mesh if surface==2 else None
            if mesh is None or type(index) is not int or not 0<=index<len(mesh.triangles):
                raise ValueError("invalid environment contact identity")
            if surface==2:counts[i]+=1
            if previous[i] is not None and previous[i]!=surface:transitions[i]+=1
            previous[i]=surface
    first=rows[0]["position"]
    dx,dz=spawn[2:]
    progress=[(r["position"][0]-first[0])*dx+(r["position"][2]-first[2])*dz for r in rows]
    return {"scenario":name,"road_sha256":sha256(read_bounded(road,MAX_PAYLOAD)),
            "support_sha256":None if support is None else sha256(read_bounded(support,MAX_PAYLOAD)),
            "facade_sha256":None if facade is None else sha256(read_bounded(facade,MAX_PAYLOAD)),
            "ticks":TICKS,"native_execution_passed":True,
            "max_forward_displacement_m":max(progress),"final_forward_displacement_m":progress[-1],
            "support_contact_ticks":counts,"road_support_transitions":transitions,
            "wheel_contact_fraction":[sum(r["wheels"][i]["contact"] for r in rows[60:])/len(rows[60:]) for i in range(2)]}


def fixture(exe,out):
    paths={}
    for name,payload in (("full",fixture_payload()),("road",encode(plane(-10.,2.))),
                         ("support",encode(plane(2.,40.,2))),("facade",encode(wall()))):
        paths[name]=out/(name+".brmesh")
        paths[name].write_bytes(payload)
    spawn=[0.,0.,1.,0.]
    clear=case(exe,paths["full"],spawn,out,"clear")
    barrier=case(exe,paths["full"],spawn,out,"barrier",facade=paths["facade"])
    support=case(exe,paths["road"],spawn,out,"support",support=paths["support"])
    # The initial chassis center is about x=.6775. A center at x=2.5
    # would already cross the barrier plane. This is a conservative
    # center-motion check, not a penetration/deformation measurement.
    gates={"clear_run_progress":clear["max_forward_displacement_m"]>2.5,
           "barrier_limits_center_motion":barrier["max_forward_displacement_m"]<1.85,
           "barrier_reduces_progress":clear["max_forward_displacement_m"]-barrier["max_forward_displacement_m"]>1.,
           "both_wheels_observed_on_support":min(support["support_contact_ticks"])>0,
           "both_wheels_cross_native_surface_boundary":min(support["road_support_transitions"])>0}
    return {"source_kind":"synthetic_engineering_fixture","scenarios":[clear,barrier,support],
            "experimental_gates":gates,"candidate_collision_passed":all(gates.values())}


def verified_overlay(road,manifest,ground,kind):
    root=road/kind
    raw=read_bounded(root/"manifest.json",4*1024*1024)
    m=json.loads(raw)
    data=read_bounded(root/"mesh.brmesh",MAX_PAYLOAD)
    q=decode(data)
    expected={"support":"br01_experimental_pedestrian_support","facades":"br01_experimental_facade_collision"}[kind]
    if (m.get("kind")!=expected or m.get("source_member_sha256")!=DBGT
            or m.get("road_payload_sha256")!=manifest["payload_sha256"]
            or m.get("production_admitted") is not False or m.get("collision_candidate") is not True
            or m.get("surface_overlap_checked") is not True or q.version!=2 or q.origin!=ground.origin
            or m.get("origin_east_north_height")!=list(q.origin)
            or m.get("payload_bytes")!=len(data) or m.get("payload_sha256")!=sha256(data)
            or m.get("vertex_count")!=len(q.vertices) or m.get("triangle_count")!=len(q.triangles)):
        raise ValueError("environment bundle identity mismatch: "+kind)
    ped=read_pedestrian(road,manifest["payload_sha256"],ground.origin)
    if m.get("pedestrian_manifest_sha256")!=(None if ped is None else ped[1]):
        raise ValueError("pedestrian source manifest mismatch")
    if kind=="support":
        if ped is None or footprint(q).intersection(footprint(ground)).area>0:
            raise ValueError("support source or overlap mismatch")
    else:
        if m.get("chassis_only") is not True or m.get("buildings_manifest_sha256")!=sha256(read_bounded(road/"buildings"/"buildings.json",4*1024*1024)):
            raise ValueError("facade source manifest mismatch")
    return root/"mesh.brmesh",{"manifest_sha256":sha256(raw),"payload_sha256":sha256(data),
                              "triangles":len(q.triangles),"selected_parts":len(m["selected_parts"]),
                              "rejected_parts":len(m["rejected_parts"])}


def prepare_regional(road,archive,out):
    # Reuse the production-candidate compilers and explicitly preserve
    # their accepted/rejected accounting. A rejected source feature is
    # not a failed compiler, but an absent/invalid bundle is a failure.
    from geo.br01_pedestrian_overlay import build as build_pedestrian
    from geo.br01_environment import build as build_support
    from geo.br01_buildings import build as build_buildings
    from geo.br01_facades import build as build_facades
    stages=(
        ("pedestrian",lambda:build_pedestrian(road,archive,5.)),
        ("support",lambda:build_support(road)),
        ("buildings",lambda:build_buildings(road,archive,10.,"UN_VOL")),
        ("facades",lambda:build_facades(road)),
    )
    for name,build in stages:
        r=build()
        summary={k:r[k] for k in ("kind","payload_bytes","triangle_count","vertex_count",
                                  "scanned_features","selected_features","payload_sha256") if k in r}
        for k in ("accepted_features","compiled_features","rejected_features","selected_parts","rejected_parts","parts"):
            if k in r:summary[k]=len(r[k]) if isinstance(r[k],list) else r[k]
        (out/(name+"-compile.json")).write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
        print(json.dumps({"stage":name,**summary},allow_nan=False),flush=True)


def regional(exe,road,out):
    manifest,ground=road_identity(road)
    support,se=verified_overlay(road,manifest,ground,"support")
    facade,fe=verified_overlay(road,manifest,ground,"facades")
    result=case(exe,road/"mesh.brmesh",manifest["spawn"],out,"combined_environment",
                support=support,facade=facade)
    return {"source_kind":"pinned_regional_road_bundle","scenarios":[result],
            "source_collision_bundles":{"support":se,"facades":fe},
            "candidate_collision_passed":None,
            "interpretation":"Native combined load and motion only; contact with each overlay is not guaranteed."}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("executable",type=Path)
    p.add_argument("--road",type=Path,help="verified real road with prepared support and facades; otherwise synthetic fixture")
    p.add_argument("--dbgt-archive",type=Path,help="compile source collision candidates before real-road execution")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    if a.dbgt_archive and not a.road:p.error("--dbgt-archive requires --road")
    a.output.mkdir(parents=True,exist_ok=False)
    report={"scope":"br01_native_environment_collision","production_admitted":False,
            "gameplay_verified":False,"terrain_collision_enabled":False,
            "executable_sha256":hashlib.sha256(a.executable.read_bytes()).hexdigest()}
    try:
        if a.dbgt_archive:prepare_regional(a.road,a.dbgt_archive,a.output)
        report.update(regional(a.executable,a.road,a.output) if a.road else fixture(a.executable,a.output))
        report["execution_passed"]=True
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,OverflowError,subprocess.TimeoutExpired) as e:
        report.update(execution_passed=False,error=str(e))
    (a.output/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps(report,allow_nan=False))
    return 0 if report["execution_passed"] and report.get("candidate_collision_passed") is not False else 1


if __name__=="__main__":
    sys.exit(main())
