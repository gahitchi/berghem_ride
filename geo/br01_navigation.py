# SPDX-License-Identifier: GPL-3.0-only
"""Plan a diagnostic route wholly inside the accepted road surface.

The navigation triangulation is a derived planning aid only. It never replaces
the source collision/visual mesh and is not a surveyed street centerline.
"""
import argparse
import heapq
import json
import math
from pathlib import Path
import sys
import subprocess

import shapely
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree
from geo.br01_pedestrian_overlay import road_identity
from geo.br01_route_surface import Surface, audit_route
from geo.br01_native_motion import analyze_tracking, validate_trace
from geo.world_mesh import sha256

CLEARANCE=.35
MIN_LENGTH=20.
TARGET_LENGTH=50.
MAX_LENGTH=100.
MAX_NAV_TRIANGLES=32768
MAX_TARGETS=24
MAX_PATH_NODES=4096
MAX_VISIBILITY_CHECKS=8192
LONG_TICKS=7200
MAX_TURN_RAD=math.pi/3
BEAM_WIDTH=24
BEAM_STEP_M=3.
BEAM_STEPS=16
BEAM_MAX_CHECKS=4096


def polygons(g):
    if g.geom_type=="Polygon":
        yield g
    elif g.geom_type in ("MultiPolygon","GeometryCollection"):
        for p in g.geoms:
            yield from polygons(p)


def edge_keys(poly):
    vertices=list(poly.exterior.coords)[:-1]
    if len(vertices)!=3:raise ValueError("navigation face not triangular")
    for a,b in zip(vertices,vertices[1:]+vertices[:1]):
        yield tuple(sorted((tuple(a),tuple(b))))


def graph(component):
    faces=list(polygons(shapely.constrained_delaunay_triangles(component)))
    if not 1<=len(faces)<=MAX_NAV_TRIANGLES:
        raise ValueError("navigation triangle budget")
    if any(not p.is_valid or p.area<=0 or not component.covers(p) for p in faces):
        raise ValueError("invalid derived navigation face")
    area=math.fsum(p.area for p in faces)
    if not math.isclose(area,component.area,rel_tol=1e-10,abs_tol=1e-7):
        raise ValueError("navigation coverage accounting")
    centers=[tuple(p.centroid.coords[0]) for p in faces]
    edges={};adj=[[] for _ in faces]
    for i,face in enumerate(faces):
        for edge in edge_keys(face):
            edges.setdefault(edge,[]).append(i)
    for edge,indices in edges.items():
        if len(indices)>2:raise ValueError("nonmanifold navigation edge")
        if len(indices)==2:
            a,b=indices
            mid=tuple((edge[0][j]+edge[1][j])*.5 for j in range(2))
            cost=math.dist(centers[a],mid)+math.dist(mid,centers[b])
            adj[a].append((b,cost,mid));adj[b].append((a,cost,mid))
    return faces,centers,adj


def reachable(adj,start,initial):
    dist={start:initial};prev={};queue=[(initial,start)]
    # Bounded by navigation face count; a stale queue entry is ignored.
    while queue:
        d,i=heapq.heappop(queue)
        if d!=dist[i]:continue
        for j,cost,portal in adj[i]:
            nd=d+cost
            if nd<dist.get(j,math.inf):
                dist[j]=nd;prev[j]=(i,portal)
                heapq.heappush(queue,(nd,j))
    return dist,prev


def simplify(component,points):
    # Visibility shortcuts alter only the derived route, never source mesh.
    if len(points)>MAX_PATH_NODES:raise ValueError("path node budget")
    clean=[points[0]]
    for p in points[1:]:
        if math.dist(p,clean[-1])>1e-7:clean.append(p)
    result=[clean[0]];i=0;checks=0
    while i<len(clean)-1:
        j=len(clean)-1
        while j>i+1:
            checks+=1
            if checks>MAX_VISIBILITY_CHECKS:raise ValueError("navigation visibility budget")
            if component.covers(LineString([clean[i],clean[j]])):break
            j-=1
        if not component.covers(LineString([clean[i],clean[j]])):
            raise ValueError("navigation shortcut escaped domain")
        result.append(clean[j]);i=j
    return result


