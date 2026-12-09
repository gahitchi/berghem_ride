# SPDX-License-Identifier: GPL-3.0-only
"""Conservative, diagnostic surface arrangement in a *common* local frame.

The mathematical kernel has no authority to establish geodetic registration.
The public CLI currently admits synthetic inputs only. No road height fitting,
terrain extrapolation, or automatic choice of a vertical relationship.
"""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import struct
import shapely
from shapely.geometry import Polygon, LineString
from shapely.strtree import STRtree
from geo.world_mesh import Mesh,encode,decode,sha256,publish,MAX_VERTICES,MAX_TRIANGLES

MAX_INPUT_TRIANGLES=8192
MAX_FACES=32768
MAX_INTERSECTIONS=200000
MAX_LINE_COORDS=250000
MAX_LOCAL_EXTENT=10000.
AREA_EPS=1e-8
HEIGHT_EPS=.001 # numerical diagnostic budget, NOT geographical accuracy
REQUIRED_SHAPELY="2.1.2"

def require_dependency():
    if shapely.__version__!=REQUIRED_SHAPELY or shapely.geos_version<(3,10,0):
        raise RuntimeError("requires Shapely 2.1.2 and GEOS >= 3.10")

def f32(x):
    return struct.unpack("<f",struct.pack("<f",x))[0]

def xy(v):
    return (v[0],v[2])

def edge(a,b):
    return tuple(sorted((a,b)))

def polygons(g):
    if g.is_empty:return
    if g.geom_type=="Polygon":
        yield g
    elif g.geom_type in ("MultiPolygon","GeometryCollection"):
        for p in g.geoms:yield from polygons(p)

def lines(g):
    if g.is_empty:return
    if g.geom_type=="LineString":
        yield g
    elif g.geom_type in ("MultiLineString","GeometryCollection"):
        for p in g.geoms:yield from lines(p)

def points_of_polygon(g):
    for p in polygons(g):
        for ring in (p.exterior,*p.interiors):
            yield from list(ring.coords)[:-1]

def area_tolerance(area):
    return max(AREA_EPS,area*1e-10)

class Parent:
    def __init__(self,name,mesh,index):
        self.name=name;self.index=index;self.t=mesh.triangles[index]
        self.vertices=[mesh.vertices[i] for i in self.t[:3]]
        self.poly=Polygon([xy(v) for v in self.vertices])
        if not self.poly.is_valid or self.poly.area<=0:
            raise ValueError("invalid input triangle footprint")
        a,b,c=self.vertices
        dx=b[0]-a[0];dz=b[2]-a[2]
        ex=c[0]-a[0];ez=c[2]-a[2]
        d=dx*ez-ex*dz
        if d==0:raise ValueError("vertical or degenerate input surface")
        self.sx=((b[1]-a[1])*ez-(c[1]-a[1])*dz)/d
        self.sz=(dx*(c[1]-a[1])-ex*(b[1]-a[1]))/d
    def height(self,p):
        a=self.vertices[0]
        h=a[1]+self.sx*(p[0]-a[0])+self.sz*(p[1]-a[2])
        if not math.isfinite(h):raise ValueError("nonfinite surface interpolant")
        return h
    def provenance(self):
        return dict(part_id=self.name,input_triangle=self.index,input_source_key=self.t[4],
                    input_material=self.t[3])

def parents(name,mesh):
    if mesh.version!=1:raise ValueError("only upward-facing v1 input surfaces")
    return [Parent(name,mesh,i) for i in range(len(mesh.triangles))]

class Coverage:
    def __init__(self,items):
        self.items=items;self.geoms=[p.poly for p in items];self.tree=STRtree(self.geoms)
        checked=0
        for i,g in enumerate(self.geoms):
            for j0 in self.tree.query(g):
                j=int(j0)
                if j<=i:continue
                checked+=1
                if checked>MAX_INTERSECTIONS:raise ValueError("input intersection budget")
                if g.intersection(self.geoms[j]).area>0:raise ValueError("positive-area input triangle overlap")
        self.domain=shapely.union_all(self.geoms)
        if abs(math.fsum(p.area for p in self.geoms)-self.domain.area)>area_tolerance(self.domain.area):
            raise ValueError("overlapping input layer triangles")
    def owner(self,face):
        hits=[]
        for i in self.tree.query(face.representative_point()):
            p=self.items[int(i)]
            if p.poly.covers(face):hits.append(p)
        if len(hits)!=1:
            raise ValueError("ambiguous or missing arrangement parent")
        return hits[0]

