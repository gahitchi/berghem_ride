# SPDX-License-Identifier: GPL-3.0-only
"""Controlled native wheel-contact transitions on pinned C04 ground.
No terrain repair, artificial force, material friction change or admission.
A distinct spawn for each five-metre corridor tests the common collider,
not a real traffic route or continuous gameplay between the three locations.
"""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.affinity import affine_transform
from shapely.strtree import STRtree
from geo.world_mesh import decode, encode, Mesh
from tools.c04 import street_preview as s
from tools.c04.ride_session import NATIVE
from tools.c04.collision_condition import condition

TICKS=480
SPEED=2.
SETTLE=60
CASES=(
    ("road","pedestrian",[129.08928140692618,95.53735339958465],[-.32265103933297345,.9465179907520787]),
    ("pedestrian","unclassified",[126.54650340212014,99.97290605827123],[-.9827615170980575,.18487779885947503]),
    ("road","unclassified",[150.41331258371895,103.03763345231103],[.5752938629968011,.8179468021810574]),
)

def geometry(ground,paved,reference):
    old=s.pinned(ground/"mesh.brmesh",s.GROUND,4*1024*1024)
    raw,_,conditioning=condition(old)
    q=decode(raw)
    if s.sha(raw)!=NATIVE:raise ValueError("native payload digest")
    v=np.asarray([r[:3] for r in q.vertices],dtype=np.float64)
    f=np.asarray(q.triangles,dtype=np.uint32)
    _,pf=s.mesh(paved/"mesh.brmesh",s.PAVED,1795,2241)
    pm=json.loads(s.pinned(paved/"manifest.json",s.PAVED_META,4*1024*1024))
    pc=np.array([pm["cells"][int(i)]["classification"] for i in pf[:,4]])
    labels=np.full(len(f),"unclassified",dtype="<U16")
    valid=f[:,4]!=0xffffffff
    if f[valid,4].max()>=len(pf):raise ValueError("invalid source triangle mapping")
    labels[valid]=pc[f[valid,4]]
    if set(labels)!={"road","pedestrian","unclassified","conflict"}:raise ValueError("classification coverage")
    tris=v[f[:,:3]]
    normals=np.cross(tris[:,1]-tris[:,0],tris[:,2]-tris[:,0])
    if np.any(normals[:,1]<=0):raise ValueError("ground winding")
    polys=[Polygon(t[:,[0,2]]) for t in tris]
    tree=STRtree(polys)
    unions={k:shapely.union_all([p for p,c in zip(polys,labels) if c==k]) for k in set(labels)}
    d=reference/"dbgt-reference.gpkg";o=reference/"osm-reference.gpkg"
    s.pinned(d,s.DBGT,8*1024*1024);s.pinned(o,s.OSM,4*1024*1024)
    structures=s.features(d,"dbgt_UN_VOL")+s.features(d,"dbgt_MU_DIV_MU_DIV_SUP")
    landmarks=[(g,r) for g,r in s.features(o,"osm_buildings") if r["osm_id"] in (32708443,79172234)]
    if len(landmarks)!=2:raise ValueError("landmark exclusion")
    mask=shapely.union_all([unions["conflict"]]+[
        affine_transform(shapely.force_2d(g),[1,0,0,-1,-s.ORIGIN[0],s.ORIGIN[1]])
        for g,_ in structures+landmarks])
    # The original triangle source keys survive conditioning. Bound the
    # class footprint change independently against the untouched visual mesh.
    original=decode(old)
    ov=np.asarray([r[:3] for r in original.vertices],dtype=np.float64)
    of=np.asarray(original.triangles,dtype=np.uint32)
    ol=np.full(len(of),"unclassified",dtype="<U16")
    ix=of[:,4]!=0xffffffff;ol[ix]=pc[of[ix,4]]
    op=shapely.polygons(ov[of[:,:3]][:,:,[0,2]])
    for k in unions:
        if shapely.union_all(op[ol==k]).symmetric_difference(unions[k]).area>.005:
            raise ValueError("class footprint conditioning budget: "+k)
    return raw,labels,tris,normals,polys,tree,unions,mask

