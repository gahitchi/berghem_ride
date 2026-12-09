# SPDX-License-Identifier: GPL-3.0-only
"""Evidence for BR-01 chainage and actual source-XYZ connectivity.
An exact source graph is diagnostic; no terrain fitting, snapping or road admission.
"""
from collections import defaultdict, Counter
import heapq
import math
from geo.road_reference import Index,projection
from geo.road_profile import tangent_samples,matched_sample

SECTION_ORDER=("viale_delle_mura","largo_colle_aperto","via_costantino_beltrami","via_felice_cavagnis")
MAX_LOCAL_SEARCH=20.0
MAX_PROFILE_SAMPLES=20000

def section_path(section):
    edges=section["edges"]
    if not edges or len(edges)>100000:
        raise ValueError("invalid section edge inventory")
    if len(edges)!=section["edge_count"]:
        raise ValueError("section edge count mismatch")
    path=[edges[0]["from_xy"]]
    total=0.
    for e in edges:
        a,b=e["from_xy"],e["to_xy"]
        if a!=path[-1] or not e["source_edges"]:
            raise ValueError("disconnected or unidentified named edge")
        if any(len(p)!=2 or not all(math.isfinite(x) for x in p) for p in (a,b)):
            raise ValueError("invalid named edge coordinates")
        d=math.dist(a,b)
        if d<=0 or abs(d-e["length_m"])>1e-6:
            raise ValueError("invalid named edge length")
        path.append(b)
        total+=d
    if path[0]!=section["start_xy"] or path[-1]!=section["end_xy"] or abs(total-section["length_m"])>1e-6:
        raise ValueError("section endpoint or length mismatch")
    return path

class SourceGraph:
    def __init__(self,index):
        self.index=index
        self.adj=defaultdict(list)
        for i,(a,b,oid,kind,mat,level,z_ok) in enumerate(index.segments):
            if not z_ok:continue
            u,v=tuple(a),tuple(b)
            d=math.dist(a,b)
            self.adj[u].append((v,d,i))
            self.adj[v].append((u,d,i))
    def location(self,p,row):
        if row["status"]!="candidate":return None
        i=row["segment_id"]
        a,b,oid,_,_,_,valid=self.index.segments[i]
        if not valid or oid!=row["source_id"]:raise ValueError("source segment mismatch")
        distance,t,xy=projection(p,a,b)
        z=a[2]+t*(b[2]-a[2])
        if abs(z-row["candidate_z"])>1e-8:raise ValueError("source projection mismatch")
        return i,t,tuple(a),tuple(b),math.dist(a,b),[xy[0],xy[1],z]
    def distance(self,start,end,limit):
        # Direct movement along one source segment, or a path through exact XYZ endpoints.
        if start is None or end is None:return None
        i,t,a,b,d,_=start;j,u,c,e,f,_=end
        if i==j:
            length=abs(t-u)*d
            return length if length<=limit else None
        goals={c:u*f,e:(1-u)*f}
        best=float("inf");queue=[];seen={}
        for node,dist in ((a,t*d),(b,(1-t)*d)):
            if dist<=limit and dist<seen.get(node,float("inf")):
                seen[node]=dist;heapq.heappush(queue,(dist,node))
        visited=0
        while queue:
            cost,node=heapq.heappop(queue)
            if cost!=seen[node]:continue
            if cost>min(limit,best):break
            visited+=1
            if visited>10000:raise ValueError("local source graph search budget exceeded")
            if node in goals:best=min(best,cost+goals[node])
            for other,length,_ in self.adj[node]:
                dist=cost+length
                if dist<=min(limit,best) and dist<seen.get(other,float("inf")):
                    seen[other]=dist;heapq.heappush(queue,(dist,other))
        return best if best<=limit else None

