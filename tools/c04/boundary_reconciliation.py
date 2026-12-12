# SPDX-License-Identifier: GPL-3.0-only
"""Audit road boundary reconciliation using the exact diagnostic candidate.

No wall inference or geometry admission. Quantify transition demand on shared
edges and locate original survey evidence without interpreting raw level codes.
"""
import argparse
import json
from pathlib import Path
import numpy as np
import shapely
from shapely.geometry import LineString, mapping
from shapely.strtree import STRtree
from geo.world_mesh import decode
from tools.c04 import street_preview as s
from tools.c04.road_grade_reconstruction import SURVEY

LAYERS=("BRK_LN","MU_SOS_MSOS_SUP","SCARPT_SCARPT_SUP_L","MU_DIV_MU_DIV_SUP","EL_DIV")

def boundary_edges(tri, road):
    edges=np.sort(np.stack([tri[:,[0,1]],tri[:,[1,2]],tri[:,[2,0]]],axis=1).reshape(-1,2),axis=1)
    ids=np.repeat(np.arange(len(tri)),3)
    unique,inv,count=np.unique(edges,axis=0,return_inverse=True,return_counts=True)
    if np.any(count>2):raise ValueError("nonmanifold ground")
    nr=np.bincount(inv,weights=road[ids],minlength=len(unique))
    return unique[(count==2)&(nr==1)]

def self_test():
    tri=np.array([[0,1,2],[2,1,3],[2,3,4]])
    assert boundary_edges(tri,np.array([True,False,False])).tolist()==[[1,2]]
    assert len(boundary_edges(tri,np.ones(3,dtype=bool)))==0
    try:boundary_edges(np.array([[0,1,2],[1,0,3],[0,1,4]]),np.ones(3,dtype=bool))
    except ValueError:pass
    else:raise AssertionError("nonmanifold not rejected")
    print("boundary self-test PASS")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    for k in ("input","candidate","output"):p.add_argument("--"+k,type=Path)
    a=p.parse_args()
    if a.self_test:self_test();return
    if not all((a.input,a.candidate,a.output)):p.error("input, candidate and output required")
    root=a.input
    raw=s.pinned(root/"c04-transition-probe/screen-5/mesh.brmesh",s.GROUND,4*1024*1024)
    q=decode(raw)
    v=np.asarray(q.vertices,dtype=float);f=np.asarray(q.triangles,dtype=np.int64);tri=f[:,:3]
    _,pf=s.mesh(root/"c04-paved/mesh.brmesh",s.PAVED,1795,2241)
    pm=json.loads(s.pinned(root/"c04-paved/manifest.json",s.PAVED_META,4*1024*1024))
    valid=f[:,4]!=0xffffffff
    labels=np.full(len(f),"unclassified",dtype="<U16")
    pc=np.array([pm["cells"][int(i)]["classification"] for i in pf[:,4]])
    labels[valid]=pc[f[valid,4]]
    road=labels=="road"
    used,inv=np.unique(tri[road],return_inverse=True)
    report=json.loads((a.candidate/"report.json").read_text())
    if report["source_ground_sha256"]!=s.GROUND or report["production_admitted"] or not report["road_only"]:raise ValueError("candidate provenance")
    payload=s.pinned(a.candidate/"candidate.brmesh",report["candidate_payload_sha256"],4*1024*1024)
    candidate=decode(payload);cv=np.asarray(candidate.vertices,dtype=float)
    if tuple(candidate.origin)!=tuple(q.origin) or not np.array_equal(cv[:,[0,2,3]],v[used][:,[0,2,3]]) or not np.array_equal(np.asarray(candidate.triangles)[:,:3],inv.reshape(-1,3)):
        raise ValueError("candidate topology mismatch")
    delta=np.zeros(len(v));delta[used]=cv[:,1]-v[used,1]
    edges=boundary_edges(tri,road)
    if not len(edges):raise ValueError("no shared road boundary")
    survey=json.loads(s.pinned(root/"c04-survey-evidence/survey-evidence.json",SURVEY,1024*1024))
    # Flattened source vertex lists may contain multiple components. Index
    # actual source vertices only, never invent connecting segments.
    points=[];refs=[]
    for layer in LAYERS:
        for record in survey["source_features"][layer]:
            for x,y,z in record.get("source_xyz_vertices",[]):
                points.append((x,y));refs.append((layer,record["fid"]))
    if not points:raise ValueError("no survey evidence")
    tree=STRtree(shapely.points(points))
    features=[];lengths=[];changes=[];near=[]
    for edge in edges:
        xy=v[edge][:,[0,2]]
        en=np.column_stack([xy[:,0]+s.ORIGIN[0],s.ORIGIN[1]-xy[:,1]])
        line=LineString(en);length=float(line.length)
        if length<=0:raise ValueError("zero-length edge")
        change=float(np.max(abs(delta[edge])))
        hits=sorted({refs[int(i)] for i in tree.query(line,predicate="dwithin",distance=2.)})
        features.append({"type":"Feature","geometry":mapping(line),"properties":{"edge_vertex_ids":edge.tolist(),"length_m":length,"max_abs_height_change_m":change,"transition_run_at_20pct_m":change/.2,"survey_vertex_refs_within_2m":[list(h) for h in hits],"status":"unresolved"}})
        lengths.append(length);changes.append(change);near.append(bool(hits))
    lengths=np.array(lengths);changes=np.array(changes);near=np.array(near)
    a.output.mkdir(parents=True,exist_ok=False)
    (a.output/"boundary.geojson").write_text(json.dumps({"type":"FeatureCollection","crs":{"type":"name","properties":{"name":"EPSG:7791"}},"features":features},allow_nan=False))
    result={"scope":"c04_boundary_reconciliation_audit","source_ground_sha256":s.GROUND,"candidate_payload_sha256":s.sha(payload),"source_survey_sha256":SURVEY,"shared_edges":len(edges),"boundary_length_m":float(lengths.sum()),"max_abs_boundary_change_m":float(changes.max()),"length_above_0_5m_change_m":float(lengths[changes>.5].sum()),"length_near_source_vertices_m":float(lengths[near].sum()),"survey_proximity_is_wall_proof":False,"transition_run_is_diagnostic_not_design_standard":True,"production_admitted":False}
    (a.output/"report.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(json.dumps(result,allow_nan=False))
if __name__=="__main__":main()
