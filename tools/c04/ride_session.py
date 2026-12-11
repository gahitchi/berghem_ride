# SPDX-License-Identifier: GPL-3.0-only
"""Package the exact qualified C04 geometry for the existing native diagnostic.
Only the BRMESH version word changes: v1 already requires material 0 and
upward-facing triangles. No mesh regeneration, new physics, or admission.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import numpy as np
from geo.world_mesh import decode, encode, Mesh

GROUND="f82edc60873827a572640c65d0a113ed5f8d51d4854f84bb9ac35ff61eca0905"
NATIVE="815b57c83ae1ceb0599ea202fcd55fd847a98de12320c34069e033d77433963f"
STREET="945962c728900f721405c757e28b8bd154e944d559017a2c3ca984b20295d94f"
LANDMARKS="ceb7a0c8c71c7f110655dde00aa72d295d3f04bcd1970733797b9577dce5c6d5"
STREET_RECEIPT="a4f831f87de690768451e008d1e1bcf26a3afe51349160d8b10239f17ee6079c"
LANDMARK_RECEIPT="34e20afa6a078af498ba321f7a9acd45670917c5b8bedc325ab8d0c2b3c02c6d"
SPAWN=[161.4814480630448,100.882688655518,-0.9222448709844101,-0.3866062569888759]
ROOT=Path(__file__).resolve().parents[2]

def sha(b):return hashlib.sha256(b).hexdigest()

def read(p,pin,limit=12*1024*1024):
    if not p.is_file() or p.stat().st_size>limit:raise ValueError("input size: "+str(p))
    b=p.read_bytes()
    if sha(b)!=pin:raise ValueError("input digest: "+str(p))
    return b

def prepare(a):
    old=read(a.ground/"mesh.brmesh",GROUND,4*1024*1024)
    sr=json.loads(read(a.street/"receipt.json",STREET_RECEIPT))
    lr=json.loads(read(a.landmarks/"receipt.json",LANDMARK_RECEIPT))
    street=read(a.street/"street-material-preview.glb",STREET)
    landmarks=read(a.landmarks/"landmarks-provisional.glb",LANDMARKS)
    if (sr["ground_sha256"]!=GROUND or sr["street_glb_sha256"]!=STREET or lr["glb_sha256"]!=LANDMARKS or sr["spawn"]["local_spawn_xz_heading"]!=SPAWN or sr["production_admitted"] is not False or lr["production_admitted"] is not False):raise ValueError("source binding")
    q=decode(old)
    if q.version!=2 or len(q.vertices)!=23803 or len(q.triangles)!=47090 or tuple(q.origin)!=(551120.,5061740.,360.):raise ValueError("ground identity")
    # Use the established codec and confirm that the only altered bytes
    # are the schema version word. All source keys and positions unchanged.
    native=encode(Mesh(q.origin,q.vertices,q.triangles,1))
    if native!=old[:8]+struct.pack("<I",1)+old[12:] or sha(native)!=NATIVE:raise ValueError("native encoding changed geometry")
    nq=decode(native)
    if nq.vertices!=q.vertices or nq.triangles!=q.triangles:raise ValueError("native codec roundtrip")
    v=np.asarray([r[:3] for r in q.vertices],dtype=np.float64)
    t=np.asarray([r[:3] for r in q.triangles],dtype=np.int64)
    normals=np.cross(v[t[:,1]]-v[t[:,0]],v[t[:,2]]-v[t[:,0]])
    if np.any(normals[:,1]<=0) or not np.isfinite(v).all() or any(r[3]!=0 for r in q.triangles):raise ValueError("invalid native ground")
    probes=v[t].mean(axis=1).astype("<f4").tobytes()
    m={"kind":"c04_continuous_ground_ride_diagnostic","source_ground_sha256":GROUND,
       "payload_sha256":NATIVE,"payload_bytes":len(native),"origin_east_north_height":list(q.origin),
       "vertex_count":len(v),"triangle_count":len(t),"spawn":SPAWN,"probe_count":len(t),
       "probe_sha256":sha(probes),"street_sha256":STREET,"landmarks_sha256":LANDMARKS,
       "street_receipt_sha256":STREET_RECEIPT,"landmark_receipt_sha256":LANDMARK_RECEIPT,
       "structure_collision_enabled":False,"geographic_accuracy_verified":False,
       "vertical_datum_verified":False,"production_admitted":False,
       "attribution":["Regione Lombardia DBGT, CC BY 4.0","© OpenStreetMap contributors, ODbL 1.0, https://www.openstreetmap.org/copyright"]}
    a.output.mkdir(parents=True,exist_ok=False)
    for name,b in (("mesh.brmesh",native),("ground-probes.f32",probes),("street-material-preview.glb",street),("landmarks-provisional.glb",landmarks)):
        (a.output/name).write_bytes(b)
    (a.output/"manifest.json").write_text(json.dumps(m,indent=2,sort_keys=True,allow_nan=False)+"\n")
    (a.output/"README.txt").write_text("C04 diagnostic. Unified native ground, unverified elevations; buildings, trees and landmarks have NO collision. No gameplay or geographic admission.\n"+"\n".join(m["attribution"])+"\n")
    print(json.dumps(m,sort_keys=True))

def launch(a):
    root=a.session.resolve()
    raw=(root/"manifest.json").read_bytes()
    if len(raw)>65536:raise ValueError("manifest budget")
    m=json.loads(raw)
    if m.get("kind")!="c04_continuous_ground_ride_diagnostic" or m.get("payload_sha256")!=NATIVE or m.get("production_admitted") is not False or m.get("spawn")!=SPAWN:raise ValueError("session identity")
    argv=[str(a.godot.resolve()),"--path",str(ROOT/"game")]
    if a.headless_smoke:argv+=["--headless","--script","res://qualify_colle_aperto.gd"]
    else:argv+=["res://jolt_bike_viewer.tscn"]
    argv+=["--",str(root),"--road-preview","--powertrain-candidate","--lean-assist","--progressive-clutch","--c04-preview="+sha(raw)]
    if a.headless_smoke:
        return subprocess.run(argv,timeout=180,check=False).returncode
    return subprocess.run(argv,check=False).returncode

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="action",required=True)
    b=sub.add_parser("prepare")
    for x in ("ground","street","landmarks","output"):b.add_argument("--"+x,type=Path,required=True)
    l=sub.add_parser("launch");l.add_argument("session",type=Path);l.add_argument("--godot",type=Path,required=True);l.add_argument("--headless-smoke",action="store_true")
    a=p.parse_args()
    if a.action=="prepare":prepare(a);return 0
    return launch(a)
if __name__=="__main__":sys.exit(main())