def turn_angles(points):
    result=[]
    for a,b,c in zip(points,points[1:],points[2:]):
        ux,uz=b[0]-a[0],b[1]-a[1]
        vx,vz=c[0]-b[0],c[1]-b[1]
        result.append(abs(math.atan2(ux*vz-uz*vx,ux*vx+uz*vz)))
    return result


def source_parts(surface,mesh,line):
    return sorted({mesh.triangles[int(i)][4] for i in surface.tree.query(line,predicate="intersects")
                   if line.intersection(surface.polygons[int(i)]).length>1e-6})


def directed_paths(component,start,anchor,heading):
    """Bounded heading-aware search within the same clearance domain.

    Navmesh centroid distance is only a graph cost: skinny triangles can
    make it much larger than the actual simplified route length. Search
    from the actual spawn heading instead of using that cost to select all
    endpoints. Each edge remains inside the eroded source-road union.
    """
    shapely.prepare(component)
    boundary=component.boundary
    # (points, heading, accumulated turn, minimum interior clearance)
    beam=[([start,anchor],heading,0.,min(boundary.distance(Point(start)),boundary.distance(Point(anchor))))]
    accepted=[];checks=0
    for level in range(BEAM_STEPS):
        cells={}
        for points,angle,bend,margin in beam:
            x,z=points[-1]
            for offset in (0.,-15.,15.,-30.,30.,-45.,45.):
                checks+=1
                if checks>BEAM_MAX_CHECKS:raise ValueError("directed navigation search budget")
                theta=angle+math.radians(offset)
                end=(x+BEAM_STEP_M*math.cos(theta),z+BEAM_STEP_M*math.sin(theta))
                segment=LineString([points[-1],end])
                if not component.covers(segment):continue
                path=points+[end]
                if not LineString(path).is_simple:continue
                clearance=min(margin,boundary.distance(segment))
                accumulated=bend+abs(math.radians(offset))
                # Keep diverse positions and headings, not many almost
                # identical candidates at one junction or dead end.
                key=(math.floor(end[0]/3.),math.floor(end[1]/3.),
                     round(theta/math.radians(30.))%12)
                rank=(accumulated-.5*min(clearance,2.),-clearance,tuple(path))
                old=cells.get(key)
                if old is None or rank<old[0]:
                    cells[key]=(rank,(path,theta,accumulated,clearance))
        beam=[state for _,state in sorted(cells.values(),key=lambda v:v[0])[:BEAM_WIDTH]]
        if not beam:break
        if 3.+(level+1)*BEAM_STEP_M>=MIN_LENGTH:
            # At every depth retain diverse endpoints, so a valid shorter
            # branch survives even if it cannot be extended to 50 metres.
            accepted.extend(v for v in beam if math.dist(start,v[0][-1])>=MIN_LENGTH*.8)
    accepted.sort(key=lambda v:(abs(LineString(v[0]).length-TARGET_LENGTH),v[2],-v[3],tuple(v[0])))
    # Sample multiple depths and endpoint sectors, not just the longest
    # cluster. The final route validator remains unchanged.
    chosen=[];seen=set()
    for path,theta,bend,margin in accepted:
        x,z=path[-1]
        key=(math.floor(x/9.),math.floor(z/9.))
        if key in seen:continue
        seen.add(key);chosen.append(path)
        if len(chosen)>=MAX_TARGETS:break
    return chosen,{"directed_edge_checks":checks,"directed_candidates":len(accepted),"directed_targets":len(chosen)}


