#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Build a local BR-01 session from existing pinned data; launch explicitly."""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"output"
GODOT=ROOT.parent/"toolchain/Godot_v4.4.1-stable_linux.x86_64"

def write_new(path,value):
    with path.open("x",encoding="utf-8") as f:
        json.dump(value,f,indent=2,allow_nan=False)
        f.write("\n")

def bounded_json(path,limit=4*1024*1024):
    with path.open("rb") as f:
        data=f.read(limit+1)
    if len(data)>limit:
        raise ValueError("manifest exceeds budget: "+str(path))
    return json.loads(data)

def session_path(value):
    p=Path(value).resolve()
    if not p.is_relative_to(OUT.resolve()) or p==OUT.resolve():
        raise ValueError("session must be below repo/output")
    return p

def prepare(a):
    if a.zone:
        a.regional=True
    target=session_path(a.session)
    if target.exists():
        raise ValueError("session already exists; choose a fresh directory")
    named=ROOT/"cache/san-vigilio/streets.json"
    junction=ROOT/"cache/route-topology/junction.json"
    archive=ROOT/"cache/dbgt-probe/bergamo-dbgt.zip"
    required=[archive] if a.regional else [named,junction,archive]
    mosaic=ROOT/"cache/dtm-probe/source-mosaic.tif"
    mosaic_receipt=ROOT/"cache/dtm-probe/mosaic-audit.json"
    if a.terrain:
        required.extend([mosaic,mosaic_receipt])
    missing=[str(p) for p in required if not p.is_file()]
    if missing:
        raise ValueError("missing existing source cache: "+", ".join(missing))
    if (a.pedestrian_support or a.facade_collision or a.stream_visuals) and a.road_only:
        raise ValueError("environment collision requires overlays")
    if a.navigation and not a.regional:
        raise ValueError("derived navigation requires regional mode")
    target.mkdir(parents=True)
    logs=target/"logs"
    logs.mkdir()
    receipt={"schema_version":1,"scope":"br01_local_session_preparation",
             "status":"blocked","production_admitted":False,"gameplay_verified":False,
             "source_rights_reviewed":False,"stages":[],"terrain_requested":a.terrain,"regional_only":a.regional,
             "pedestrian_radius_m":5 if a.regional else 35,"structure_radius_m":10 if a.regional else 75}
    def stage(name,args,required_stage=True):
        argv=[sys.executable,"-m",*map(str,args)]
        print(name,flush=True)
        result={"name":name,"argv":argv,"required":required_stage,"exit_code":None,"passed":False}
        try:
            with (logs/(name+".log")).open("x",encoding="utf-8") as f:
                p=subprocess.run(argv,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,timeout=1800)
            result.update(exit_code=p.returncode,passed=p.returncode==0)
        except (OSError,subprocess.TimeoutExpired) as exc:
            result["error"]=str(exc)
        receipt["stages"].append(result)
        if not result["passed"]:
            # Retain exact stage logs, and surface the tail in CI/terminal
            # so the first failure is visible without downloading artifacts.
            log=logs/(name+".log")
            if log.is_file():
                with log.open("rb") as f:
                    f.seek(max(0,log.stat().st_size-4096))
                    print(f.read().decode("utf-8",errors="replace"),flush=True)
            print("STAGE_FAILED",name,result["exit_code"],flush=True)
        if required_stage and not result["passed"]:
            raise RuntimeError("required stage failed: "+name)
        return result["passed"]
    try:
        receipt["source_commit"]=subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip()
        road=target/"ride"
        if a.regional:
            args=["geo.regional_ride","--dbgt-archive",archive,"--output",road]
            if a.zone:args.extend(["--zone",a.zone])
            stage("road",args)
        else:
            stage("preview",["geo.br01_preview","--named",named,"--junction",junction,"--dbgt-archive",archive,
                             "--output",target/"preview","--start-m",a.start_m,"--length-m",a.length_m])
            stage("road",["geo.br01_ride_bundle",target/"preview","--named",named,"--junction",junction,"--output",road])
        audit=["geo.br01_route_surface",road,"--output",target/"route-surface.json"]
        if a.terrain:
            audit.extend(["--mosaic",mosaic,"--mosaic-receipt",mosaic_receipt])
        stage("route-surface",audit,True)
        diagnostic=target/"route-surface.json"
        receipt["route_surface_sha256"]=hashlib.sha256(diagnostic.read_bytes()).hexdigest()
        if a.terrain:
            residual=target/"terrain-residuals.json"
            args=["geo.br01_terrain_residuals",road if a.regional else target/"preview",mosaic,mosaic_receipt,
                  "--output",residual]
            if a.regional:args.append("--regional")
            stage("terrain-residuals",args,True)
            evidence=bounded_json(residual)
            if evidence.get("production_admitted") is not False or evidence.get("offset_fitted") is not False:
                raise ValueError("unexpected terrain admission or fitted offset")
            receipt["terrain_residuals_sha256"]=hashlib.sha256(residual.read_bytes()).hexdigest()
        if a.navigation:
            stage("navigation",["geo.br01_navigation",road,"--output",road/"navigation"],True)
            guide=road/"navigation"/"guide.json"
            g=bounded_json(guide,1024*1024)
            if g.get("guide_kind")!="regional_diagnostic_path" or g.get("production_admitted") is not False:
                raise ValueError("invalid derived navigation guide")
            receipt["navigation_guide_sha256"]=hashlib.sha256(guide.read_bytes()).hexdigest()
        if not a.road_only:
            ped_args=["geo.br01_pedestrian_overlay",road,"--dbgt-archive",archive]
            if a.regional:ped_args.extend(["--radius-m","5"])
            stage("pedestrian",ped_args,False)
            if a.pedestrian_support:
                stage("support",["geo.br01_environment",road],True)
            stage("roadside",["geo.br01_roadside",road,"--dbgt-archive",archive],False)
            for name,layer in [("buildings","UN_VOL"),("walls","MU_DIV"),("retaining","MU_SOS")]:
                structure_args=["geo.br01_buildings",road,"--dbgt-archive",archive,"--layer",layer]
                if a.regional:structure_args.extend(["--radius-m","10"])
                stage(name,structure_args,False)
        if a.facade_collision:
            stage("facades",["geo.br01_facades",road],True)
        if a.terrain:
            terrain_args=["geo.br01_terrain_overlay",road,mosaic,mosaic_receipt,"--assume-numeric-alignment"]
            if a.zone:terrain_args.extend(["--radius-m","25","--clip-to-selection"])
            stage("terrain",terrain_args,False)
        if a.stream_visuals:
            argv=["geo.br01_visual_stream",road]
            if a.facade_collision:argv.append("--keep-buildings")
            if any(s["name"]=="terrain" and s["passed"] for s in receipt["stages"]):argv.append("--terrain")
            stage("visual-stream",argv,True)
            stream=road/"stream"/"manifest.json"
            bounded_json(stream)
            receipt["visual_stream_manifest_sha256"]=hashlib.sha256(stream.read_bytes()).hexdigest()
        manifest=bounded_json(road/"manifest.json")
        receipt["road_sha256"]=manifest["payload_sha256"]
        if a.zone:
            receipt["detailed_zone"]=check_zone_binding(manifest,a.zone)
        receipt["status"]="prepared" if all(s["passed"] for s in receipt["stages"]) else "prepared_with_overlay_gaps"
    except (OSError,RuntimeError,ValueError,KeyError,subprocess.SubprocessError) as exc:
        receipt["error"]=str(exc)
    finally:
        write_new(target/"session.json",receipt)
    print("BR01_SESSION",receipt["status"],target)
    return 0 if receipt["status"]=="prepared" else 1

