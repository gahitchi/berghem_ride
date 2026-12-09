# SPDX-License-Identifier: GPL-3.0-only
"""Bounded sequence-aware road matching, separate from the nearest-match baseline.

Select only projected positions on existing source segments. Never manufacture
a bridge, change a source height, or optimize toward a preferred grade.
"""
import math
from collections import Counter
from geo.road_reference import Index,projection,BIN,MATCH_RADIUS,EXCLUDED_TYPES
from geo.road_profile import tangent_samples,MIN_ALIGNMENT_COS
from geo.ordered_profile import SourceGraph,section_path,SECTION_ORDER,MAX_PROFILE_SAMPLES

MAX_ALTERNATIVES=8
EXTRA_OFFSET_M=1.0

def alternatives(index,graph,point,tangent):
    hits=[]
    if tangent is not None:
        for i in index.bins.get((math.floor(point[0]/BIN),math.floor(point[1]/BIN)),()):
            a,b,oid,kind,material,level,z_ok=index.segments[i]
            if not z_ok or kind in EXCLUDED_TYPES:continue
            dx,dy=b[0]-a[0],b[1]-a[1]
            n=math.hypot(dx,dy)
            if n==0:continue
            cosine=abs((dx*tangent[0]+dy*tangent[1])/n)
            if cosine<MIN_ALIGNMENT_COS:continue
            d,t,xy=projection(point,a,b)
            if d>MATCH_RADIUS:continue
            z=a[2]+t*(b[2]-a[2])
            row=dict(status="candidate",source_id=oid,segment_id=i,
                     candidate_z=z,source_distance_m=d)
            hits.append((d,-cosine,oid,i,row))
    hits.sort(key=lambda h:h[:4])
    if not hits:return [None],0
    hits=[h for h in hits if h[0]<=hits[0][0]+EXTRA_OFFSET_M]
    # Keep distinct source segment alternatives; coincident endpoints can have
    # different connectivity and are deliberately not deduplicated.
    return [(h[4],graph.location(point,h[4])) for h in hits[:MAX_ALTERNATIVES]],len(hits)

def transition(graph,a,b,ds):
    if a is None or b is None:return "unresolved",None,0.
    distance=graph.distance(a[1],b[1],min(20.,2*ds+2) if ds>0 else 5.)
    if distance is None:return "no_exact_xyz_path",None,0.
    # Reject stationary/backtracking-like short projections as evidence of progress.
    if ds>0 and distance<.5*ds:return "insufficient_source_progress",distance,0.
    # Grade is NOT part of the selection objective.
    return "connected",distance,abs(distance-ds)

def solve(graph,samples):
    if not samples:raise ValueError("empty candidate sequence")
    states=[];backs=[];costs=[]
    for i,(_,s,_,choices,_) in enumerate(samples):
        current=[];parents=[]
        for candidate in choices:
            offset=candidate[0]["source_distance_m"] if candidate else 0.
            if i==0:
                current.append((0.,int(candidate is None),offset,0.));parents.append(None);continue
            ds=s-samples[i-1][1]
            if ds<0:raise ValueError("decreasing chainage")
            options=[]
            for j,old in enumerate(states[-1]):
                status,distance,mismatch=transition(graph,old,candidate,ds)
                c=costs[-1][j]
                # Prioritize source-connected distance, then missing points,
                # then horizontal offset and source-distance discrepancy.
                score=(c[0]+(max(ds,1.) if status!="connected" else 0.),
                       c[1]+int(candidate is None),c[2]+offset,c[3]+mismatch)
                options.append((score,j))
            score,j=min(options)
            current.append(score);parents.append(j)
        states.append(choices);costs.append(current);backs.append(parents)
    j=min(range(len(costs[-1])),key=lambda k:(costs[-1][k],k))
    selected=[]
    for i in range(len(samples)-1,-1,-1):
        selected.append(states[i][j]);j=backs[i][j]
    return selected[::-1]