def plan(mesh,spawn):
    if len(spawn)!=4 or not all(math.isfinite(x) for x in spawn) or not math.isclose(math.hypot(*spawn[2:]),1.,abs_tol=1e-5):
        raise ValueError("invalid navigation spawn")
    x,z,dx,dz=spawn
    start=(x,z);anchor=(x+3*dx,z+3*dz)
    surface=Surface(mesh)
    road=shapely.union_all(surface.polygons)
    # Erosion is used only to establish a planning domain. Final routes are
    # independently checked with the actual serialized road union.
    domain=road.buffer(-CLEARANCE,quad_segs=8)
    candidates=[p for p in polygons(domain) if p.covers(LineString([start,anchor]))]
    if len(candidates)!=1:
        raise ValueError("spawn not in one clearance-connected navigation domain")
    component=candidates[0]
    faces,centers,adj=graph(component)
    tree=STRtree(faces)
    containing=sorted(int(i) for i in tree.query(Point(anchor),predicate="intersects"))
    if not containing:raise ValueError("anchor not in navigation face")
    seed=containing[0]
    dist,prev=reachable(adj,seed,math.dist(anchor,centers[seed]))
    targets=sorted((i for i in dist if math.dist(start,centers[i])>=MIN_LENGTH*.8),
                   key=lambda i:(abs(dist[i]+3.-TARGET_LENGTH),i))[:MAX_TARGETS]
    paths,search=directed_paths(component,start,anchor,math.atan2(dz,dx))
    accepted=[];rejected={}
    def reject(k):rejected[k]=rejected.get(k,0)+1
    fallback=[]
    for target in targets:
        tail=[centers[target]];cur=target
        while cur!=seed:
            parent,portal=prev[cur]
            tail.extend((portal,centers[parent]));cur=parent
            if len(tail)>MAX_PATH_NODES:raise ValueError("route reconstruction budget")
        try:points=[start]+simplify(component,[anchor]+list(reversed(tail)))
        except ValueError:
            reject("visibility_path");continue
        fallback.append(points)
    for points in paths+fallback:
        line=LineString(points)
        if not MIN_LENGTH<=line.length<=MAX_LENGTH or not line.is_simple or math.dist(points[0],points[-1])<MIN_LENGTH*.8:
            reject("length_or_self_intersection");continue
        turns=turn_angles(points)
        if max(turns,default=0.)>MAX_TURN_RAD:
            reject("sharp_heading_change");continue
        if not road.covers(line.buffer(CLEARANCE,quad_segs=8,cap_style="flat")):
            reject("serialized_road_clearance");continue
        audit=audit_route(mesh,points)
        totals=audit["interval_totals_m"]
        if totals["gap"]>1e-8 or totals["ambiguous_height"]>1e-8 or audit["height_jumps"]:
            reject("centerline_discontinuity");continue
        if audit["max_abs_grade"] is None or audit["max_abs_grade"]>.25:
            reject("centerline_grade");continue
        parts=source_parts(surface,mesh,line)
        accepted.append({"points_xz_m":[list(p) for p in points],"length_m":line.length,
                         "max_heading_change_rad":max(turns,default=0.),
                         "source_part_indices":parts,"centerline_audit":audit,
                         "strip_half_width_m":CLEARANCE})
    # Prefer paths spanning multiple original source parts. Length and
    # heading change then rank candidates without inventing road hierarchy.
    accepted.sort(key=lambda r:(-len(r["source_part_indices"]),abs(r["length_m"]-TARGET_LENGTH),
                                r["max_heading_change_rad"],r["points_xz_m"]))
    return {"navigation_faces":len(faces),"reachable_faces":len(dist),"domain_area_m2":component.area,
            "targets_examined":len(paths)+len(fallback),"search":search,"rejected_targets":rejected,
            "accepted_targets":len(accepted),"route":accepted[0] if accepted else None,
            "diagnostic_path_only":True,"surveyed_centerline":False,"legal_access_verified":False,
            "physical_route_verified":False}


def guide(mesh,manifest,route):
    """Reuse the HUD segment contract, but never label a derived path as a street."""
    points=route["points_xz_m"]
    surface=shapely.union_all(Surface(mesh).polygons)
    segments=[]
    length=0.
    for a,b in zip(points,points[1:]):
        line=LineString([a,b])
        if not surface.covers(line):raise ValueError("navigation guide escaped road")
        length+=line.length
        segments.append({"covered":True,"covered_m":line.length})
    if not MIN_LENGTH<=length<=MAX_LENGTH or not math.isclose(length,route["length_m"],abs_tol=1e-8):
        raise ValueError("navigation guide length mismatch")
    if math.dist(points[0],manifest["spawn"][:2])>.005:
        raise ValueError("navigation guide spawn mismatch")
    return {"schema_version":1,"guide_kind":"regional_diagnostic_path",
            "road_payload_sha256":manifest["payload_sha256"],
            "origin_east_north_height":list(mesh.origin),
            "points_xz_m":points,"segments":segments,"length_m":length,
            "xy_covered_m":length,"projection_only":True,
            "continuous_ride_verified":False,"production_admitted":False}


