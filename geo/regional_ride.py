# SPDX-License-Identifier: GPL-3.0-only
"""Build a bounded experimental ride patch from surveyed road polygons alone.

Use the existing pinned road compiler, source seam audit, canonical payload
and native spawn contract. No municipal service, inferred street centerline,
geometry repair, road-level admission or terrain collision.
"""
import argparse
import json
import math
from pathlib import Path
import tempfile
import shutil
import shapely
from shapely.geometry import LineString,Point,Polygon,box
from shapely.strtree import STRtree
from geo.archive import extract
from geo.road_mesh import compile_layer,dependency_check
from geo.road_seams import audit
from geo.world_collection import read_part,rebase,DBGT
from geo.world_mesh import Mesh,encode,decode,sha256,MAX_VERTICES,MAX_TRIANGLES
from geo.br01_surface_evidence import pavement_evidence
from geo.dbgt_inspect import DEFAULT_BOUNDS,load_zone

MAX_SPAWN_POINTS=2048
MAX_SPAWN_CHECKS=32768
MAX_COMPONENTS=512
WHEELBASE=1.355

def component_candidates(parts,seams):
    # A conflict has no preferred participant: exclude both. Other parts
    # remain unchanged. Only source boundary agreement creates adjacency.
    conflict={p[k] for p in seams["positive_area_overlaps"] for k in ("a","b")}
    by_id={p["name"]:p for p in parts}
    graph={name:set() for name in by_id if name not in conflict}
    for row in seams["candidate_adjacency"]:
        a,b=row["a"],row["b"]
        if a not in graph or b not in graph:
            continue
        lengths=row["length_by_status_m"]
        if set(lengths)<= {"exact_candidate","within_numerical_budget"} and sum(lengths.values())>=.70:
            graph[a].add(b)
            graph[b].add(a)
    components=[]
    unseen=set(graph)
    while unseen:
        seed=min(unseen)
        stack=[seed];unseen.remove(seed);members=[]
        while stack:
            a=stack.pop()
            members.append(a)
            for b in sorted(graph[a]&unseen):
                unseen.remove(b);stack.append(b)
        components.append(sorted(members))
    def rank(names):
        return (-sum(by_id[n]["manifest"]["source_area_m2"] for n in names),tuple(names))
    components.sort(key=rank)
    # A single unchanged source part is also an honest bounded candidate if
    # a composed patch fails the stricter serialized-surface/spawn gates.
    singles=sorted(([n] for n in graph),key=rank)
    result=components+[p for p in singles if p not in components]
    if len(result)>MAX_COMPONENTS:
        raise ValueError("component candidate budget")
    return result,sorted(conflict)

def compose(parts,origin):
    vertices=[];triangles=[];rows=[]
    for p in parts:
        data,q,error=rebase(p["mesh"],origin,p["manifest"])
        if len(vertices)+len(q.vertices)>MAX_VERTICES or len(triangles)+len(q.triangles)>MAX_TRIANGLES:
            raise ValueError("regional road mesh budget")
        v0,t0=len(vertices),len(triangles)
        vertices.extend((*v[:3],v0+i) for i,v in enumerate(q.vertices))
        triangles.extend((v0+t[0],v0+t[1],v0+t[2],0,len(rows)) for t in q.triangles)
        rows.append({"id":p["name"],"vertex_start":v0,"vertex_count":len(q.vertices),
                     "triangle_start":t0,"triangle_count":len(q.triangles),
                     "payload_sha256":sha256(data),"original_payload_sha256":sha256(p["payload"]),
                     "original_manifest_sha256":sha256(p["manifest_raw"]),
                     "max_rebase_error":error,"surface_evidence":pavement_evidence(p["manifest"]["source_attributes"])})
    payload=encode(Mesh(origin,tuple(vertices),tuple(triangles)))
    q=decode(payload)
    footprints=[Polygon([(q.vertices[i][0],q.vertices[i][2]) for i in t[:3]]) for t in q.triangles]
    # Check actual serialized XY topology, not only raw survey geometry.
    surface=shapely.union_all(footprints)
    if (surface.is_empty or not surface.is_valid or
            abs(math.fsum(p.area for p in footprints)-surface.area)>max(1e-8,surface.area*1e-10)):
        raise ValueError("serialized road surface overlap or invalid union")
    return payload,q,rows,surface,footprints