def audit(middle,features):
    sections=middle["sections"]
    if tuple(s["street"] for s in sections)!=SECTION_ORDER or not sections[0].get("entire_street_traversed"):
        raise ValueError("invalid ordered middle route")
    index=Index(features);graph=SourceGraph(index)
    samples=[];chainage=0.;last=None
    for section in sections:
        path=section_path(section)
        if last is not None and path[0]!=last:raise ValueError("route section gap")
        for p,s,t in tangent_samples(path):
            if len(samples)>=MAX_PROFILE_SAMPLES:raise ValueError("sequence sample budget exceeded")
            options,count=alternatives(index,graph,p,t)
            # Use identical boundary chainage even if floating accumulation differs.
            absolute=chainage if s==0 else chainage+section["length_m"] if p==path[-1] and abs(s-section["length_m"])<1e-6 else chainage+s
            samples.append((section["street"],absolute,p,options,count))
        chainage+=section["length_m"];last=path[-1]
    if abs(chainage-middle["subtotal_horizontal_m"])>1e-6:raise ValueError("route length mismatch")
    selected=solve(graph,samples)
    rows=[];counts=Counter();lengths=Counter();junctions=[];prev=None;prev_s=None
    for i,((street,s,p,options,n),choice) in enumerate(zip(samples,selected)):
        row=dict(street=street,chainage_m=s,xy=p,eligible_alternatives=n,
                 alternatives_truncated=n>MAX_ALTERNATIVES,selected=None,
                 link_status=None,source_graph_distance_m=None,diagnostic_grade_percent=None)
        if choice:
            row["selected"]={**choice[0],"projected_xyz":choice[1][-1]}
        if i:
            ds=s-prev_s
            status,distance,_=transition(graph,prev,choice,ds)
            row.update(link_status=status,source_graph_distance_m=distance)
            if ds==0:
                junctions.append(dict(from_street=rows[-1]["street"],to_street=street,
                    status=status,source_graph_distance_m=distance,
                    candidate_height_difference=choice[0]["candidate_z"]-prev[0]["candidate_z"] if choice and prev else None))
            else:
                if status=="connected":
                    grade=100*(choice[0]["candidate_z"]-prev[0]["candidate_z"])/ds
                    row["diagnostic_grade_percent"]=grade
                    if abs(grade)>35:status="connected_large_gradient"
                row["link_status"]=status
                counts[status]+=1;lengths[status]+=ds
        rows.append(row);prev=choice;prev_s=s
    if abs(sum(lengths.values())-chainage)>1e-6:raise ValueError("length accounting mismatch")
    disconnected_junctions=sum(j["status"]!="connected" for j in junctions)
    complete=bool(rows) and all(r["selected"] is not None for r in rows) and disconnected_junctions==0 and all(r["link_status"] in ("connected","connected_large_gradient") for r in rows[1:])
    return dict(total_horizontal_m=chainage,sample_count=len(rows),
        disconnected_junctions=disconnected_junctions,
        complete_source_graph_hypothesis=complete,
        selected_sample_count=sum(r["selected"] is not None for r in rows),
        truncated_candidate_sets=sum(r["alternatives_truncated"] for r in rows),
        interval_counts=dict(counts),interval_lengths_m=dict(lengths),junctions=junctions,
        connected_hypothesis_m=lengths["connected"]+lengths["connected_large_gradient"],
        connected_below_diagnostic_grade_threshold_m=lengths["connected"],
        max_alternatives=MAX_ALTERNATIVES,extra_offset_m=EXTRA_OFFSET_M,
        grade_used_for_selection=False,source_identity_verified=False,
        exhaustive_search=False,physical_connectivity_verified=False,
        vertical_datum_verified=False,world_compiler_admitted=False,
        samples=rows)

def summary(receipt):
    return {k:v for k,v in receipt.items() if k!="samples"}