def check_zone_binding(manifest,zone_id):
    # The source registry is checked independently at preparation and launch.
    if zone_id!="colle-aperto-01":
        raise ValueError("unknown session zone")
    path=ROOT/"data"/"zones"/(zone_id+".json")
    raw=path.read_bytes()
    if not 0<len(raw)<=65536:
        raise ValueError("zone registry size")
    zone=json.loads(raw)
    binding={"id":zone_id,"manifest_sha256":hashlib.sha256(raw).hexdigest(),
             "reconstruction_accepted":False}
    if (zone.get("id")!=zone_id or zone.get("schema_version")!=1
            or zone.get("production_admitted") is not False
            or manifest.get("detailed_zone")!=binding
            or manifest.get("selection_bounds")!=zone.get("bounds")
            or manifest.get("source_member_sha256")!=zone.get("source_member_sha256")
            or manifest.get("spawn_evidence",{}).get("registered_core_corridor_checked") is not True):
        raise ValueError("ride zone binding mismatch")
    return binding

def launch(a):
    target=session_path(a.session)
    receipt=bounded_json(target/"session.json")
    status=receipt.get("status")
    if receipt.get("production_admitted") is not False or status not in ("prepared","prepared_with_overlay_gaps"):
        raise ValueError("session is not prepared")
    if status=="prepared_with_overlay_gaps" and not a.allow_overlay_gaps:
        raise ValueError("overlay gaps require explicit --allow-overlay-gaps")
    road=target/"ride"
    m=bounded_json(road/"manifest.json",32*1024*1024)
    if m.get("kind")!="br01_experimental_road_riding" or m.get("production_admitted") is not False or m.get("payload_sha256")!=receipt.get("road_sha256"):
        raise ValueError("road manifest mismatch")
    if "detailed_zone" in receipt or "detailed_zone" in m:
        binding=receipt.get("detailed_zone")
        if not isinstance(binding,dict) or check_zone_binding(m,binding.get("id"))!=binding:
            raise ValueError("session zone identity mismatch")
    with (road/"mesh.brmesh").open("rb") as f:
        data=f.read(4*1024*1024+1)
    if len(data)>4*1024*1024 or len(data)!=m.get("payload_bytes") or hashlib.sha256(data).hexdigest()!=m["payload_sha256"]:
        raise ValueError("road payload mismatch")
    if "route_surface_sha256" in receipt:
        diagnostic=target/"route-surface.json"
        with diagnostic.open("rb") as f:
            raw=f.read(64*1024*1024+1)
        if len(raw)>64*1024*1024 or hashlib.sha256(raw).hexdigest()!=receipt["route_surface_sha256"]:
            raise ValueError("route surface diagnostic changed")
        audit=json.loads(raw)
        if audit.get("road_payload_sha256")!=m["payload_sha256"] or audit.get("production_admitted") is not False:
            raise ValueError("route surface diagnostic identity mismatch")
    if "terrain_residuals_sha256" in receipt:
        residual=target/"terrain-residuals.json"
        with residual.open("rb") as f:
            raw=f.read(4*1024*1024+1)
        if len(raw)>4*1024*1024 or hashlib.sha256(raw).hexdigest()!=receipt["terrain_residuals_sha256"]:
            raise ValueError("terrain residual evidence changed")
        evidence=json.loads(raw)
        if evidence.get("production_admitted") is not False or evidence.get("offset_fitted") is not False:
            raise ValueError("terrain residual admission mismatch")
        if receipt.get("regional_only") and evidence.get("road_payload_sha256")!=m["payload_sha256"]:
            raise ValueError("regional terrain residual road identity mismatch")
    godot=Path(a.godot).expanduser().resolve()
    version=subprocess.check_output([str(godot),"--version"],text=True,timeout=15).strip()
    if version!="4.4.1.stable.official.49a5bc7b6":
        raise ValueError("pinned Godot 4.4.1 executable required: "+version)
    if not (ROOT/"game/bin/libbr_extension.so").is_file():
        raise ValueError("native extension missing; build the current checkout first")
    flags=["--road-preview","--powertrain-candidate"]
    if not a.raw:
        flags.extend(["--lean-assist","--progressive-clutch"])
    if any(s["name"]=="terrain" and s["passed"] for s in receipt["stages"]):
        flags.append("--terrain-preview")
    if a.terrain_support:
        if not receipt.get("detailed_zone") or not any(s["name"]=="terrain" and s["passed"] for s in receipt["stages"]):
            raise ValueError("experimental terrain support requires prepared registered-zone terrain")
        terrain=road/"terrain"/"terrain.json"
        with terrain.open("rb") as file:raw=file.read(4*1024*1024+1)
        if len(raw)>4*1024*1024:raise ValueError("terrain manifest budget")
        flags.append("--terrain-support="+hashlib.sha256(raw).hexdigest())
    if any(s["name"]=="support" and s["passed"] for s in receipt["stages"]):
        flags.append("--pedestrian-support")
    if any(s["name"]=="facades" and s["passed"] for s in receipt["stages"]):
        flags.append("--facade-collision")
    if any(s["name"]=="visual-stream" and s["passed"] for s in receipt["stages"]):
        stream=road/"stream"/"manifest.json"
        bounded_json(stream)
        sha=hashlib.sha256(stream.read_bytes()).hexdigest()
        if sha!=receipt.get("visual_stream_manifest_sha256"):
            raise ValueError("visual stream manifest changed")
        flags.append("--visual-stream="+sha)
    if any(s["name"]=="navigation" and s["passed"] for s in receipt["stages"]):
        guide=road/"navigation"/"guide.json"
        with guide.open("rb") as f:
            raw=f.read(1024*1024+1)
        if len(raw)>1024*1024 or hashlib.sha256(raw).hexdigest()!=receipt.get("navigation_guide_sha256"):
            raise ValueError("navigation guide changed")
        g=json.loads(raw)
        if (g.get("guide_kind")!="regional_diagnostic_path" or g.get("road_payload_sha256")!=m["payload_sha256"]
                or g.get("origin_east_north_height")!=m["origin_east_north_height"]
                or g.get("production_admitted") is not False):
            raise ValueError("navigation guide identity mismatch")
        flags.append("--navigation-guide="+receipt["navigation_guide_sha256"])
    if a.brake_assets:
        flags.append("--brake-assets="+str(Path(a.brake_assets).resolve()))
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    command=[str(godot),"--path",str(ROOT/"game")]
    if a.headless_smoke:
        if not receipt.get("detailed_zone") or a.raw or a.speed!=0 or a.brake_assets:
            raise ValueError("focused smoke requires default assisted zone session at rest")
        command.extend(["--headless","--script","res://qualify_colle_aperto.gd"])
    else:
        command.append("res://jolt_bike_viewer.tscn")
    argv=[*command,"--",str(road),str(a.speed),*flags]
    info={"argv":argv,"godot_version":version,"road_sha256":m["payload_sha256"],
          "headless_smoke":a.headless_smoke,"terrain_support_requested":a.terrain_support,"prepared_status":status,
          "source_commit":subprocess.check_output(["git","rev-parse","HEAD"],cwd=ROOT,text=True).strip(),
          "production_admitted":False,"gameplay_verified":False,"exit_code":None}
    log=target/"logs"/("launch-"+stamp+".log")
    print("BR01_LAUNCH",log,flush=True)
    try:
        with log.open("x",encoding="utf-8") as f:
            p=subprocess.run(argv,cwd=ROOT,stdout=f,stderr=subprocess.STDOUT,timeout=90 if a.headless_smoke else None)
        info["exit_code"]=p.returncode
        if a.headless_smoke:
            rows=[]
            for line in log.read_text(encoding="utf-8",errors="replace").splitlines():
                if line.startswith("{"):
                    try: row=json.loads(line)
                    except ValueError: continue
                    if isinstance(row,dict) and row.get("scope")=="colle_aperto_runtime_smoke":rows.append(row)
            valid=(p.returncode==0 and len(rows)==1 and rows[0].get("passed") is True
                   and rows[0].get("road_sha256")==m["payload_sha256"]
                   and rows[0].get("gameplay_verified") is False
                   and rows[0].get("powered_drive_verified") is True
                   and rows[0].get("brake_stop_verified") is True
                   and (not a.terrain_support or rows[0].get("terrain_support_parts",0)>0))
            info["runtime_smoke_passed"]=valid
            if valid:info["runtime_smoke"]=rows[0]
            print(log.read_text(encoding="utf-8",errors="replace")[-12000:],flush=True)
            return 0 if valid else 1
        return p.returncode
    finally:
        write_new(target/"logs"/("launch-"+stamp+".json"),info)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    a=sub.add_parser("prepare")
    a.add_argument("session")
    a.add_argument("--start-m",type=float,default=0.)
    a.add_argument("--length-m",type=float,default=200.)
    a.add_argument("--road-only",action="store_true")
    a.add_argument("--stream-visuals",action="store_true",help="load noncollision scenery in bounded spatial batches")
    a.add_argument("--facade-collision",action="store_true",help="opt in to source-derived chassis-only facade collision")
    a.add_argument("--pedestrian-support",action="store_true",help="explicit experimental collision for accepted pedestrian surfaces")
    a.add_argument("--regional",action="store_true",help="select a bounded source road patch without municipal street service")
    a.add_argument("--zone",choices=("colle-aperto-01",),help="use registered MVP zone; implies regional mode")
    a.add_argument("--navigation",action="store_true",help="prepare a derived regional HUD guide (required when requested)")
    a.add_argument("--terrain",action="store_true",help="opt in to unverified numeric terrain registration")
    a=sub.add_parser("launch")
    a.add_argument("session")
    a.add_argument("--godot",default=str(GODOT))
    a.add_argument("--speed",type=float,default=0.)
    a.add_argument("--raw",action="store_true")
    a.add_argument("--allow-overlay-gaps",action="store_true")
    a.add_argument("--brake-assets")
    a.add_argument("--headless-smoke",action="store_true",help="run actual zone scene integration checks, not interactive play")
    a.add_argument("--terrain-support",action="store_true",help="explicit experimental collision on the exact visual terrain; vertical seams unqualified")
    args=p.parse_args()
    try:
        return prepare(args) if args.action=="prepare" else launch(args)
    except (OSError,ValueError,RuntimeError,KeyError,subprocess.SubprocessError) as exc:
        print("BR01_SESSION BLOCKED:",exc,file=sys.stderr)
        return 2

if __name__=="__main__":
    raise SystemExit(main())
