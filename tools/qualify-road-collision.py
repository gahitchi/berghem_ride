# SPDX-License-Identifier: GPL-3.0-only
"""Validate the assembled preview and exercise each canonical triangle in native Jolt."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from geo.world_mesh import decode,sha256,MAX_PAYLOAD
from geo.world_collection import read_bounded,DBGT

def qualify(preview,exe):
    r=json.loads(read_bounded(preview/"preview-receipt.json",2*1024*1024))
    root=preview/"collection"
    raw=read_bounded(root/"collection.json",2*1024*1024)
    m=json.loads(raw)
    if (r.get("collection_available") is not True or r.get("collection_manifest_sha256")!=sha256(raw)
            or m.get("kind")!="same_source_diagnostic_collection"
            or m.get("source_family")!=["road",DBGT,"AC_VEI"]
            or m.get("production_admitted") is not False or m.get("terrain_road_fusion") is not False
            or m["checks"]["positive_area_overlaps"]!=0):
        raise ValueError("preview source or scope mismatch")
    paths=[];total=0;seen=set()
    for part in m["parts"]:
        name=part["id"]
        if not isinstance(name,str) or not re.fullmatch(r"AC_VEI-[0-9]+-[0-9]+",name) or name in seen:
            raise ValueError("invalid part identity")
        seen.add(name)
        path=root/name/"mesh.brmesh"
        data=read_bounded(path,MAX_PAYLOAD)
        mesh=decode(data)
        if (len(data)!=part["payload_bytes"] or sha256(data)!=part["payload_sha256"]
                or len(mesh.triangles)!=part["triangle_count"] or len(mesh.vertices)!=part["vertex_count"]
                or list(mesh.origin)!=m["origin_east_north_height"] or mesh.version!=1):
            raise ValueError("preview mesh mismatch")
        paths.append(path)
        total+=len(mesh.triangles)
    if not 1<=len(paths)<=128 or not 1<=total<=10000 or total!=m["triangles"] or total!=r["triangles"]:
        raise ValueError("invalid preview aggregate")
    p=subprocess.run([str(exe.resolve()),*map(str,paths)],capture_output=True,text=True,timeout=60)
    print(p.stderr,file=sys.stderr,end="")
    try:
        native=json.loads(p.stdout)
    except json.JSONDecodeError:
        native={"passed":False,"error":"missing native aggregate"}
    passed=(p.returncode==0 and native.get("scope")=="native_road_triangle_centroid_rays"
            and native.get("passed") is True and native.get("triangles_tested")==total
            and native.get("parts")==len(paths) and native.get("failed")==0)
    return {"scope":"br01_preview_native_collision","passed":passed,"native_exit":p.returncode,
            "collection_manifest_sha256":sha256(raw),"executable_sha256":hashlib.sha256(exe.read_bytes()).hexdigest(),
            "native":native,"geographic_accuracy_verified":False,"production_admitted":False,
            "gameplay_verified":False}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("preview",type=Path)
    p.add_argument("executable",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    result=qualify(a.preview,a.executable)
    with a.output.open("x") as out:
        json.dump(result,out,sort_keys=True,indent=2,allow_nan=False)
        out.write("\n")
    print(json.dumps(result,sort_keys=True,allow_nan=False))
    return 0 if result["passed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
