# SPDX-License-Identifier: GPL-3.0-only
"""Exact-vertex named-street topology. No snapping or invented connector edges.

The 2D graph is source evidence, not proof of grade-level connectivity or
vehicle access. In particular a shared XY point may be grade separated.
"""
import argparse
from collections import defaultdict, Counter
import hashlib
import heapq
import json
import math
from pathlib import Path
from urllib.parse import urlencode
from geo.san_vigilio import LAYER,PRIMARY,TARGETS,normalize,audit as audit_names,path_metrics
from geo.road_reference import named_paths,projection
from geo.source_probe import fetch_municipal_json

# Fixed query envelope from the observed Mura/Beltrami endpoint diagnostic.
# The padding is a search boundary, not a reconstruction tolerance.
COLLE_BOUNDS=(551050,5061480,551450,5061900)
MAX_CONNECTOR_LENGTH=500.0
MAX_EDGES=100000

def xy(p):
    return float(p[0]),float(p[1])

def edge_key(a,b):
    return tuple(sorted((a,b)))

def graph(rows):
    adjacency=defaultdict(list)
    unique={}
    vertices=set()
    duplicate=0
    for name,oid,path_index,path in rows:
        path_metrics(path)
        for i,(p,q) in enumerate(zip(path,path[1:])):
            a,b=xy(p),xy(q)
            vertices.update((a,b))
            if a==b:continue
            key=edge_key(a,b)
            if key in unique:
                duplicate+=1
                # Preserve all source identities on an identical undirected edge.
                unique[key]["sources"].append((name,oid,path_index,i))
                continue
            if len(unique)>=MAX_EDGES:raise ValueError("graph edge budget exceeded")
            length=math.dist(a,b)
            row=dict(a=a,b=b,length_m=length,sources=[(name,oid,path_index,i)])
            unique[key]=row
            adjacency[a].append((b,key))
            adjacency[b].append((a,key))
    for v in vertices:adjacency[v]
    return adjacency,unique,duplicate

def components(adjacency):
    seen=set()
    result=[]
    for root in sorted(adjacency):
        if root in seen:continue
        stack=[root];seen.add(root);component=[]
        while stack:
            a=stack.pop();component.append(a)
            for b,_ in adjacency[a]:
                if b not in seen:
                    seen.add(b);stack.append(b)
        result.append(component)
    return result

def road_summary(paths):
    rows=[("road",0,i,p) for i,p in enumerate(paths)]
    adj,edges,dups=graph(rows)
    comps=components(adj)
    deg=Counter(len(v) for v in adj.values())
    endpoints=sorted(v for v,links in adj.items() if len(links)==1)
    return dict(paths=len(paths),unique_vertices=len(adj),unique_edges=len(edges),
        duplicate_edges=dups,connected_components=len(comps),
        component_sizes=sorted((len(c) for c in comps),reverse=True),
        degree_counts={str(k):v for k,v in sorted(deg.items())},
        endpoints=[list(p) for p in endpoints],
        unique_horizontal_length_m=sum(e["length_m"] for e in edges.values()),
        single_simple_chain=len(comps)==1 and len(endpoints)==2 and
            all(len(links)<=2 for links in adj.values()) and len(edges)==len(adj)-1,
        grade_level_verified=False)

def shortest(adj,edges,starts,goals,max_length=MAX_CONNECTOR_LENGTH):
    # All starts/goals must be actual vertices of the connector network.
    starts=set(starts)&set(adj);goals=set(goals)&set(adj)
    if not starts or not goals:return None
    dist={p:0. for p in starts};previous={}
    queue=[(0.,p) for p in sorted(starts)]
    heapq.heapify(queue)
    end=None
    while queue:
        d,a=heapq.heappop(queue)
        if d!=dist[a]:continue
        if d>max_length:break
        if a in goals:end=a;break
        for b,key in adj[a]:
            n=d+edges[key]["length_m"]
            if n<=max_length and n<dist.get(b,float("inf")):
                dist[b]=n;previous[b]=(a,key);heapq.heappush(queue,(n,b))
    if end is None:return None
    route=[];node=end
    while node in previous:
        a,key=previous[node]
        row=edges[key]
        route.append(dict(from_xy=list(a),to_xy=list(node),length_m=row["length_m"],
            source_edges=[dict(street=s[0],objectid=s[1],path_index=s[2],segment_index=s[3]) for s in row["sources"]]))
        node=a
    route.reverse()
    return dict(length_m=dist[end],start_xy=list(node),end_xy=list(end),
        edge_count=len(route),edges=route,
        street_names=sorted({s["street"] for e in route for s in e["source_edges"]}),
        exact_vertex_path=True,physical_connectivity_verified=False)

