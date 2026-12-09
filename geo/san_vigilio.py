# SPDX-License-Identifier: GPL-3.0-only
"""Inspect named municipal 3D street geometry for the San Vigilio priority corridor.
No fabricated connections, CRS reassignment, road widths or surface properties.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
from urllib.parse import urlencode
from geo.source_probe import fetch

LAYER="https://territorio.comune.bergamo.it/arcgis/rest/services/SiCo/AreePredefinite_ArchiWeb/MapServer/2"
QUERY=LAYER+"/query?"+urlencode({"where":"UPPER(toponimo) LIKE '%SAN VIGILIO%' OR UPPER(toponimo) LIKE '%CASTELLO%' OR UPPER(toponimo) LIKE '%CAVAGNIS%'","outFields":"OBJECTID,comune,toponimo,Codice","returnGeometry":"true","returnZ":"true","returnM":"false","outSR":"32632","f":"json"})
TARGETS={"via san vigilio":"via_san_vigilio","san vigilio via":"via_san_vigilio",
         "via al castello":"via_al_castello","al castello via":"via_al_castello",
         "via cavagnis":"via_cavagnis","cavagnis via":"via_cavagnis",
         "via del castello":"via_al_castello","del castello via":"via_al_castello"}
# Explicitly leave similarly named stairs/streets unassigned.
def normalize(name):
    return " ".join(re.sub(r"[^a-z0-9]+"," ",str(name).casefold()).split())

def path_metrics(path):
    if not isinstance(path,list) or not 2<=len(path)<=100000:
        raise ValueError("invalid path vertex count")
    for p in path:
        if not isinstance(p,list) or len(p)!=3 or not all(isinstance(v,(int,float)) and not isinstance(v,bool) and math.isfinite(v) for v in p):
            raise ValueError("expected finite XYZ vertices")
        if not (548000<=p[0]<=556000 and 5055000<=p[1]<=5065000):
            raise ValueError("vertex outside municipality envelope")
    horizontal=length=ascent=descent=0.
    grades=[]
    zero_horizontal=0
    for a,b in zip(path,path[1:]):
        h=math.hypot(b[0]-a[0],b[1]-a[1])
        dz=b[2]-a[2]
        horizontal+=h
        length+=math.hypot(h,dz)
        ascent+=max(dz,0)
        descent+=max(-dz,0)
        if h>1e-8:
            grades.append(abs(dz/h)*100)
        elif dz!=0:
            zero_horizontal+=1
    if horizontal<=0:
        raise ValueError("zero-length horizontal road path")
    return dict(vertices=len(path),horizontal_length_m=horizontal,source_3d_length=length,
                elevation_min=min(p[2] for p in path),elevation_max=max(p[2] for p in path),
                stored_direction_ascent=ascent,stored_direction_descent=descent,
                max_segment_absolute_grade_percent=max(grades),
                vertical_segments=zero_horizontal,first_xyz=path[0],last_xyz=path[-1])

def audit(data):
    if data.get("error") or data.get("exceededTransferLimit") or data.get("geometryType")!="esriGeometryPolyline":
        raise ValueError("invalid or truncated road response")
    sr=data.get("spatialReference",{})
    if sr.get("latestWkid",sr.get("wkid"))!=32632 or data.get("hasZ") is not True:
        raise ValueError("expected explicit EPSG:32632 XYZ geometry")
    features=data.get("features")
    if not isinstance(features,list) or not 1<=len(features)<1000:
        raise ValueError("road feature count out of bounds")
    groups={}
    candidates=[]
    ids=set()
    total_vertices=0
    for f in features:
        a=f["attributes"]
        oid=a["OBJECTID"]
        if oid in ids:raise ValueError("duplicate feature id")
        ids.add(oid)
        if normalize(a["comune"])!="bergamo":
            raise ValueError("wrong municipality")
        name=a["toponimo"]
        target=TARGETS.get(normalize(name))
        candidates.append(dict(objectid=oid,name=name,code=a.get("Codice"),target=target))
        if target is None:continue
        paths=f.get("geometry",{}).get("paths")
        if not isinstance(paths,list) or not 1<=len(paths)<=1000:
            raise ValueError("missing road paths")
        group=groups.setdefault(target,[])
        for i,path in enumerate(paths):
            m=path_metrics(path)
            total_vertices+=m["vertices"]
            if total_vertices>500000:raise ValueError("vertex budget exceeded")
            group.append(dict(objectid=oid,path_index=i,source_name=name,**m))
    summaries={}
    for key,rows in sorted(groups.items()):
        summaries[key]=dict(path_count=len(rows),vertices=sum(r["vertices"] for r in rows),
            total_stored_horizontal_length_m=sum(r["horizontal_length_m"] for r in rows),
            min_source_z=min(r["elevation_min"] for r in rows),
            max_source_z=max(r["elevation_max"] for r in rows),
            max_segment_absolute_grade_percent=max(r["max_segment_absolute_grade_percent"] for r in rows),
            vertical_segments=sum(r["vertical_segments"] for r in rows),paths=rows)
    missing=[k for k in ("via_san_vigilio","via_al_castello") if k not in summaries]
    return dict(source_crs="EPSG:32632",feature_count=len(features),named_candidates=candidates,
                street_summaries=summaries,required_streets_missing=missing,
                target_streets_present=not missing,source_vertical_datum_verified=False,
                route_connectivity_verified=False,road_width_verified=False,camber_verified=False,
                road_surface_current_verified=False,redistribution_rights_verified=False,
                world_compiler_admitted=False,
                interpretation="Lengths sum source paths and may double count overlaps. Elevation and segment gradients are diagnostics only; storage direction is not riding direction.")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    r={"source_layer":LAYER,"query":QUERY,"source_inspected":False}
    try:
        raw=a.output/"streets.json"
        fetch(QUERY,raw,16*1024*1024,60)
        content=raw.read_bytes()
        r["response_sha256"]=hashlib.sha256(content).hexdigest()
        r.update(audit(json.loads(content)))
        r["source_inspected"]=True
    except Exception as e:
        r["error"]=f"{type(e).__name__}: {e}"
    finally:
        (a.output/"receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2,allow_nan=False)+"\n")
        summary={**r}
        if "street_summaries" in r:
            summary["street_summaries"]={k:{x:y for x,y in v.items() if x!="paths"} for k,v in r["street_summaries"].items()}
        print(json.dumps(summary,sort_keys=True,allow_nan=False))
    return 0 if r["source_inspected"] and r.get("target_streets_present") else 1
if __name__=="__main__":
    raise SystemExit(main())
