#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Metric landmark reconstruction with OpenCV calibrated cameras.

Only explicitly annotated image points are reconstructed. No AI shape guessing,
automatic scale fitting, assumed focal length, or production admission.
Input coordinates: X left, Y up, Z forward; metres; same as replica GLB.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import cv2 as cv
import numpy as np

MAX_VIEWS=64
MAX_POINTS=512
MAX_OBSERVATIONS=16384
MAX_JSON=8*1024*1024
def finite(value,shape):
    a=np.asarray(value,dtype=np.float64)
    if a.shape!=shape or not np.isfinite(a).all():
        raise ValueError("invalid numeric array")
    return a
def read(path):
    with path.open("rb") as f:raw=f.read(MAX_JSON+1)
    if len(raw)>MAX_JSON:raise ValueError("annotation input budget")
    return json.loads(raw),hashlib.sha256(raw).hexdigest()
def camera(view):
    size=view["image_size_px"]
    if len(size)!=2 or any(type(v) is not int or not 1<=v<=16000 for v in size):
        raise ValueError("invalid image dimensions")
    K=finite(view["camera_matrix"],(3,3))
    if K[0,0]<=0 or K[1,1]<=0 or abs(K[0,1])>1e-10 or not np.array_equal(K[2],[0.,0.,1.]):
        raise ValueError("invalid OpenCV intrinsics")
    dist=np.asarray(view["distortion"],dtype=np.float64).reshape(-1)
    if len(dist) not in (4,5,8,12,14) or not np.isfinite(dist).all():
        raise ValueError("invalid calibrated distortion")
    if not isinstance(view.get("calibration_reference"),str) or not view["calibration_reference"].strip():
        raise ValueError("camera calibration provenance required")
    return K,dist,size
def pixel(p,size):
    q=finite(p,(2,))
    if np.any(q<0) or q[0]>=size[0] or q[1]>=size[1]:raise ValueError("annotation outside image")
    return q
def project(P,r,t,K,d):
    q,_=cv.projectPoints(np.asarray(P,dtype=np.float64).reshape(-1,3),r,t,K,d)
    return q.reshape(-1,2)
def pose(view,controls,max_control_px):
    K,d,size=camera(view)
    marks=view["controls_px"]
    if not isinstance(marks,dict) or not 6<=len(marks)<=MAX_POINTS or not set(marks)<=set(controls):
        raise ValueError("at least six known metric controls per view")
    keys=sorted(marks)
    X=np.stack([controls[k] for k in keys])
    u=np.stack([pixel(marks[k],size) for k in keys])
    # Deliberately require a noncoplanar known control rig for metric pose.
    # A single side-view photo and wheelbase cannot establish depth.
    singular=np.linalg.svd(X-X.mean(axis=0),compute_uv=False)
    if singular[-1]<.005 or singular[-1]/singular[0]<.02:
        raise ValueError("control configuration is planar or ill-conditioned")
    ok,r,t=cv.solvePnP(X,u,K,d,flags=cv.SOLVEPNP_ITERATIVE)
    if not ok:raise ValueError("camera pose failed")
    R,_=cv.Rodrigues(r)
    if np.any((X@R.T+t.reshape(3))[:,2]<=0):
        raise ValueError("controls behind camera")
    errors=np.linalg.norm(project(X,r,t,K,d)-u,axis=1)
    if not np.isfinite(errors).all() or errors.max()>max_control_px:
        raise ValueError("control reprojection budget exceeded")
    return dict(K=K,d=d,size=size,R=R,r=r,t=t,center=(-R.T@t).reshape(3),
                P=np.column_stack((R,t.reshape(3))),control_rmse_px=float(np.sqrt(np.mean(errors**2))),
                control_max_px=float(errors.max()),controls=len(keys))