def rows_from_response(data):
    sr=data.get("spatialReference") or {}
    if data.get("error") or data.get("exceededTransferLimit") or data.get("geometryType")!="esriGeometryPolyline" or sr.get("latestWkid",sr.get("wkid"))!=32632 or data.get("hasZ") is not True:
        raise ValueError("invalid junction street response")
    features=data.get("features")
    if not isinstance(features,list) or not 1<=len(features)<=500:
        raise ValueError("junction inventory out of bounds")
    seen=set();rows=[];names=[]
    for f in features:
        a=f["attributes"];oid=a["OBJECTID"];name=a["toponimo"]
        if oid in seen or normalize(a["comune"])!="bergamo" or not isinstance(name,str) or not name.strip():
            raise ValueError("junction feature identity mismatch")
        seen.add(oid)
        paths=f.get("geometry",{}).get("paths")
        if not isinstance(paths,list) or not paths:raise ValueError("missing junction path")
        names.append(dict(objectid=oid,name=name,code=a.get("Codice")))
        for i,p in enumerate(paths):
            path_metrics(p)
            rows.append((name,oid,i,p))
    return rows,names

def tree_path(rows,start,end):
    """Return unique source path on a tree; keep unused edges accounted for."""
    adj,edges,dups=graph(rows)
    comps=components(adj)
    if len(comps)!=1 or len(edges)!=len(adj)-1 or start not in adj or end not in adj:
        return None
    route=shortest(adj,edges,[start],[end],max_length=10000)
    if route is None:return None
    used={edge_key(tuple(e["from_xy"]),tuple(e["to_xy"])) for e in route["edges"]}
    unused=[e for k,e in edges.items() if k not in used]
    total=sum(e["length_m"] for e in edges.values())
    remaining=sum(e["length_m"] for e in unused)
    if abs(total-route["length_m"]-remaining)>1e-6:
        raise ValueError("source edge length accounting mismatch")
    route.update(total_unique_street_length_m=total,
        unused_source_edge_count=len(unused),unused_source_length_m=remaining,
        entire_street_traversed=not unused,
        # Source identities retained even when a branch isn't part of the through-road.
        unused_source_edges=[dict(from_xy=list(e["a"]),to_xy=list(e["b"]),length_m=e["length_m"],
            source_edges=[dict(street=s[0],objectid=s[1],path_index=s[2],segment_index=s[3]) for s in e["sources"]])
            for e in unused])
    return route

def ordered_middle(named,joins,connector,entrance):
    # Reuse actual named source object and path identifiers, not synthetic IDs.
    road_rows=defaultdict(list)
    for f in named["features"]:
        a=f["attributes"];key=TARGETS.get(normalize(a["toponimo"]))
        if key in PRIMARY:
            road_rows[key].extend((a["toponimo"],a["OBJECTID"],i,p)
                for i,p in enumerate(f["geometry"]["paths"]))
    if connector is None or len(entrance)!=1 or any(joins[i]["shared_vertex_count"]!=1 for i in (0,2,3)):
        return None
    mura,beltrami,cavagnis,san=PRIMARY[1:]
    j_bc=tuple(joins[2]["shared_vertices"][0]);j_cs=tuple(joins[3]["shared_vertices"][0])
    specs=[(mura,next(iter(entrance)),tuple(connector["start_xy"])),
           (beltrami,tuple(connector["end_xy"]),j_bc),(cavagnis,j_bc,j_cs)]
    sections=[]
    for key,start,end in specs:
        route=tree_path(road_rows[key],start,end)
        if route is None:return None
        sections.append(dict(street=key,**route))
    # Insert the actual connector after the full Mura, not a straight link.
    sections.insert(1,dict(street="largo_colle_aperto",**connector))
    if not sections[0]["entire_street_traversed"]:
        raise ValueError("required Mura section truncated")
    for a,b in zip(sections,sections[1:]):
        if a["end_xy"]!=b["start_xy"]:raise ValueError("section vertex mismatch")
    # Retain both possible directions along San Vigilio: user endpoint not fixed.
    adj,_,_=graph(road_rows[san])
    ends=sorted(p for p,links in adj.items() if len(links)==1)
    alternatives=[tree_path(road_rows[san],j_cs,p) for p in ends]
    return dict(sections=sections,
        subtotal_horizontal_m=sum(r["length_m"] for r in sections),
        san_vigilio_endpoint_candidates=[r for r in alternatives if r is not None],
        lower_funicular_start_resolved=False,san_vigilio_end_resolved=False,
        whole_cavagnis_world_geometry_retained=True,
        route_fully_defined=False,physical_connectivity_verified=False)