def build_profile(middle,features):
    sections=middle["sections"]
    if tuple(s["street"] for s in sections)!=SECTION_ORDER:
        raise ValueError("unexpected ordered middle route")
    if not sections[0].get("entire_street_traversed"):
        raise ValueError("Mura coverage constraint violated")
    index=Index(features)
    graph=SourceGraph(index)
    results=[];junctions=[];chainage=0.;last_xy=None;last_row=None;last_loc=None
    count=0;totals=Counter();intervals=Counter()
    for section in sections:
        path=section_path(section)
        if last_xy is not None and path[0]!=last_xy:raise ValueError("section join mismatch")
        rows=[];prev=None;prev_loc=None
        statuses=Counter();links=Counter();grades=[];accepted_length=0.
        for point,s,tangent in tangent_samples(path):
            count+=1
            if count>MAX_PROFILE_SAMPLES:raise ValueError("ordered profile budget exceeded")
            row=matched_sample(index,point,s,tangent)
            loc=graph.location(point,row)
            row.update(route_chainage_m=chainage+s,xy=point,
                       source_projected_xyz=loc[-1] if loc else None,
                       link_status=None,source_graph_distance_m=None,
                       diagnostic_grade_percent=None)
            if prev is None and last_row is not None:
                dist=graph.distance(last_loc,loc,5.)
                junctions.append(dict(from_street=results[-1]["street"],to_street=section["street"],
                    route_chainage_m=chainage,exact_named_xy=True,
                    source_graph_distance_m=dist,
                    height_difference=(row["candidate_z"]-last_row["candidate_z"]) if loc and last_loc else None,
                    source_connection_candidate=dist is not None,physical_connectivity_verified=False))
            if prev is not None:
                ds=s-prev["chainage_m"]
                if ds<=0:raise ValueError("nonincreasing sample chainage")
                if loc is None or prev_loc is None:
                    status="unresolved_sample"
                else:
                    # A bounded graph path is evidence of local connectivity, not unique road identity.
                    dist=graph.distance(prev_loc,loc,min(MAX_LOCAL_SEARCH,2*ds+2))
                    row["source_graph_distance_m"]=dist
                    grade=100*(row["candidate_z"]-prev["candidate_z"])/ds
                    if dist is None:status="no_exact_xyz_path"
                    elif abs(grade)>35:status="large_candidate_gradient"
                    else:
                        status="connected_candidate"
                        row["diagnostic_grade_percent"]=grade
                        grades.append(grade);accepted_length+=ds
                row["link_status"]=status
                links[status]+=1;intervals[status]+=1
            rows.append(row);statuses[row["status"]]+=1;totals[row["status"]]+=1
            prev=row;prev_loc=loc
        results.append(dict(street=section["street"],start_chainage_m=chainage,
            length_m=section["length_m"],sample_status_counts=dict(statuses),
            interval_status_counts=dict(links),connected_candidate_length_m=accepted_length,
            source_z_min=min((r["candidate_z"] for r in rows if r["status"]=="candidate"),default=None),
            source_z_max=max((r["candidate_z"] for r in rows if r["status"]=="candidate"),default=None),
            min_diagnostic_grade_percent=min(grades,default=None),max_diagnostic_grade_percent=max(grades,default=None),
            samples=rows))
        chainage+=section["length_m"];last_xy=path[-1];last_row=prev;last_loc=prev_loc
    if abs(chainage-middle["subtotal_horizontal_m"])>1e-6:raise ValueError("route length mismatch")
    return dict(sections=results,junctions=junctions,total_horizontal_length_m=chainage,
        sample_count=count,sample_status_counts=dict(totals),interval_status_counts=dict(intervals),
        connected_candidate_length_m=sum(r["connected_candidate_length_m"] for r in results),
        named_topology_exact=True,source_road_identity_verified=False,
        vertical_datum_verified=False,continuous_physical_road_verified=False,
        world_compiler_admitted=False,
        interpretation="Original named XY chainage and interpolated candidate source Z. Exact-XYZ local graph path is diagnostic, not proof of unique roadway identity or physical continuity. Missing links remain missing.")

def summary(receipt):
    return {**receipt,"sections":[{k:v for k,v in r.items() if k!="samples"} for r in receipt["sections"]]}
