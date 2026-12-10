# SPDX-License-Identifier: GPL-3.0-only
"""Run inside Blender: authoring scene -> self-contained local GLB candidate.

This is asset packaging, not photogrammetry, factory CAD or calibration.
No geometric scaling/fitting is performed. Evidence and release admission are
independent from successful export.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import shutil
import sys
import tempfile
import bpy
from mathutils import Vector

PARTS=("BR_CHASSIS","BR_FRONT_WHEEL","BR_REAR_WHEEL","BR_STEERING",
       "BR_FORK_UPPER","BR_FORK_LOWER","BR_SWINGARM","BR_REAR_SHOCK",
       "BR_INSTRUMENTS","BR_MIRRORS","BR_LIGHTS","BR_EXHAUST")
LANDMARKS=("BR_REAR_AXLE","BR_FRONT_AXLE","BR_SEAT_REFERENCE",
           "BR_STEER_TOP","BR_STEER_BOTTOM","BR_SWINGARM_PIVOT",
           "BR_LEFT_GRIP","BR_RIGHT_GRIP","BR_LEFT_PEG","BR_RIGHT_PEG")
MAX_BYTES=128*1024*1024

def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(1024*1024),b""):h.update(chunk)
    return h.hexdigest()

def point(obj):
    # Blender X left, Y rear, Z up -> glTF X left, Y up, Z forward.
    p=obj.matrix_world.translation
    return [float(p.x),float(p.z),float(-p.y)]

def number(x):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x):
        raise ValueError("invalid numeric evidence")
    return float(x)

def provenance(path):
    if path.stat().st_size>1024*1024:raise ValueError("provenance budget")
    d=json.loads(path.read_text())
    if d.get("schema_version")!=1 or d.get("target")!="2024 Italian ZT125-U blue/orange factory stock":
        raise ValueError("target identity missing")
    if d.get("asset_origin") not in ("manufacturer_geometry","original_manual_reconstruction","owner_photogrammetry","mixed_original_reconstruction"):
        raise ValueError("asset origin must be declared")
    if d.get("redistribution_status") not in ("unreviewed_local_only","permission_documented_pending_review"):
        raise ValueError("rights not declared")
    if not isinstance(d.get("sources"),list) or not d["sources"]:
        raise ValueError("sources required")
    for s in d["sources"]:
        if not isinstance(s,dict) or not all(isinstance(s.get(k),str) and s[k].strip() for k in ("reference","scope","rights")):
            raise ValueError("incomplete source record")
    return d

def export(output,source_path):
    d=provenance(source_path)
    scene=bpy.context.scene
    if scene.unit_settings.system!="METRIC" or scene.unit_settings.scale_length!=1.0:
        raise ValueError("author in metres (metric, unit scale 1), no automatic rescaling")
    root=bpy.data.objects.get("BR_MOTORCYCLE")
    if root is None or root.type!="EMPTY" or root.parent is not None or root.name not in scene.objects:
        raise ValueError("standalone BR_MOTORCYCLE root empty required")
    if any(abs(root.matrix_world[i][j]-(1. if i==j else 0.))>1e-6 for i in range(4) for j in range(4)):
        raise ValueError("root transform must be identity")
    objects=[root,*root.children_recursive]
    if len(objects)>4096:raise ValueError("object budget")
    by_name={o.name:o for o in objects}
    for name in PARTS:
        obj=by_name.get(name)
        if obj is None or obj.type!="EMPTY" or obj.parent!=root:
            raise ValueError("missing direct mechanical group "+name)
        if not any(o.type=="MESH" for o in obj.children_recursive):
            raise ValueError("empty mechanical group "+name)
    for name in LANDMARKS:
        obj=by_name.get(name)
        if obj is None or obj.type!="EMPTY" or obj.children:
            raise ValueError("missing leaf landmark "+name)
    # No cameras, lights, hidden geometry, physics or unrelated scene objects.
    for obj in objects:
        if obj.type not in ("EMPTY","MESH") or obj.hide_render or obj.hide_get():
            raise ValueError("unsupported or hidden object "+obj.name)
        if any(not math.isfinite(float(x)) for row in obj.matrix_world for x in row):
            raise ValueError("nonfinite transform")
        if obj.type=="MESH":
            a=obj.parent
            while a is not None and a.parent!=root:a=a.parent
            if a is None or a.name not in PARTS:raise ValueError("mesh outside mechanical groups")
    anchors={k:point(by_name[k]) for k in LANDMARKS}
    rear,front=anchors["BR_REAR_AXLE"],anchors["BR_FRONT_AXLE"]
    if abs(rear[0])>1e-5 or abs(front[0])>1e-5 or abs(rear[2])>1e-5 or min(rear[1],front[1])<=0 or front[2]<=0:
        raise ValueError("rear axle at X=Z=0, centerline X=0, front +Z, ground Y=0")
    measured={"wheelbase_m":front[2]-rear[2],"seat_reference_height_m":anchors["BR_SEAT_REFERENCE"][1],
              "axle_center_distance_m":math.dist(rear,front)}
    dg=bpy.context.evaluated_depsgraph_get()
    lo=[math.inf]*3;hi=[-math.inf]*3;vertices=triangles=0
    for obj in objects:
        if obj.type!="MESH":continue
        ev=obj.evaluated_get(dg)
        mesh=ev.to_mesh()
        try:
            mesh.calc_loop_triangles()
            vertices+=len(mesh.vertices);triangles+=len(mesh.loop_triangles)
            if vertices>1000000 or triangles>1000000:raise ValueError("authoring geometry budget")
            for v in mesh.vertices:
                p=ev.matrix_world@v.co
                q=(p.x,p.z,-p.y)
                if not all(math.isfinite(x) for x in q):raise ValueError("nonfinite vertex")
                for i,x in enumerate(q):lo[i]=min(lo[i],x);hi[i]=max(hi[i],x)
        finally:ev.to_mesh_clear()
    if not triangles or any(not math.isfinite(x) for x in lo+hi) or any(abs(x)>5 for x in lo+hi):
        raise ValueError("invalid motorcycle envelope")
    measured.update(length_m=hi[2]-lo[2],width_m=hi[0]-lo[0],height_m=hi[1]-lo[1])
    if not .8<=measured["wheelbase_m"]<=2.0 or not 1.3<=measured["length_m"]<=3 or not .4<=measured["width_m"]<=1.5:
        raise ValueError("implausible metric envelope")
    # Compare against owner-supplied Italian U manual p44 nominal values.
    # This is not a measured physical-bike tolerance certificate.
    candidate={"wheelbase_m":1.355,"length_m":2.0,"width_m":.845,"seat_reference_height_m":.790}
    differences={k:measured[k]-v for k,v in candidate.items()}
    if output.exists():raise ValueError("output exists")
    output.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".replica-",dir=output.parent))
    try:
        bpy.ops.object.select_all(action="DESELECT")
        for obj in objects:obj.select_set(True)
        bpy.context.view_layer.objects.active=root
        glb=stage/"motorcycle.glb"
        status=bpy.ops.export_scene.gltf(filepath=str(glb),export_format="GLB",
            use_selection=True,export_yup=True,export_apply=True,export_extras=False,
            export_animations=False,export_cameras=False,export_lights=False)
        if "FINISHED" not in status or not 0<glb.stat().st_size<=MAX_BYTES:
            raise ValueError("GLB export failed or exceeded budget")
        manifest={"schema_version":1,"kind":"zt125u_replica_asset_candidate",
            "target":d["target"],"asset_origin":d["asset_origin"],"sources":d["sources"],
            "redistribution_status":d["redistribution_status"],"redistribution_admitted":False,
            "geometry_verified":False,"exact_replica_verified":False,"physics_admitted":False,
            "coordinate_frame":"metres; X left, Y up, Z forward; ground Y=0, rear axle X=Z=0",
            "payload_sha256":digest(glb),"payload_bytes":glb.stat().st_size,
            "authoring_blend_sha256":digest(Path(bpy.data.filepath)),
            "blender_version":bpy.app.version_string,"parts":list(PARTS),"landmarks":anchors,
            "model_measurements":measured,"model_bounds_min":lo,"model_bounds_max":hi,
            "candidate_reference":candidate,"candidate_reference_document":"profiles/bikes/zontes-zt125-u-2024-italian-manual.json","candidate_reference_sha256":"1917c5eaa0787916c9e76811d4c0bbfc6dc5d455b41b29965e28b5d45720c390",
            "model_minus_reference_m":differences,"evaluated_authoring_vertices":vertices,
            "evaluated_authoring_triangles":triangles}
        (stage/"manifest.json").write_text(json.dumps(manifest,indent=2,sort_keys=True,allow_nan=False)+"\n")
        if output.exists():raise ValueError("destination appeared")
        stage.rename(output)
        print(json.dumps({"scope":manifest["kind"],"sha256":manifest["payload_sha256"],
            "measurements":measured,"exact_replica_verified":False},sort_keys=True))
    except BaseException:
        shutil.rmtree(stage,ignore_errors=True)
        raise

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--provenance",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    if not bpy.data.filepath:raise SystemExit("save the original authoring blend file first")
    export(a.output.resolve(),a.provenance.resolve())