def reconstruct(observations,poses,min_angle,max_point_px):
    rows=[];rays=[]
    for name,p in observations:
        cam=poses[name]
        p=pixel(p,cam["size"])
        q=cv.undistortPoints(p.reshape(1,1,2),cam["K"],cam["d"]).reshape(2)
        if not np.isfinite(q).all():raise ValueError("undistortion failed")
        P=cam["P"]
        rows.extend([q[0]*P[2]-P[0],q[1]*P[2]-P[1]])
        ray=cam["R"].T@np.array([q[0],q[1],1.])
        rays.append(ray/np.linalg.norm(ray))
    angles=[math.degrees(math.acos(float(np.clip(np.dot(a,b),-1,1)))) for i,a in enumerate(rays) for b in rays[i+1:]]
    # Avoid near-parallel and antiparallel intersections.
    best=max(min(a,180-a) for a in angles)
    if best<min_angle:raise ValueError("insufficient triangulation angle")
    _,_,V=np.linalg.svd(np.stack(rows),full_matrices=False)
    h=V[-1]
    if abs(h[3])<1e-10:raise ValueError("point at infinity")
    X=h[:3]/h[3]
    if not np.isfinite(X).all() or np.max(np.abs(X))>5:raise ValueError("point outside motorcycle workspace")
    # Refine in actual distorted pixel coordinates using established OpenCV
    # projection Jacobians (translation columns equal derivative wrt camera-space point).
    for _ in range(12):
        J=[];res=[]
        for name,p in observations:
            cam=poses[name]
            pred,jac=cv.projectPoints(X.reshape(1,3),cam["r"],cam["t"],cam["K"],cam["d"])
            J.append(jac[:,3:6]@cam["R"])
            res.append(np.asarray(p)-pred.reshape(2))
        A=np.vstack(J);b=np.concatenate(res)
        delta=np.linalg.lstsq(A,b,rcond=None)[0]
        if not np.isfinite(delta).all() or np.linalg.norm(delta)>.5:
            raise ValueError("unstable point refinement")
        X=X+delta
        if np.linalg.norm(delta)<1e-8:break
    if not np.isfinite(X).all() or np.max(np.abs(X))>5:raise ValueError("point outside workspace")
    errors={}
    for name,p in observations:
        cam=poses[name]
        if (cam["R"]@X+cam["t"].reshape(3))[2]<=0:raise ValueError("point behind camera")
        errors[name]=float(np.linalg.norm(project(X,cam["r"],cam["t"],cam["K"],cam["d"])[0]-p))
    if not all(math.isfinite(x) for x in errors.values()) or max(errors.values())>max_point_px:
        raise ValueError("landmark reprojection budget exceeded")
    return {"xyz_m":X.tolist(),"views":sorted(errors),"reprojection_px":errors,
            "rmse_px":math.sqrt(sum(x*x for x in errors.values())/len(errors)),
            "best_ray_intersection_angle_deg":best,"accuracy_verified":False}
def solve(data):
    if data.get("schema_version")!=1 or data.get("coordinate_frame")!="BR_X_LEFT_Y_UP_Z_FORWARD_METRES":
        raise ValueError("unknown metric frame")
    controls=data["controls_m"]
    if not isinstance(controls,dict) or not 6<=len(controls)<=MAX_POINTS:raise ValueError("control budget")
    controls={k:finite(v,(3,)) for k,v in controls.items()}
    if any(np.max(np.abs(v))>5 for v in controls.values()):raise ValueError("control workspace")
    if not isinstance(data.get("control_measurement_reference"),str) or not data["control_measurement_reference"].strip():
        raise ValueError("independent metric control provenance required")
    views=data["views"]
    if not isinstance(views,list) or not 2<=len(views)<=MAX_VIEWS:raise ValueError("view budget")
    poses={};obs={};count=0
    for v in views:
        name=v["id"]
        if not isinstance(name,str) or not name or len(name)>100 or name in poses:raise ValueError("invalid view identity")
        sha=v.get("image_sha256","")
        if not isinstance(sha,str) or len(sha)!=64 or any(c not in "0123456789abcdef" for c in sha):
            raise ValueError("source image hash required")
        poses[name]=pose(v,2.)
        marks=v["landmarks_px"]
        if not isinstance(marks,dict):raise ValueError("invalid landmark list")
        for key,p in marks.items():
            if key in controls:raise ValueError("control cannot double as independent reconstructed landmark")
            if not isinstance(key,str) or not key or len(key)>100:raise ValueError("landmark identity")
            obs.setdefault(key,[]).append((name,pixel(p,poses[name]["size"])))
            count+=1
            if len(obs)>MAX_POINTS or count>MAX_OBSERVATIONS:raise ValueError("observation budget")
    accepted={};rejected={}
    for key,points in sorted(obs.items()):
        try:
            if len(points)<2:raise ValueError("fewer than two calibrated observations")
            accepted[key]=reconstruct(points,poses,8.,2.5)
        except (ValueError,np.linalg.LinAlgError,cv.error) as e:
            rejected[key]=str(e)
    return {"schema_version":1,"kind":"zt125u_metric_landmark_candidates","coordinate_frame":data["coordinate_frame"],
            "control_measurement_reference":data["control_measurement_reference"],
            "views":{k:{**{j:c[j] for j in ("controls","control_rmse_px","control_max_px")},
                         "image_sha256":next(v["image_sha256"] for v in views if v["id"]==k)} for k,c in poses.items()},
            "accepted":accepted,"rejected":rejected,"minimum_ray_angle_deg":8,
            "max_control_error_px":2,"max_landmark_error_px":2.5,
            "absolute_accuracy_verified":False,"exact_replica_verified":False,"physics_admitted":False}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("annotations",type=Path)
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    data,sha=read(a.annotations)
    result=solve(data);result["annotations_sha256"]=sha
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open("x") as f:json.dump(result,f,indent=2,sort_keys=True,allow_nan=False);f.write("\n")
    print(json.dumps({"accepted":len(result["accepted"]),"rejected":len(result["rejected"]),"exact_replica_verified":False}))
if __name__=="__main__":main()