def boundary_edges(poly):
    result=set()
    for ring in (poly.exterior,*poly.interiors):
        pts=list(ring.coords)
        result.update(edge(tuple(a),tuple(b)) for a,b in zip(pts,pts[1:]))
    return result

def triangulate_face(face):
    tris=list(shapely.constrained_delaunay_triangles(face).geoms)
    if not tris:raise ValueError("empty face triangulation")
    counts=Counter()
    for t in tris:
        if t.geom_type!="Polygon" or t.area<=0 or len(t.interiors) or not face.covers(t):
            raise ValueError("invalid face triangulation")
        ps=list(t.exterior.coords)[:-1]
        if len(ps)!=3:raise ValueError("nontriangle face output")
        counts.update(edge(tuple(ps[i]),tuple(ps[(i+1)%3])) for i in range(3))
    if {e for e,n in counts.items() if n==1}!=boundary_edges(face) or any(n not in (1,2) for n in counts.values()):
        raise ValueError("face constraints not retained")
    if not shapely.union_all(tris).equals(face) or abs(math.fsum(t.area for t in tris)-face.area)>area_tolerance(face.area):
        raise ValueError("face coverage mismatch")
    return tris

class Output:
    def __init__(self,origin):
        self.origin=origin;self.vertices=[];self.triangles=[];self.keys={};self.source_table=[];self.parent_keys={}
        self.original_xy={};self.edges=Counter();self.edge_layers={}
    def add(self,parent,t,layer):
        coords=list(t.exterior.coords)[:-1]
        ids=[]
        for p in coords:
            q=(f32(p[0]),f32(parent.height(p)),f32(p[1]))
            if max(abs(q[0]-p[0]),abs(q[2]-p[1]),abs(q[1]-parent.height(p)))>HEIGHT_EPS:
                raise ValueError("composition float quantization exceeds numerical budget")
            key=(layer,q[0],q[2])
            old=self.original_xy.get(key)
            if old is not None and old!=tuple(p):
                raise ValueError("distinct arrangement nodes collapse after quantization")
            self.original_xy[key]=tuple(p)
            if key in self.keys:
                i=self.keys[key]
                if self.vertices[i][1]!=q[1]:
                    # No averaging, forced seam height, or tolerance-based weld.
                    raise ValueError("unresolved exact quantized seam height")
            else:
                i=len(self.vertices)
                if i>=MAX_VERTICES:raise ValueError("composition vertex budget")
                self.keys[key]=i;self.vertices.append((*q,i))
            ids.append(i)
        a,b,c=ids
        u,v,w=(self.vertices[i] for i in ids)
        cy=(v[2]-u[2])*(w[0]-u[0])-(v[0]-u[0])*(w[2]-u[2])
        if cy==0:raise ValueError("quantized triangle collapse")
        if cy<0:b,c=c,b
        pkey=(parent.name,parent.index)
        if pkey not in self.parent_keys:
            self.parent_keys[pkey]=len(self.source_table);self.source_table.append(parent.provenance())
        if len(self.triangles)>=MAX_TRIANGLES:raise ValueError("composition triangle budget")
        self.triangles.append((a,b,c,0,self.parent_keys[pkey]))
        for i,j in ((a,b),(b,c),(c,a)):
            e=edge(i,j);self.edges[e]+=1
            if self.edges[e]>2:raise ValueError("nonmanifold composed edge")
            self.edge_layers.setdefault(e,layer)
    def mesh(self):
        return Mesh(self.origin,tuple(self.vertices),tuple(self.triangles))