def find_spawn(mesh,surface,footprints,core=None):
    # Starting points derived from actual triangle interiors. Test a straight
    # supported corridor, not an asserted centerline or a legal driving route.
    tree=STRtree(footprints)
    def height(x,z):
        p=Point(x,z);values=[]
        for i0 in tree.query(p):
            i=int(i0)
            if not footprints[i].covers(p):
                continue
            a,b,c=(mesh.vertices[j] for j in mesh.triangles[i][:3])
            ux,uz=b[0]-a[0],b[2]-a[2]
            vx,vz=c[0]-a[0],c[2]-a[2]
            det=ux*vz-uz*vx
            if det==0:raise ValueError("degenerate spawn triangle")
            dx,dz=x-a[0],z-a[2]
            u=(dx*vz-dz*vx)/det;v=(ux*dz-uz*dx)/det
            values.append(a[1]+u*(b[1]-a[1])+v*(c[1]-a[1]))
        if not values or max(values)-min(values)>.001:
            return None
        return min(values)
    # Whole source polygons can extend beyond the registered core. Search
    # their in-core intersection, but never clip or modify collision meshes.
    if core is None:
        candidates=[(i,footprints[i]) for i in range(len(footprints))]
    else:
        candidates=[]
        for i,footprint in enumerate(footprints):
            piece=footprint.intersection(core)
            if piece.area>0:
                candidates.append((i,piece))
    candidates.sort(key=lambda item:(-item[1].area,item[0]))
    shapely.prepare(surface)
    if core is not None:shapely.prepare(core)
    checks=0
    for i,piece in candidates[:MAX_SPAWN_POINTS]:
        p=piece.centroid
        x,z=p.x,p.y
        yr=height(x,z)
        if yr is None:continue
        # Sixteen discrete headings. This is only a local spawn search.
        for k in range(16):
            checks+=1
            if checks>MAX_SPAWN_CHECKS:raise ValueError("spawn search budget")
            theta=k*math.tau/16
            dx,dz=math.cos(theta),math.sin(theta)
            corridor=LineString([(x-2*dx,z-2*dz),(x+8*dx,z+8*dz)]).buffer(.35)
            if not surface.covers(corridor):continue
            if core is not None and not core.covers(corridor):continue
            yf=height(x+WHEELBASE*dx,z+WHEELBASE*dz)
            if yf is None:continue
            grade=(yf-yr)/WHEELBASE
            if abs(grade)>.25:continue
            return [x,z,dx,dz],{"rear_source_height":yr,"front_source_height":yf,
                    "longitudinal_grade":grade,"candidate_triangle":i,"checks":checks,
                    "support_corridor_m":10.,"half_width_m":.35,"native_wheel_probe_verified":False,
                    "registered_core_corridor_checked":core is not None}
    raise ValueError("no supported regional road spawn candidate")

