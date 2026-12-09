# SPDX-License-Identifier: GPL-3.0-only
"""Candidate elevation profiles with explicit discontinuities and source identity.

No interpolation between unmatched samples, no source-identity or datum claims.
Chainage follows original storage direction for each path, not BR-01 riding order.
"""
import math
from collections import Counter
from geo.san_vigilio import PRIMARY
from geo.road_reference import Index,projection,sample_path,BIN,MATCH_RADIUS,EXCLUDED_TYPES

MIN_ALIGNMENT_COS=math.cos(math.radians(35))
HEIGHT_CONFLICT=0.5
MAX_GRADE_PERCENT=35.0
MAX_PROFILE_SAMPLES=20000

def tangent_samples(path):
    # Recover local direction from surrounding distinct named-path samples.
    samples=list(sample_path(path))
    for i,(p,s) in enumerate(samples):
        a=samples[max(0,i-1)][0];b=samples[min(len(samples)-1,i+1)][0]
        dx=b[0]-a[0];dy=b[1]-a[1]
        norm=math.hypot(dx,dy)
        yield p,s,(dx/norm,dy/norm) if norm>1e-8 else None

def matched_sample(index,p,s,tangent):
    row=dict(chainage_m=s,status="unmatched",candidate_z=None,source_id=None,
             segment_id=None,source_distance_m=None,alternative_count=0)
    if tangent is None:
        row["status"]="undefined_direction";return row
    hits=[]
    for i in index.bins.get((math.floor(p[0]/BIN),math.floor(p[1]/BIN)),()):
        a,b,oid,kind,material,level,z_ok=index.segments[i]
        if kind in EXCLUDED_TYPES:continue
        dx=b[0]-a[0];dy=b[1]-a[1]
        n=math.hypot(dx,dy)
        if n<=0:continue
        alignment=abs((dx*tangent[0]+dy*tangent[1])/n)
        if alignment<MIN_ALIGNMENT_COS:continue
        d,t,xy=projection(p,a,b)
        if d>MATCH_RADIUS:continue
        z=a[2]+t*(b[2]-a[2]) if z_ok else None
        hits.append((d,-alignment,oid,i,z,level))
    if not hits:return row
    hits.sort(key=lambda h:h[:4])
    d,_,oid,i,z,level=hits[0]
    near=[h for h in hits if h[0]<=d+1.]
    row.update(source_id=oid,segment_id=i,source_distance_m=d,
               alternative_count=len(near)-1)
    if any(h[5]!=level or (z is None)!=(h[4] is None) or
           (z is not None and h[4] is not None and abs(z-h[4])>HEIGHT_CONFLICT) for h in near):
        row["status"]="ambiguous";return row
    if z is None:
        row["status"]="missing_z";return row
    row.update(status="candidate",candidate_z=z)
    return row

def profile(paths,features):
    index=Index(features)
    count=0
    all_profiles={}
    for key in PRIMARY:
        result=[]
        for path_index,path in enumerate(paths[key]):
            samples=[]
            breaks=Counter()
            grades=[]
            previous=None
            for p,s,tangent in tangent_samples(path):
                count+=1
                if count>MAX_PROFILE_SAMPLES:raise ValueError("profile sample budget exceeded")
                row=matched_sample(index,p,s,tangent)
                row["diagnostic_grade_percent"]=None
                row["break_reason"]=None
                if previous is not None:
                    if previous["status"]!="candidate" or row["status"]!="candidate":
                        row["break_reason"]="unresolved_sample"
                    elif previous["source_id"]!=row["source_id"]:
                        row["break_reason"]="source_feature_change"
                    elif previous["segment_id"]!=row["segment_id"]:
                        # A shared feature ID does not imply adjacent line parts.
                        row["break_reason"]="source_segment_change"
                    else:
                        ds=s-previous["chainage_m"]
                        if ds<=0:raise ValueError("nonincreasing chainage")
                        grade=100*(row["candidate_z"]-previous["candidate_z"])/ds
                        if abs(grade)>MAX_GRADE_PERCENT:
                            row["break_reason"]="large_candidate_gradient"
                        else:
                            row["diagnostic_grade_percent"]=grade
                            grades.append(grade)
                    if row["break_reason"]:breaks[row["break_reason"]]+=1
                samples.append(row)
                previous=row
            result.append(dict(path_index=path_index,length_m=samples[-1]["chainage_m"],
                sample_status_counts=dict(Counter(r["status"] for r in samples)),
                discontinuities=dict(breaks),same_source_segment_grade_count=len(grades),
                max_abs_diagnostic_grade_percent=max(map(abs,grades),default=None),
                samples=samples))
        all_profiles[key]=result
    return dict(sample_count=count,profiles=all_profiles,source_identity_verified=False,
        riding_order_verified=False,continuous_route_verified=False,vertical_datum_verified=False,
        world_compiler_admitted=False,
        interpretation="Diagnostic Z candidates only; source feature/segment changes and uncertain samples interrupt grade calculation. No invented heights or path joins.")

def summary(receipt):
    return {**{k:v for k,v in receipt.items() if k!="profiles"},
        "streets":{key:[{k:v for k,v in row.items() if k!="samples"} for row in rows]
                   for key,rows in receipt["profiles"].items()}}