def verify_base_boundary(out,domain):
    # All non-shared edges must be true exterior/hole boundaries of the
    # original terrain domain. Quantized boundary paths are reconstructed
    # from original arrangement node coordinates, not rounded distances.
    reverse={i:out.original_xy[k] for k,i in out.keys.items() if k[0]=="base"}
    segments=[]
    for (a,b),n in out.edges.items():
        if out.edge_layers[a,b]!="base" or n!=1:continue
        if a not in reverse or b not in reverse:raise ValueError("invalid base edge")
        segments.append(LineString([reverse[a],reverse[b]]))
    if not segments or not shapely.union_all(segments).equals(domain.boundary):
        raise ValueError("unmatched interior edge or changed base boundary")

def compose(terrain,roads,origin):
    """terrain: [(name,mesh)]; roads: [(name,mesh,level,min_clearance)].
    All caller-provided coordinates must already be in the same frame.
    A level is explicit 'ground' or 'elevated'. Never infer it from Z.
    """
    require_dependency()
    if not terrain or not roads:raise ValueError("terrain and road inputs required")
    all_items=[(name,m) for name,m in terrain]+[(name,m) for name,m,_,_ in roads]
    if len({name for name,_ in all_items})!=len(all_items):
        raise ValueError("duplicate source part")
    if sum(len(m.triangles) for _,m in all_items)>MAX_INPUT_TRIANGLES:
        raise ValueError("composition input triangle budget; use bounded patch")
    from geo.world_mesh import validate
    for _,m in all_items:
        validate(m)
        if m.origin!=origin or m.version!=1 or any(abs(v)>MAX_LOCAL_EXTENT for p in m.vertices for v in p[:3]):
            raise ValueError("common local frame or extent mismatch")
    tp=[p for name,m in terrain for p in parents(name,m)]
    ground=[];elevated=[]
    for name,m,level,clearance in roads:
        ps=parents(name,m)
        if not ps:raise ValueError("empty road input")
        if level=="ground":
            if clearance is not None:raise ValueError("unexpected ground clearance")
            ground.extend(ps)
        elif level=="elevated":
            if type(clearance) not in (int,float) or not math.isfinite(clearance) or clearance<=0:
                raise ValueError("explicit positive elevated clearance required")
            elevated.extend((p,float(clearance)) for p in ps)
        else:raise ValueError("unresolved road level")
    if not tp:raise ValueError("empty terrain layer")
    tc=Coverage(tp);gc=Coverage(ground) if ground else None
    if gc and not tc.domain.covers(gc.domain):
        raise ValueError("ground road lies outside available terrain")
    # Node all terrain and ground-road triangle edges into one planar
    # arrangement. Retain every original constraint and subdivision.
    linework=[p.poly.boundary for p in tp+ground]
    noded=shapely.union_all(linework)
    ls=list(lines(noded))
    if sum(len(l.coords) for l in ls)>MAX_LINE_COORDS:
        raise ValueError("arrangement line budget exceeded")
    faces=list(shapely.polygonize(ls).geoms)
    if len(faces)>MAX_FACES:raise ValueError("arrangement face budget exceeded")
    out=Output(origin);base_faces=[];base_parents=[];replaced=0.;retained=0.
    # Deterministic order independent of GEOS polygonize output ordering.
    for face in sorted(faces,key=lambda g:(g.bounds,g.wkb_hex)):
        if not tc.domain.covers(face):
            # Polygonize also emits enclosed NoData/hole faces. Do not fill.
            if face.intersection(tc.domain).area>AREA_EPS:
                raise ValueError("arrangement crossed terrain coverage boundary")
            continue
        parent=tc.owner(face)
        on_road=gc is not None and gc.domain.covers(face)
        if on_road:
            parent=gc.owner(face);replaced+=face.area
        else:
            if gc and face.intersection(gc.domain).area>AREA_EPS:
                raise ValueError("arrangement crossed ground road boundary")
            retained+=face.area
        for tri in triangulate_face(face):out.add(parent,tri,"base")
        base_faces.append(face);base_parents.append(parent)
    if not base_faces or not shapely.union_all(base_faces).equals(tc.domain):
        raise ValueError("composed base coverage changed")
    if gc and abs(replaced-gc.domain.area)>area_tolerance(gc.domain.area):
        raise ValueError("ground replacement area mismatch")
    verify_base_boundary(out,tc.domain)
    # Check the final quantized base triangle coverage and overlap as well.
    quantized=[Polygon([xy(out.vertices[i]) for i in t[:3]]) for t in out.triangles]
    qdomain=shapely.union_all(quantized)
    if abs(math.fsum(g.area for g in quantized)-qdomain.area)>area_tolerance(qdomain.area):
        raise ValueError("quantized base footprint overlaps")
    if not qdomain.is_valid:raise ValueError("invalid quantized base footprint")
    # Elevated surfaces are not part of the ground arrangement and never
    # remove terrain. Check the affine height difference on every vertex of
    # each overlap polygon; its minimum occurs at a polygon vertex.
    clearance_min=None;checks=0
    if elevated:
        ec=Coverage([p for p,_ in elevated]) # conservative: no stacked decks
        if not tc.domain.covers(ec.domain):raise ValueError("elevated footprint lacks base coverage")
        tree=STRtree(base_faces)
        for parent,minimum in elevated:
            area=0.
            for j0 in tree.query(parent.poly):
                j=int(j0);checks+=1
                if checks>MAX_INTERSECTIONS:raise ValueError("clearance intersection budget")
                overlap=parent.poly.intersection(base_faces[j])
                if overlap.area<=0:continue
                area+=overlap.area
                for p in points_of_polygon(overlap):
                    gap=parent.height(p)-base_parents[j].height(p)
                    # Reserve quantization budget on both surfaces.
                    if gap<minimum+2*HEIGHT_EPS:
                        raise ValueError("elevated clearance insufficient")
                    clearance_min=gap if clearance_min is None else min(clearance_min,gap)
            if abs(area-parent.poly.area)>area_tolerance(parent.poly.area):
                raise ValueError("incomplete elevated clearance coverage")
            # Keep original deck triangle; separate vertex layer.
            out.add(parent,parent.poly,"elevated")
    mesh=out.mesh();payload=encode(mesh);decode(payload)
    return payload,dict(schema_version=1,tile_id="synthetic-composed-surface-v1",
        origin_east_north_height=list(origin),mesh_version=1,
        vertex_count=len(mesh.vertices),triangle_count=len(mesh.triangles),
        payload_sha256=sha256(payload),payload_bytes=len(payload),
        triangle_source_key="composition_source_table_index",source_table=out.source_table,
        arrangement_faces=len(base_faces),terrain_area=tc.domain.area,
        replaced_ground_area=replaced,retained_terrain_area=retained,
        elevated_input_triangles=len(elevated),minimum_candidate_clearance=clearance_min,
        clearance_intersection_checks=checks,base_boundary_preserved=True,
        exact_quantized_shared_node_heights=True,terrain_extrapolated=False,
        road_height_adjustment=False,diagnostic_geometry=True,
        production_admitted=False,world_compiler_admitted=False,
        geographical_registration_verified=False,rideable_world=False,
        shapely_version=shapely.__version__,geos_version=shapely.geos_version_string)

def rectangle(origin,x0,z0,x1,z1,y):
    # v1 outward +Y winding.
    return Mesh(origin,((x0,y,z0,0),(x1,y,z0,1),(x0,y,z1,2),(x1,y,z1,3)),
                ((0,2,1,0,0),(1,2,3,0,1)))

def synthetic_example():
    o=(0.,0.,0.)
    return compose([("flat-terrain",rectangle(o,0,0,20,20,0))],
        [("ground-road",rectangle(o,4,0,8,20,0),"ground",None),
         ("elevated-deck",rectangle(o,12,4,16,16,5),"elevated",4.)],o)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--synthetic",action="store_true",required=True,
                   help="only synthetic example admitted in this revision")
    p.add_argument("--output",type=Path,required=True)
    a=p.parse_args()
    payload,report=synthetic_example()
    report["synthetic_geometry"]=True
    report["source_frame"]="synthetic_local_SI"
    report["vertical_datum"]="not_geographic"
    report["source_units"]="metres"
    publish(a.output,payload,report)
    print(json.dumps(report,sort_keys=True,allow_nan=False))
if __name__=="__main__":main()