def execute(exe,road,mesh,spawn,route,path,out):
    argv=[str(exe.resolve()),str((road/"mesh.brmesh").resolve()),str(LONG_TICKS),"0",
          "--powered-cycle","--road-spawn="+",".join(map(str,spawn)),"--every-tick",
          "--lean-assist","--track-path="+str(path.resolve())]
    p=subprocess.run(argv,capture_output=True,timeout=120)
    (out/"long-ride.stderr.txt").write_bytes(p.stderr)
    if len(p.stdout)>32*1024*1024:raise ValueError("long native trace budget")
    (out/"long-ride.jsonl").write_bytes(p.stdout)
    if p.returncode!=0:raise ValueError("long native route execution rejected")
    rows=[json.loads(line) for line in p.stdout.splitlines()]
    validate_trace(rows,LONG_TICKS,True)
    result=analyze_tracking(rows,mesh,spawn,route["points_xz_m"])
    gates=result["experimental_gates"]
    onset=result["brake_onset_tick"]
    paced=rows[841:onset+1]
    if not paced or any(type(r.get("route_target_speed_m_s")) not in (int,float)
                        or not math.isfinite(r["route_target_speed_m_s"])
                        or not 1.5<=r["route_target_speed_m_s"]<=2.4 for r in paced):
        raise ValueError("missing or invalid route pace telemetry")
    speeds=[math.hypot(r["linear_velocity"][0],r["linear_velocity"][2]) for r in rows[601:]]
    result["peak_speed_m_s"]=max(speeds)
    result["pace_control_ticks"]=len(paced)
    result["pace_target_range_m_s"]=[min(r["route_target_speed_m_s"] for r in paced),
                                      max(r["route_target_speed_m_s"] for r in paced)]
    gates["regulated_speed_at_most_three_m_s"]=result["peak_speed_m_s"]<=3.
    gates["route_progress_at_least_ten_metres"]=result["max_route_chainage_m"]>=10.
    if len(route["source_part_indices"])>1:
        gates["native_source_crossing_observed"]=any(result["native_source_part_transitions"])
    result["candidate_motion_passed"]=all(gates.values())
    result["execution_passed"]=True
    result["full_route_completed"]=False # endpoint guard deliberately stops short of the end
    result["endpoint_guard_reached"]=result.get("endpoint_stop_observed") is True
    result["source_part_crossing_observed"]=any(result["native_source_part_transitions"])
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("road",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--executable",type=Path,help="exercise generated route for up to 30 seconds in native physics")
    a=p.parse_args()
    a.output.mkdir(parents=True,exist_ok=False)
    report={"scope":"br01_regional_navigation_diagnostic","production_admitted":False,
            "gameplay_verified":False,"physical_route_verified":False}
    try:
        m,mesh=road_identity(a.road)
        report["road_payload_sha256"]=m["payload_sha256"]
        report.update(plan(mesh,m["spawn"]))
        route=report["route"]
        if route:
            path=a.output/"route.txt"
            path.write_text("".join(f"{x:.17g} {z:.17g}\n" for x,z in route["points_xz_m"]))
            report["route_text_sha256"]=sha256(path.read_bytes())
            guide_path=a.output/"guide.json"
            guide_path.write_text(json.dumps(guide(mesh,m,route),indent=2,allow_nan=False)+"\n")
            report["guide_sha256"]=sha256(guide_path.read_bytes())
            if a.executable:
                report["executable_sha256"]=sha256(a.executable.read_bytes())
                report["native_motion"]=execute(a.executable,a.road,mesh,m["spawn"],route,path,a.output)
        report["execution_passed"]=True
        report["route_available"]=route is not None
    except (ValueError,TypeError,KeyError,RuntimeError,OSError,subprocess.TimeoutExpired,shapely.errors.GEOSException) as exc:
        report.update(execution_passed=False,error=str(exc),route_available=False)
    (a.output/"report.json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(json.dumps({**{k:v for k,v in report.items() if k!="route"},
                      "route":None if not report.get("route") else {k:v for k,v in report["route"].items()
                      if k!="centerline_audit"}},allow_nan=False))
    return 0 if report["execution_passed"] and report["route_available"] else 1


if __name__=="__main__":
    sys.exit(main())