def audit(named,local):
    paths=named_paths(named)
    rows,names=rows_from_response(local)
    by_road={k:road_summary(paths[k]) for k in PRIMARY}
    vertices={k:{xy(v) for p in paths[k] for v in p} for k in PRIMARY}
    joins=[]
    for a,b in zip(PRIMARY,PRIMARY[1:]):
        shared=sorted(vertices[a]&vertices[b])
        joins.append(dict(from_street=a,to_street=b,shared_vertex_count=len(shared),
            shared_vertices=[list(v) for v in shared],physical_connectivity_verified=False))
    # Mura must be traversed to the end opposite its Vittorio Emanuele contact.
    mura=PRIMARY[1];beltrami=PRIMARY[2]
    m_end={tuple(p) for p in by_road[mura]["endpoints"]}
    entrance=m_end & vertices[PRIMARY[0]]
    exit_candidates=m_end-entrance if len(entrance)==1 and by_road[mura]["single_simple_chain"] else set()
    # Exclude every primary street from connector graph, preventing shortcuts
    # along the required roads. The surrounding named streets are candidates,
    # including pedestrian or grade-separated ones; no access claim.
    extra=[r for r in rows if TARGETS.get(normalize(r[0])) not in PRIMARY]
    adj,edges,duplicates=graph(extra)
    route=shortest(adj,edges,exit_candidates,vertices[beltrami])
    # Record nearest candidate vertex distances when exact connectivity is absent.
    def near(points):
        if not points or not adj:return None
        return min(math.dist(a,b) for a in points for b in adj)
    return dict(street_topology=by_road,primary_joins=joins,
        junction_bounds=list(COLLE_BOUNDS),junction_features=names,
        connector_graph_vertices=len(adj),connector_graph_edges=len(edges),
        connector_duplicate_edges=duplicates,
        mura_entry_vertices=[list(v) for v in sorted(entrance)],
        mura_exit_candidates=[list(v) for v in sorted(exit_candidates)],
        nearest_mura_exit_to_connector_vertex_m=near(exit_candidates),
        nearest_beltrami_to_connector_vertex_m=near(vertices[beltrami]),
        colle_aperto_connector=route,
        ordered_middle_candidate=ordered_middle(named,joins,route,entrance),
        whole_mura_simple_chain=by_road[mura]["single_simple_chain"],
        whole_cavagnis_simple_chain=by_road[PRIMARY[3]]["single_simple_chain"],
        exact_source_graph_only=True,road_access_verified=False,
        route_connectivity_verified=False,riding_order_verified=False,
        world_compiler_admitted=False,
        interpretation="Exact shared XY vertices only. No snap, missing-edge insertion, grade separation inference or automatic route substitution.")

def query():
    return LAYER+"/query?"+urlencode(dict(where="1=1",geometry=",".join(map(str,COLLE_BOUNDS)),
        geometryType="esriGeometryEnvelope",inSR=32632,spatialRel="esriSpatialRelIntersects",
        outFields="OBJECTID,comune,toponimo,Codice",returnGeometry="true",returnZ="true",
        returnM="false",outSR=32632,f="json"))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("named",type=Path);p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=True)
    r=dict(query=query(),source_inspected=False)
    try:
        raw=a.output/"junction.json"
        fetch_municipal_json(query(),raw,16*1024*1024,60)
        content=raw.read_bytes()
        r.update(audit(json.loads(a.named.read_text()),json.loads(content)))
        r.update(source_inspected=True,junction_response_sha256=hashlib.sha256(content).hexdigest(),
                 named_response_sha256=hashlib.sha256(a.named.read_bytes()).hexdigest())
    except Exception as exc:
        r["error"]=f"{type(exc).__name__}: {exc}"
    finally:
        (a.output/"receipt.json").write_text(json.dumps(r,sort_keys=True,indent=2,allow_nan=False)+"\n")
        compact={**r}
        if r.get("colle_aperto_connector"):
            compact["colle_aperto_connector"]={k:v for k,v in r["colle_aperto_connector"].items() if k!="edges"}
        if r.get("ordered_middle_candidate"):
            middle=r["ordered_middle_candidate"]
            def slim(section):
                return {k:v for k,v in section.items() if k not in ("edges","unused_source_edges")}
            compact["ordered_middle_candidate"]={**middle,
                "sections":[slim(s) for s in middle["sections"]],
                "san_vigilio_endpoint_candidates":[slim(s) for s in middle["san_vigilio_endpoint_candidates"]]}
        print(json.dumps(compact,sort_keys=True,allow_nan=False))
    return 0 if r["source_inspected"] else 1
if __name__=="__main__":
    raise SystemExit(main())
