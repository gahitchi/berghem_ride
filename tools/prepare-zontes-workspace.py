# SPDX-License-Identifier: GPL-3.0-only
"""Blender metric reference guides, not an actual reconstructed motorcycle.
Run inside Blender from an empty scene. Creates no exportable fake bodywork.
Optional metric landmarks from the calibrated OpenCV reconstruction tool.
"""
import argparse
import json
import math
from pathlib import Path
import sys
import bpy
from mathutils import Vector

def to_blender(p):
    return (p[0],-p[2],p[1])
def empty(name,parent,p=(0,0,0),size=.025):
    o=bpy.data.objects.new(name,None)
    bpy.context.collection.objects.link(o)
    o.parent=parent
    o.location=to_blender(p)
    o.empty_display_type="PLAIN_AXES"
    o.empty_display_size=size
    return o
def curve(name,parent,points,closed=False):
    data=bpy.data.curves.new(name,"CURVE")
    data.dimensions="3D"
    data.bevel_depth=.0007
    data.bevel_resolution=1
    s=data.splines.new("POLY")
    s.points.add(len(points)-1)
    for p,q in zip(s.points,points):p.co=(*to_blender(q),1)
    s.use_cyclic_u=closed
    o=bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(o)
    o.parent=parent
    return o
def circle(name,parent,z,y,r,x=0):
    return curve(name,parent,[(x,y+r*math.cos(2*math.pi*i/128),z+r*math.sin(2*math.pi*i/128)) for i in range(128)],True)
def make(path,landmarks):
    if len(bpy.context.scene.objects):raise ValueError("start from an empty scene; refusing to overwrite authoring data")
    bpy.context.scene.unit_settings.system="METRIC"
    bpy.context.scene.unit_settings.scale_length=1
    root=empty("BR_MOTORCYCLE",None)
    root["geometry_verified"]=False
    groups=("BR_CHASSIS","BR_FRONT_WHEEL","BR_REAR_WHEEL","BR_STEERING","BR_FORK_UPPER","BR_FORK_LOWER","BR_SWINGARM","BR_REAR_SHOCK","BR_INSTRUMENTS","BR_MIRRORS","BR_LIGHTS","BR_EXHAUST")
    for group in groups:empty(group,root)
    # Guides are deliberately outside the export root hierarchy.
    guides=empty("REFERENCE_ONLY_NOT_ASSET",None)
    guides["reference_status"]="nominal unloaded tire envelope; not actual wheel or suspension measurement"
    for label,z,r,w in [("REAR",0.,.3069,.130),("FRONT",1.355,.2929,.110)]:
        empty("CANDIDATE_"+label+"_AXLE",guides,(0,r,z))
        for x in (-w/2,w/2):
            circle("NOMINAL_"+label+"_TIRE_ENVELOPE",guides,z,r,r,x)
        circle("NOMINAL_"+label+"_RIM_BEAD",guides,z,r,.4318/2)
        # Disc guide on center plane, side offset intentionally unspecified.
        for dr in ([.15] if label=="FRONT" else [.11,.115]):
            circle("CANDIDATE_"+label+"_DISC_RADIUS",guides,z,r,dr)
    curve("NOMINAL_WHEELBASE",guides,[(0,0,0),(0,0,1.355)])
    curve("CANDIDATE_SEAT_HEIGHT",guides,[(-.4225,.795,0),(.4225,.795,0)])
    if landmarks:
        data=json.loads(landmarks.read_text())
        if data.get("kind")!="zt125u_metric_landmark_candidates" or data.get("coordinate_frame")!="BR_X_LEFT_Y_UP_Z_FORWARD_METRES" or data.get("exact_replica_verified") is not False:
            raise ValueError("unknown landmark candidate format")
        accepted=data["accepted"]
        if not isinstance(accepted,dict) or len(accepted)>512:raise ValueError("landmark budget")
        reconstructed=empty("RECONSTRUCTED_LANDMARK_CANDIDATES",None)
        for key,row in accepted.items():
            p=row["xyz_m"]
            if len(p)!=3 or not all(math.isfinite(x) and abs(x)<=5 for x in p):raise ValueError("invalid landmark")
            o=empty("OBS_"+key,reconstructed,p)
            o["source_rmse_px"]=row["rmse_px"]
            o["verified"]=False
    if path.exists():raise ValueError("destination exists")
    path.parent.mkdir(parents=True,exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(path.resolve()))
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--landmarks",type=Path)
    a=p.parse_args(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else [])
    make(a.output,a.landmarks)