def validate_corridor(case,g):
    _,labels,tris,normals,polys,tree,unions,mask=g
    source,dest,rear,heading=case
    rear=np.array(rear);heading=np.array(heading)
    if abs(np.linalg.norm(heading)-1)>1e-8:raise ValueError("non-unit heading")
    side=np.array([-heading[1],heading[0]])
    end=rear+5*heading
    line=LineString([rear-.3*heading,end+.3*heading])
    corridor=line.buffer(.55,cap_style="flat")
    if (mask.intersects(corridor) or not box(0,0,220,220).covers(corridor)
        or not shapely.union_all([unions[source],unions[dest]]).covers(corridor)
        or not unions[source].covers(LineString([rear,rear+1.355*heading]).buffer(.5))
        or not unions[dest].covers(LineString([end-1.355*heading,end]).buffer(.5))):
        raise ValueError("corridor no longer meets geometric eligibility")
    # Sample actual full-ground triangles, not the original outlines.
    ds=np.linspace(0,5,41)
    points=rear+ds[:,None,None]*heading+np.array([-.45,0,.45])[None,:,None]*side
    coords=points.reshape(-1,2)
    pi,ti=tree.query(shapely.points(coords),predicate="covered_by")
    heights=tris[ti,0,1]-(normals[ti,0]*(coords[pi,0]-tris[ti,0,0])+normals[ti,2]*(coords[pi,1]-tris[ti,0,2]))/normals[ti,1]
    lo=np.full(len(coords),np.inf);hi=np.full(len(coords),-np.inf)
    np.minimum.at(lo,pi,heights);np.maximum.at(hi,pi,heights)
    if not np.isfinite(lo).all() or (hi-lo).max()>.001:raise ValueError("ambiguous sampled heights")
    y=lo.reshape(41,3)
    lg=float(np.abs(np.diff(y,axis=0)).max()/.125);cg=float(np.abs(y[:,2]-y[:,0]).max()/.9)
    hits=tree.query(corridor,predicate="intersects")
    grade=float((np.linalg.norm(normals[hits][:,[0,2]],axis=1)/normals[hits,1]).max())
    if lg>.20 or cg>.15 or grade>.35:raise ValueError("corridor exceeds diagnostic grade bound")
    return {"source_class":source,"destination_class":dest,"rear_xz":rear.tolist(),"heading_xz":heading.tolist(),
            "end_xz":end.tolist(),"length_m":5.,"height_samples":len(coords),
            "max_sample_longitudinal_grade":lg,"max_sample_cross_grade":cg,"max_intersected_triangle_grade":grade,
            "source_and_destination_wheelbase_covered":True,"mapped_structure_intersection":False}