def build(archive,output,bounds,zone_id=None):
    zone_binding=None
    if zone_id is not None:
        zone,digest=load_zone(zone_id)
        if tuple(bounds)!=tuple(zone["bounds"]):
            raise ValueError("ride selection differs from registered zone")
        zone_binding={"id":zone_id,"manifest_sha256":digest,"reconstruction_accepted":False}
    deps=dependency_check()
    if len(bounds)!=4 or not all(math.isfinite(x) for x in bounds):
        raise ValueError("invalid selection")
    e0,n0,e1,n1=bounds
    if not 0<e1-e0<=1200 or not 0<n1-n0<=1200:
        raise ValueError("regional ride window exceeds budget")
    if output.exists():raise ValueError("ride output already exists")
    output.parent.mkdir(parents=True,exist_ok=True)
    stage=Path(tempfile.mkdtemp(prefix=".regional-ride-",dir=output.parent))
    try:
        with tempfile.TemporaryDirectory(dir=stage) as tmp:
            root=Path(tmp);gpkg=root/"dbgt.gpkg"
            source=extract(archive,"dbgt.gpkg",gpkg,max_bytes=768*1024*1024)
            if source["sha256"]!=DBGT:raise ValueError("pinned DBGT member changed")
            compilation=compile_layer(gpkg,"AC_VEI",stage/"originals",bounds=bounds)
        objects=[read_part(stage/"originals"/r["id"]) for r in compilation["compiled_parts"]]
        objects.sort(key=lambda p:p["name"])
        if not objects:raise ValueError("no compiled regional road parts")
        seams=audit(objects)
        candidates,conflict=component_candidates(objects,seams)
        by_id={p["name"]:p for p in objects}
        origin=tuple(seams["origin_east_north_height"])
        core=box(e0-origin[0],origin[1]-n1,e1-origin[0],origin[1]-n0) if zone_binding else None
        attempts=[];selected=None
        for names in candidates:
            try:
                payload,q,rows,surface,footprints=compose([by_id[n] for n in names],origin)
                spawn,spawn_evidence=find_spawn(q,surface,footprints,core)
            except (ValueError,RuntimeError,shapely.errors.GEOSException) as exc:
                attempts.append({"parts":names,"accepted":False,"reason":str(exc)[:240]})
                continue
            selected=names
            attempts.append({"parts":names,"accepted":True})
            break
        if selected is None:raise ValueError("all nonconflicting regional road patches lack supported spawn or topology")
        seam_bytes=(json.dumps(seams,sort_keys=True,allow_nan=False)+"\n").encode()
        (stage/"seam-audit.json").write_bytes(seam_bytes)
        comp_bytes=(stage/"originals"/"collection.json").read_bytes()
        report={"schema_version":1,"kind":"br01_experimental_road_riding",
                "tile_id":"br01-regional-road-patch","selection_method":"regional_source_seam_component",
                "source_member_sha256":DBGT,"source_archive_sha256":source["archive_sha256"],
                "source_crs":"EPSG:7791","source_collection_sha256":sha256(comp_bytes),
                "source_seam_audit_sha256":sha256(seam_bytes),"selection_bounds":list(bounds),
                "origin_east_north_height":list(origin),"payload_sha256":sha256(payload),"payload_bytes":len(payload),
                "vertex_count":len(q.vertices),"triangle_count":len(q.triangles),"parts":rows,
                "selected_parts":selected,"conflicting_parts_excluded":conflict,
                "unselected_parts":sorted(set(by_id)-set(selected)),
                "source_rejected_features":compilation["rejected_features"],"candidate_attempts":attempts,
                "selected_area_m2":surface.area,"spawn":spawn,"spawn_evidence":spawn_evidence,
                "municipal_route_used":False,"route_connectivity_verified":False,"physical_connectivity_verified":False,
                "triangle_source_key":"index into parts; local triangle index is global minus triangle_start",
                "diagnostic_geometry":True,"production_admitted":False,"surface_appearance_candidate":True,
                "road_markings_verified":False,"terrain_road_fusion":False,"geographic_accuracy_verified":False,
                "vertical_datum_verified":False,"source_rights_reviewed":False,"zontes_admitted":False,
                "gameplay_verified":False,**deps}
        if zone_binding is not None:
            report["detailed_zone"]=zone_binding
            report["zone_boundary_collision"]=False
        (stage/"mesh.brmesh").write_bytes(payload)
        (stage/"manifest.json").write_text(json.dumps(report,indent=2,sort_keys=True,allow_nan=False)+"\n")
        if output.exists():raise ValueError("ride destination appeared")
        stage.rename(output)
        return report
    except BaseException:
        shutil.rmtree(stage)
        raise

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dbgt-archive",type=Path,required=True)
    p.add_argument("--output",type=Path,required=True)
    selection=p.add_mutually_exclusive_group()
    selection.add_argument("--bounds",type=float,nargs=4)
    selection.add_argument("--zone",choices=("colle-aperto-01",))
    a=p.parse_args()
    bounds=load_zone(a.zone)[0]["bounds"] if a.zone else a.bounds or DEFAULT_BOUNDS
    r=build(a.dbgt_archive,a.output,bounds,a.zone)
    print(json.dumps({k:r[k] for k in ("tile_id","selected_parts","conflicting_parts_excluded","unselected_parts","selected_area_m2","vertex_count","triangle_count","spawn","spawn_evidence","production_admitted","gameplay_verified")},sort_keys=True,allow_nan=False))

if __name__=="__main__":
    main()