def analyze(rows,case,g):
    _,labels,tris,normals,polys,tree,_,_=g
    source,dest,rear,heading=case
    rear=np.asarray(rear);heading=np.asarray(heading);side=np.array([-heading[1],heading[0]])
    if len(rows)!=TICKS+1:raise ValueError("incomplete native trace")
    support=[0,0];unmatched=[0,0];loss=[0,0];longest=[0,0];observed=[[],[]]
    joint_source=False;joint_destination=0;best_dest=0;min_up=1.;offset=0.;forward=0.;max_contact_offset=0.;outside=0
    for tick,r in enumerate(rows):
        if (r.get("scope")!="jolt_road_candidate" or r.get("tick")!=tick or r.get("lean_assist") is not True
            or r.get("gameplay_verified") is not False or r.get("zontes_admitted") is not False
            or r.get("pitch_roll_limit") is not False):raise ValueError("native trace identity")
        pos=np.asarray(r["position"],dtype=float);velocity=np.asarray(r["linear_velocity"],dtype=float);q=np.asarray(r["rotation_xyzw"],dtype=float)
        if pos.shape!=(3,) or velocity.shape!=(3,) or q.shape!=(4,) or not np.isfinite(np.r_[pos,velocity,q]).all() or abs(np.linalg.norm(q)-1)>1e-4:
            raise ValueError("invalid native pose")
        wheels=r["wheels"]
        if len(wheels)!=2 or any(w.get("evaluated") is not (tick>0) or type(w.get("contact")) is not bool for w in wheels):raise ValueError("wheel state")
        if tick<SETTLE:continue
        rel=pos[[0,2]]-rear;offset=max(offset,abs(float(rel@side)));forward=max(forward,float(rel@heading))
        min_up=min(min_up,1-2*(q[0]**2+q[2]**2))
        classes=[]
        for i,w in enumerate(wheels):
            if not w["contact"]:
                classes.append(None);loss[i]+=1;longest[i]=max(longest[i],loss[i]);continue
            loss[i]=0;support[i]+=1
            j=w.get("contact_triangle")
            if w.get("contact_surface")!=1 or type(j) is not int or not 0<=j<len(labels):raise ValueError("native contact triangle identity")
            label=str(labels[j]);classes.append(label)
            if not observed[i] or observed[i][-1]["class"]!=label:
                observed[i].append({"tick":tick,"class":label,"triangle":j})
            p=np.asarray(w["point"],dtype=float)
            if p.shape!=(3,) or not np.isfinite(p).all():raise ValueError("contact point")
            rel=p[[0,2]]-rear
            max_contact_offset=max(max_contact_offset,abs(float(rel@side)))
            if not -.3<=float(rel@heading)<=5.3 or abs(float(rel@side))>.55:outside+=1
            # Contact point is independently corroborated against the surface.
            # The tire tester may use a swept shape: the reported point need
            # not be exactly inside the native subshape's projected footprint.
            ids=tree.query(Point(p[0],p[2]),predicate="intersects")
            if not any(abs(tris[k,0,1]-(normals[k,0]*(p[0]-tris[k,0,0])+normals[k,2]*(p[2]-tris[k,0,2]))/normals[k,1]-p[1])<=.02 for k in ids):
                unmatched[i]+=1
        joint_source|=classes==[source,source]
        joint_destination=joint_destination+1 if joint_source and classes==[dest,dest] else 0
        best_dest=max(best_dest,joint_destination)
    n=TICKS-SETTLE+1;fractions=[v/n for v in support]
    gates={"both_wheels_observed_on_source":joint_source,
           "both_wheels_on_destination_for_12_consecutive_ticks":best_dest>=12,
           "each_wheel_contact_at_least_90_percent":min(fractions)>=.90,
           "no_unexpected_contact_class":all(all(r["class"] in (source,dest) for r in wheel) for wheel in observed),
           "chassis_upright_within_30_degrees":min_up>=math.cos(math.pi/6),
           "chassis_lateral_offset_at_most_half_metre":offset<=.5,
           "all_contacts_within_test_corridor":outside==0,
           "contact_height_corroboration_at_least_95_percent":all(m<=.05*c for m,c in zip(unmatched,support))}
    # NumPy comparisons yield np.bool_; serialize explicitly as JSON booleans.
    gates={k:bool(v) for k,v in gates.items()}
    return {"passed":all(gates.values()),"gates":gates,"post_settle_samples":n,"wheel_contact_fractions":fractions,
            "longest_contact_loss_ticks":longest,"wheel_class_transitions":observed,"joint_destination_ticks":best_dest,
            "min_chassis_up_y":float(min_up),"max_lateral_offset_m":offset,"max_forward_chainage_m":forward,
            "max_contact_lateral_offset_m":max_contact_offset,"contacts_outside_corridor":outside,
            "unmatched_contact_points":unmatched}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("ground","paved","reference","output"):p.add_argument("--"+key,type=Path,required=True)
    p.add_argument("--runner",type=Path);p.add_argument("--geometry-only",action="store_true")
    a=p.parse_args()
    if not a.geometry_only and a.runner is None:p.error("native runner required")
    g=geometry(a.ground,a.paved,a.reference)
    a.output.mkdir(parents=True,exist_ok=False)
    mesh=a.output/"mesh.brmesh";mesh.write_bytes(g[0])
    reports=[]
    for case in CASES:
        report=validate_corridor(case,g);name=case[0]+"-to-"+case[1]
        if not a.geometry_only:
            spawn=",".join(map(str,case[2]+case[3]))
            cmd=[str(a.runner.resolve()),str(mesh.resolve()),str(TICKS),str(SPEED),"--lean-assist","--every-tick","--require-all-triangles","--road-spawn="+spawn]
            # Bounded deterministic native run; retain failure output too.
            with (a.output/(name+".jsonl")).open("xb") as out,(a.output/(name+".stderr")).open("xb") as err:
                proc=subprocess.run(cmd,stdout=out,stderr=err,timeout=60,check=False)
            try:
                trace=a.output/(name+".jsonl")
                if proc.returncode or trace.stat().st_size>8*1024*1024:raise ValueError("native runner rejected or trace budget")
                report.update(analyze([json.loads(l) for l in trace.read_text().splitlines()],case,g))
            except Exception as e:report.update(passed=False,error=str(e))
        else:report["passed"]=False
        reports.append(report)
        print(json.dumps(report,sort_keys=True,allow_nan=False))
    result={"scope":"c04_controlled_native_ground_crossings","native_mesh_sha256":NATIVE,
            "geometry_only":a.geometry_only,"native_crossings_passed":all(r["passed"] for r in reports),
            "cases":reports,"full_route_verified":False,"geographic_accuracy_verified":False,"production_admitted":False}
    (a.output/"qualification.json").write_text(json.dumps(result,indent=2,sort_keys=True,allow_nan=False)+"\n")
    return 0 if a.geometry_only or result["native_crossings_passed"] else 1
if __name__=="__main__":sys.exit(main())
